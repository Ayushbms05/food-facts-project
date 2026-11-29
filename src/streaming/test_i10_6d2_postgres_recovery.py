"""I10.6d.2: controlled local PostgreSQL outage at the snapshot-publication boundary.
Run the orchestrator in .venv-integration; the test-only child uses .venv.
No changes to production worker, credentials, schemas or previous experiment data.
"""
import argparse
import ast
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from . import streaming_worker as sw
from .test_i10_6d1_worker_restart import (
    oracle, check_state, check_phase, check_publication, run_process, STAGES,
)
from .benchmark_i10_6c1_burst import watermarks
from .benchmark_i10_6c2_repeated import send
from .analytics_db_access import reader_connection, load_snapshot
from .test_i10_3b_live_stream import BOOTSTRAP

ROOT, BASE, require, atomic_json = sw.ROOT, sw.BASE, sw.require, sw.atomic_json
COMPOSE = ['docker', 'compose', '-f', 'infra/compose.yaml']
MODULE = 'src.streaming.test_i10_6d2_postgres_recovery'


def docker(*args, timeout=90):
    return subprocess.check_output(['docker', *args], cwd=ROOT, text=True, timeout=timeout).strip()


def postgres_id():
    cid = docker('compose', '-f', 'infra/compose.yaml', 'ps', '-a', '-q', 'postgres')
    require(re.fullmatch(r'[0-9a-f]{12,64}', cid) is not None, 'Expected exactly one existing PostgreSQL container')
    return cid


def state(cid):
    return json.loads(docker('inspect', '--format', '{{json .State}}', cid))


def healthy(cid):
    s = state(cid)
    require(postgres_id() == cid and s['Running'] and s.get('Health', {}).get('Status') == 'healthy', 'Original PostgreSQL container not healthy')


def tcp_closed():
    try:
        with socket.create_connection(('127.0.0.1', 5432), timeout=2):
            return False
    except ConnectionRefusedError:
        return True


def db_only(topic, expected):
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        ids = conn.execute('SELECT run_id FROM analytics.pipeline_runs WHERE topic=%s ORDER BY run_id', (topic,)).fetchall()
        require(ids == [(obj['snapshot']['metadata']['run_id'],) for obj in expected], 'Unexpected database revisions')
        for (rid,), obj in zip(ids, expected):
            require(load_snapshot(conn, rid) == obj['snapshot'], 'Database revision differs from oracle')


def local_only(run, topic, expected, hashes):
    require(sw.latest(run, topic) == (len(expected), expected[-1]), 'Local revision mismatch')
    for i, obj in enumerate(expected, 1):
        p = run / f'snapshot_{i:06d}.json'
        raw = p.read_bytes()
        require(json.loads(raw) == obj, 'Local oracle mismatch')
        sha = hashlib.sha256(raw).hexdigest()
        require(hashes.setdefault(p.name, sha) == sha, 'Previously saved snapshot bytes changed')


def expected_connection_failure(exc):
    msg = str(exc).lower()
    return (isinstance(exc, RuntimeError) and 'native helper failed' in msg
            and 'psycopg.operationalerror' in msg and 'connection refused' in msg)


def fault_child(run_id):
    require(re.fullmatch('[0-9a-f]{12}', run_id) is not None, 'Invalid worker ID')
    run = BASE / ('i10_6b_worker_' + run_id); topic = 'food-scan-live-' + run_id
    require(json.loads((run/'manifest.json').read_text()) == dict(topic=topic, version=1), 'Manifest mismatch')
    expected = json.loads((run/'db_fault_expected.json').read_text())
    require(sw.latest(run, topic) == (2, expected[1]), 'Expected two prior snapshots')
    require((run/'db_fault_intent.json').is_file(), 'Missing fault intent')
    real_publish = sw.publish
    def pause_publish(path, obj):
        if path.name != 'snapshot_000003.json':
            return real_publish(path, obj)
        require(obj == expected[2] and json.loads(path.read_text()) == obj, 'Pending snapshot oracle mismatch')
        atomic_json(run/'db_fault_ready.json', dict(run_id=obj['snapshot']['metadata']['run_id'], sha256=obj['sha256']))
        deadline = time.monotonic() + 150
        while not (run/'db_fault_release.json').exists():
            require(time.monotonic() < deadline, 'Timed out waiting for controlled outage')
            time.sleep(.1)
        require(json.loads((run/'db_fault_release.json').read_text()) == {'postgres_stopped': True}, 'Invalid release signal')
        require(tcp_closed(), 'PostgreSQL port not closed; refusing injection')
        start = time.monotonic()
        try:
            real_publish(path, obj)
        except RuntimeError as exc:
            require(expected_connection_failure(exc), 'Unexpected publication failure; inspect child log')
            atomic_json(run/'db_fault_failure.json', dict(run_id=obj['snapshot']['metadata']['run_id'], sha256=obj['sha256'],
                kind='postgres_connection_refused', seconds=time.monotonic()-start))
            raise
        raise RuntimeError('Publication unexpectedly succeeded while PostgreSQL stopped')
    sw.publish = pause_publish
    try:
        sw.worker(run, topic, 1, 0)
    finally:
        sw.publish = real_publish


