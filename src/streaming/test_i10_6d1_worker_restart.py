"""I10.6d.1: controlled process restarts with existing Kafka/Spark/Postgres pipeline.
Run with .venv-integration; no container outages, no existing topic mutations.
"""
import argparse
import ast
import hashlib
import json
import os
import signal
import subprocess
import time

from .streaming_worker import (ROOT, initialize, atomic_json, decisions,
    expected_windows, snapshot_for, latest, require)
from .test_i10_4a_historical_pipeline import plan
from .test_i10_3c1_validate_dedup import classify
from .benchmark_i10_6c1_burst import watermarks
from .benchmark_i10_6c2_repeated import send
from .analytics_db_access import reader_connection, load_snapshot
from .test_i10_3b_live_stream import BOOTSTRAP
from .live_demo import check_meta

STAGES = ('validation', 'history', 'windows')
INPUTS = ((9, 9, 6), (10, 10, 4), (9, 9, 9), (0, 0, 0))


def oracle(topic):
    _, waves = plan()
    rows = []; expected = []; previous = None
    for i, wave in enumerate(waves, 1):
        for r in wave:
            reason, payload, eid, ts = classify(bytes.fromhex(r['key_hex']), bytes.fromhex(r['value_hex']))
            require(reason == r['reason'] and (json.loads(payload) if payload else None) == r['event'], 'Fixture mismatch')
            rows.append(dict(topic=topic, partition=r['partition'], offset=r['offset'], reason=reason,
                event_json=payload, event_id=eid, event_time_text=ts))
        records, offsets, events = decisions(rows, topic)
        keys = ('window_start_epoch','window_end_epoch','origin','event_type','status','event_count')
        windows = [dict(zip(keys, (*k, v))) for k, v in expected_windows(events).items()]
        obj, changed = snapshot_for(topic, i, records, offsets, events, windows, previous)
        require(changed, 'Expected changed revision'); check_meta(obj, i)
        expected.append(obj); previous = obj
    return waves, expected


def check_publication(pub, obj, inserted):
    require(pub['run_id'] == obj['snapshot']['metadata']['run_id'] and pub['sha256'] == obj['sha256']
        and pub['inserted'] is inserted and pub['reader_exact_match'] is True, 'Publication mismatch')


def check_phase(phase, obj, step, old_phases):
    changed = step < 4
    require(phase['cycle'] == 1 and phase['changed'] is changed and phase['metadata'] == obj['snapshot']['metadata'], 'Unexpected cycle or counts')
    check_publication(phase['publication'], obj, changed)
    for stage, count in zip(STAGES, INPUTS[step-1]):
        p = phase[stage]
        require(p['input_rows'] == count and p['late_drops'] == 0, 'Unexpected stage input or late drop: '+stage)
        require(all(p['query_id'] == old[stage]['query_id'] and p['run_id'] != old[stage]['run_id'] for old in old_phases), 'Checkpoint identity or query run mismatch: '+stage)


def check_state(run, topic, expected, hashes):
    n = len(expected)
    require(latest(run, topic) == (n, expected[-1] if n else None), 'Unexpected local revision count or latest snapshot')
    for i, obj in enumerate(expected, 1):
        path = run/f'snapshot_{i:06d}.json'
        raw = path.read_bytes()
        require(json.loads(raw) == obj, 'Local revision differs from oracle')
        digest = hashlib.sha256(raw).hexdigest()
        require(hashes.setdefault(path.name, digest) == digest, 'Prior snapshot bytes changed')
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        ids = conn.execute('SELECT run_id FROM analytics.pipeline_runs WHERE topic=%s ORDER BY run_id',(topic,)).fetchall()
        require(ids == [(obj['snapshot']['metadata']['run_id'],) for obj in expected], 'Unexpected database revisions')
        for (rid,), obj in zip(ids, expected):
            require(load_snapshot(conn, rid) == obj['snapshot'], 'Database oracle mismatch')


def run_process(run, topic, step, expected, previous, old_phases):
    cmd = [str(ROOT/'.venv/bin/python'), '-m', 'src.streaming.streaming_worker', '--run-id', topic.rsplit('-',1)[1], '--cycles', '1', '--interval', '0']
    env = dict(os.environ, SPARK_LOCAL_IP='127.0.0.1', PYSPARK_PYTHON=str(ROOT/'.venv/bin/python'))
    log = run/f'restart_worker_{step}.log'; start = time.monotonic()
    with log.open('x') as out:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            require(proc.wait(timeout=300) == 0, 'Worker failed; inspect '+str(log))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try: proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL); proc.wait()
            raise RuntimeError('Worker timed out; preserve checkpoints and inspect '+str(log))
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try: proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL); proc.wait()
    elapsed = time.monotonic()-start
    lines = log.read_text(errors='replace').splitlines()
    phases = [json.loads(line[6:]) for line in lines if line.startswith('PASS: {')]
    reconciliations = [ast.literal_eval(line.split(': ',1)[1]) for line in lines if line.startswith('Reconciliation: ')]
    require(len(phases)==1 and 'SUCCESS: worker cycles complete.' in lines, 'Unexpected worker log; inspect '+str(log))
    require(len(reconciliations)==int(previous is not None), 'Startup reconciliation missing or repeated')
    if previous is not None: check_publication(reconciliations[0], previous, False)
    check_phase(phases[0], expected, step, old_phases)
    return phases[0], dict(process_wall_seconds=elapsed, startup_reconciliation=reconciliations[0] if reconciliations else None)