def child_env():
    return dict(os.environ, SPARK_LOCAL_IP='127.0.0.1', PYSPARK_PYTHON=str(ROOT/'.venv/bin/python'))


def terminate(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def check_marker(marker, obj):
    require(marker['run_id'] == obj['snapshot']['metadata']['run_id'] and marker['sha256'] == obj['sha256'], 'Fault marker identity mismatch')


def inject(run, topic, expected, hashes, cid):
    ready = run/'db_fault_ready.json'; failure = run/'db_fault_failure.json'
    atomic_json(run/'db_fault_intent.json', dict(container_id=cid, revision=3))
    cmd = [str(ROOT/'.venv/bin/python'), '-m', MODULE, '--fault-worker', topic.rsplit('-',1)[1]]
    log = run/'db_fault_worker.log'; stop_attempted = False; restored_seconds = None
    with log.open('x') as out:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=child_env(), stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic()+300
            while not ready.exists():
                require(proc.poll() is None and time.monotonic()<deadline, 'Worker failed or timed out before fault boundary; inspect '+str(log))
                time.sleep(.1)
            check_marker(json.loads(ready.read_text()), expected[2])
            local_only(run, topic, expected, hashes)
            db_only(topic, expected[:2]); healthy(cid)
            require(watermarks(topic)==[[0,x] for x in expected[2]['offsets']], 'Kafka offsets changed')
            print('PASS: revision 3 prepared locally; only revisions 1 and 2 in PostgreSQL', flush=True)
            stop_attempted = True
            subprocess.run(COMPOSE+['stop','-t','10','postgres'], cwd=ROOT, check=True, timeout=60)
            require(not state(cid)['Running'] and tcp_closed(), 'PostgreSQL stop not confirmed')
            atomic_json(run/'db_fault_release.json', {'postgres_stopped':True})
            require(proc.wait(timeout=120)!=0, 'Fault worker unexpectedly succeeded')
            marker = json.loads(failure.read_text()); check_marker(marker, expected[2])
            require(marker['kind']=='postgres_connection_refused', 'Expected refused connection not observed')
            require(not state(cid)['Running'], 'PostgreSQL restarted unexpectedly')
            require(len(list(run.glob('cycle_*.json')))==2, 'Failed cycle recorded as successful')
            local_only(run, topic, expected, hashes)
            print('PASS: real publisher connection refused; prepared snapshot retained', flush=True)
        finally:
            try:
                terminate(proc)
            finally:
                if stop_attempted:
                    start = time.monotonic()
                    subprocess.run(COMPOSE+['start','--wait','--wait-timeout','180','postgres'], cwd=ROOT, check=True, timeout=210)
                    healthy(cid)
                    restored_seconds = time.monotonic()-start
                    print('PASS: original PostgreSQL container healthy again', flush=True)
    require(restored_seconds is not None, 'Outage not exercised')
    return dict(failure=marker, child_returncode=proc.returncode, database_start_to_healthy_seconds=restored_seconds)


def check_recovery(phase, reconciliation, obj, old_phases):
    check_publication(reconciliation,obj,True)
    check_phase(phase,obj,4,old_phases)


def recover(run, topic, obj, phases):
    cmd=[str(ROOT/'.venv/bin/python'),'-m','src.streaming.streaming_worker','--run-id',topic.rsplit('-',1)[1],'--cycles','1','--interval','0']
    log=run/'db_recovery_worker.log'; start=time.monotonic()
    with log.open('x') as out:
        proc=subprocess.Popen(cmd,cwd=ROOT,env=child_env(),stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            require(proc.wait(timeout=300)==0,'Recovery worker failed; inspect '+str(log))
        finally:
            terminate(proc)
    elapsed=time.monotonic()-start
    lines=log.read_text(errors='replace').splitlines()
    actual=[json.loads(l[6:]) for l in lines if l.startswith('PASS: {')]
    reconciliations=[ast.literal_eval(l.split(': ',1)[1]) for l in lines if l.startswith('Reconciliation: ')]
    require(len(actual)==len(reconciliations)==1 and 'SUCCESS: worker cycles complete.' in lines,'Unexpected recovery log')
    check_recovery(actual[0],reconciliations[0],obj,phases)
    return actual[0],dict(process_wall_seconds=elapsed,startup_reconciliation=reconciliations[0])


def experiment():
    from confluent_kafka import Producer
    cid=postgres_id(); healthy(cid)
    run,topic=sw.initialize(False); waves,expected=oracle(topic)
    atomic_json(run/'db_fault_fixture.json',waves); atomic_json(run/'db_fault_expected.json',expected)
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':30000})
    hashes={}; phases=[]; prior=[0,0,0]
    check_state(run,topic,[],hashes)
    for i in (1,2):
        obj=expected[i-1]
        send(run,topic,i,waves[i-1],prior,obj['offsets'],producer)
        phase,timing=run_process(run,topic,i,obj,expected[i-2] if i>1 else None,phases)
        phases.append(phase); check_state(run,topic,expected[:i],hashes); prior=obj['offsets']
        print('BASELINE:',json.dumps(dict(step=i,metadata=phase['metadata'],**timing)),flush=True)
    ids=(run/'query_ids.json').read_bytes()
    send(run,topic,3,waves[2],prior,expected[2]['offsets'],producer)
    fault=inject(run,topic,expected,hashes,cid)
    require((run/'query_ids.json').read_bytes()==ids,'Checkpoint identities changed during fault')
    # Establish actual absence only after the database is available again.
    db_only(topic,expected[:2]); local_only(run,topic,expected,hashes)
    print('PASS: database retained revisions 1 and 2; revision 3 is still pending publication',flush=True)
    phase,timing=recover(run,topic,expected[2],phases)
    phases.append(phase)
    check_state(run,topic,expected,hashes)
    require((run/'query_ids.json').read_bytes()==ids,'Checkpoint identities changed on recovery')
    require(watermarks(topic)==[[0,x] for x in expected[2]['offsets']],'Kafka offsets changed')
    persisted=[json.loads(p.read_text()) for p in sorted(run.glob('cycle_*.json'))]
    require(persisted==phases,'Successful cycle evidence mismatch')
    summary=dict(experiment='I10.6d2',topic=topic,container_id=cid,fault=fault,recovery=timing,
        metadata=phase['metadata'],recovery_cycle_seconds=phase['seconds'],recovery_stage_inputs={s:phase[s]['input_rows'] for s in STAGES},
        prior_snapshot_bytes_unchanged=True,exact_revisions=3,publication_backlog_after=[0,0,0],limitations=[
            'Controlled connection failure before transaction starts; not a mid-transaction or uncertain-commit test.',
            'Single local PostgreSQL container; recovery timing not an availability SLA.',
            'Test-only pause at publication boundary; no production worker changes.'])
    report=run/'postgres_recovery_summary.json'; atomic_json(report,summary)
    print('RECOVERY:',json.dumps(summary),flush=True)
    print('SUCCESS: PostgreSQL publication failure and saved snapshot recovery verified; report:',report.relative_to(ROOT),flush=True)


def self_test():
    from copy import deepcopy
    _,expected=oracle('food-scan-live-123456abcdef'); obj=expected[2]
    pub=dict(run_id=obj['snapshot']['metadata']['run_id'],sha256=obj['sha256'],reader_exact_match=True,inserted=True)
    phase=dict(cycle=1,changed=False,metadata=obj['snapshot']['metadata'],publication=dict(pub,inserted=False))
    for s in STAGES: phase[s]=dict(query_id=s,run_id=s+'-recovered',input_rows=0,late_drops=0)
    old=[{s:dict(query_id=s,run_id=s+'-old') for s in STAGES}]
    check_recovery(phase,pub,obj,old)
    check_marker(pub,obj)
    require(expected_connection_failure(RuntimeError('Native helper failed; psycopg.OperationalError: Connection refused')),'Expected fault rejected')
    for msg in ('Native helper failed; ValueError: bad schema','Native helper failed; psycopg.OperationalError: password authentication failed','Connection refused'):
        require(not expected_connection_failure(RuntimeError(msg)),'Unexpected fault accepted')
    for key in ('input','insert','sha','query'):
        p=deepcopy(phase); r=deepcopy(pub)
        if key=='input': p['validation']['input_rows']=1
        elif key=='insert': r['inserted']=False
        elif key=='sha': r['sha256']='0'*64
        else: p['history']['query_id']='wrong'
        try: check_recovery(p,r,obj,old)
        except RuntimeError: pass
        else: raise RuntimeError('Negative recovery case accepted: '+key)
    with tempfile.TemporaryDirectory() as d:
        run=Path(d); hashes={}; topic=obj['snapshot']['metadata']['topic']
        for i,x in enumerate(expected,1): atomic_json(run/f'snapshot_{i:06d}.json',x)
        local_only(run,topic,expected,hashes)
        path=run/'snapshot_000001.json'; path.write_text(path.read_text()+'\n')
        try: local_only(run,topic,expected,hashes)
        except RuntimeError: pass
        else: raise RuntimeError('Changed local bytes accepted')
    print('PASS: pending snapshot oracle, refused-connection classification, recovery insertion, zero replay inputs and immutable bytes')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--run',action='store_true'); g.add_argument('--fault-worker',help=argparse.SUPPRESS)
    p.add_argument('--confirm-local-outage',action='store_true'); a=p.parse_args()
    if a.self_test: self_test()
    elif a.fault_worker: fault_child(a.fault_worker)
    else:
        require(a.confirm_local_outage,'Explicit --confirm-local-outage required; stop other database clients first')
        experiment()