def experiment():
    from confluent_kafka import Producer
    run, topic = initialize(False)
    waves, expected = oracle(topic)
    atomic_json(run/'restart_fixture.json', waves); atomic_json(run/'restart_expected.json', expected)
    producer = Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':30000})
    hashes = {}; phases = []; results = []; prior = [0,0,0]
    check_state(run, topic, [], hashes)
    for step in range(1,5):
        n = min(step,3); obj = expected[n-1]
        if step < 4:
            # The previous worker process has exited before this wave is sent.
            ack, _, _ = send(run, topic, step, waves[step-1], prior, obj['offsets'], producer)
            backlog = [h-o for (_,h),o in zip(watermarks(topic),prior)]
            require(backlog == ack['backlog_at_send'] and sum(backlog)==len(waves[step-1]), 'Offline backlog mismatch')
            check_state(run, topic, expected[:step-1], hashes)
        else:
            require(watermarks(topic)==[[0,x] for x in prior], 'Unexpected extra deliveries')
            backlog = [0,0,0]
        previous = expected[min(step-1,3)-1] if step>1 else None
        phase, timing = run_process(run, topic, step, obj, previous, phases)
        phases.append(phase)
        check_state(run, topic, expected[:n], hashes)
        require(watermarks(topic)==[[0,x] for x in obj['offsets']], 'Unexpected final Kafka offsets')
        prior = obj['offsets']
        result = dict(step=step, backlog_before=backlog, backlog_after=[0,0,0], metadata=phase['metadata'],
            inserted=phase['publication']['inserted'], cycle_seconds=phase['seconds'], **timing)
        results.append(result); atomic_json(run/f'restart_result_{step}.json',result)
        print('RESTART:',json.dumps(result),flush=True)
    persisted=[json.loads(p.read_text()) for p in sorted(run.glob('cycle_*.json'))]
    require(persisted==phases, 'Persisted cycle evidence differs')
    summary=dict(experiment='I10.6d1',topic=topic,directory=str(run.relative_to(ROOT)),worker_processes=4,
        clean_restarts=3,exact_revisions=3,stable_checkpoint_ids=True,distinct_query_run_ids=True,
        prior_snapshot_bytes_unchanged=True,steps=results,limitations=[
            'Controlled graceful process exits only; no forced termination or failure during a transaction.',
            'Local synthetic workload, single broker; not an end-to-end exactly-once guarantee.',
            'Wall time includes worker startup, processing and shutdown; not outage recovery SLA.'])
    report=run/'restart_summary.json'; atomic_json(report,summary)
    print('SUCCESS: three controlled worker restarts, exact backlog recovery, stable checkpoints and no duplicate revisions verified; report:',report.relative_to(ROOT),flush=True)


def self_test():
    from copy import deepcopy
    waves, expected=oracle('food-scan-live-123456abcdef'); phases=[]
    require([len(w) for w in waves]==[9,10,9], 'Unexpected wave sizes')
    for step in range(1,5):
        obj=expected[min(step,3)-1]; m=obj['snapshot']['metadata']; changed=step<4
        phase=dict(cycle=1, changed=changed, metadata=m,publication=dict(run_id=m['run_id'],sha256=obj['sha256'],inserted=changed,reader_exact_match=True))
        for stage,count in zip(STAGES,INPUTS[step-1]): phase[stage]=dict(query_id=stage,run_id=f'{stage}-{step}',input_rows=count,late_drops=0)
        check_phase(phase,obj,step,phases)
        for key in ('input_rows','query_id','run_id','late_drops'):
            if step==1 and key in ('query_id','run_id'): continue
            bad=deepcopy(phase); bad['history'][key] = {'input_rows':999,'query_id':'wrong','run_id':'history-1','late_drops':1}[key]
            try: check_phase(bad,obj,step,phases)
            except RuntimeError: pass
            else: raise RuntimeError('Negative phase check failed: '+key)
        bad=deepcopy(phase); bad['publication']['inserted']=not changed
        try: check_phase(bad,obj,step,phases)
        except RuntimeError: pass
        else: raise RuntimeError('Unexpected insertion accepted')
        phases.append(phase)
    print('PASS: three cumulative restart oracles, idle restart, checkpoint identities, publication and negative checks')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--run',action='store_true'); a=p.parse_args()
    if a.self_test: self_test()
    else: experiment()
