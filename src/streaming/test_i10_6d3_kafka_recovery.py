"""I10.6d.3: retained Kafka backlog across a controlled local broker restart.
Worker is offline during the outage; native consumer probe must fail.
Run in .venv-integration. Never recreate containers or resend uncertain deliveries.
"""
import argparse
import json
import re
import socket
import subprocess
import time
from uuid import uuid4
from copy import deepcopy

from .streaming_worker import ROOT, initialize, atomic_json, require
from .test_i10_6d1_worker_restart import oracle, check_state, run_process
from .test_i10_6d2_postgres_recovery import docker, state, postgres_id, healthy
from .benchmark_i10_6c1_burst import watermarks
from .benchmark_i10_6c2_repeated import send
from .test_i10_3b_live_stream import BOOTSTRAP

COMPOSE = ['docker', 'compose', '-f', 'infra/compose.kafka.yaml']


def kafka_id():
    cid = docker('compose', '-f', 'infra/compose.kafka.yaml', 'ps', '-a', '-q', 'kafka')
    require(re.fullmatch(r'[0-9a-f]{12,64}', cid) is not None, 'Expected one existing Kafka container')
    return cid


def kafka_healthy(cid):
    s = state(cid)
    require(kafka_id() == cid and s['Running'] and s.get('Health', {}).get('Status') == 'healthy', 'Original Kafka container not healthy')


def tcp_closed():
    try:
        with socket.create_connection(('127.0.0.1', 9092), timeout=2):
            return False
    except ConnectionRefusedError:
        return True


def consumer():
    from confluent_kafka import Consumer
    return Consumer({'bootstrap.servers': BOOTSTRAP, 'group.id': 'recovery-check-'+uuid4().hex,
                     'enable.auto.commit': False, 'enable.auto.offset.store': False,
                     'allow.auto.create.topics': False, 'socket.timeout.ms': 5000})


def unavailable_probe(topic):
    from confluent_kafka import KafkaException, KafkaError, TopicPartition
    c = consumer(); start = time.monotonic()
    try:
        try:
            c.get_watermark_offsets(TopicPartition(topic, 0), timeout=5, cached=False)
        except KafkaException as exc:
            err = exc.args[0]
            require(err.code() in (KafkaError._TIMED_OUT, KafkaError._TRANSPORT, KafkaError._ALL_BROKERS_DOWN),
                    'Unexpected Kafka error: '+str(err))
            return dict(error=err.name(), code=err.code(), seconds=time.monotonic()-start)
        raise RuntimeError('Kafka watermark query unexpectedly succeeded during outage')
    finally:
        c.close()


def expected_bytes(records):
    out = {}
    for r in records:
        coord = (r['partition'], r['offset'])
        require(coord not in out, 'Duplicate expected Kafka coordinate')
        out[coord] = (bytes.fromhex(r['key_hex']), bytes.fromhex(r['value_hex']))
    return out


def check_record(expected, seen, coord, key, value):
    require(coord in expected and coord not in seen and expected[coord] == (key, value),
            'Unexpected replay coordinate or payload: '+str(coord))
    seen.add(coord)


def replay(topic, records, offsets):
    from confluent_kafka import TopicPartition
    require(watermarks(topic) == [[0,x] for x in offsets], 'Kafka watermarks differ before replay')
    expected = expected_bytes(records); seen = set(); c = consumer(); start = time.monotonic()
    try:
        c.assign([TopicPartition(topic,p,0) for p in range(3)])
        while len(seen) < len(expected):
            require(time.monotonic()-start < 30, 'Replay timeout; preserve evidence')
            msg = c.poll(1)
            if msg is None: continue
            require(msg.error() is None, 'Replay consumer error: '+str(msg.error()))
            require(msg.topic() == topic, 'Unexpected topic')
            check_record(expected, seen, (msg.partition(),msg.offset()),msg.key(),msg.value())
    finally:
        c.close()
    require(seen == set(expected) and watermarks(topic) == [[0,x] for x in offsets], 'Replay not exact')
    return dict(exact_records=len(seen),seconds=time.monotonic()-start,watermarks=[[0,x] for x in offsets])


def backlog(high, published):
    require(len(high)==len(published)==3 and all(type(x) is int and x>=0 for x in [*high,*published]), 'Invalid offsets')
    require(all(h>=p for h,p in zip(high,published)), 'Kafka offsets regressed')
    return [h-p for h,p in zip(high,published)]


def outage(run, topic, cid, pgid, expected, hashes):
    kafka_healthy(cid); healthy(pgid)
    atomic_json(run/'kafka_fault_intent.json',dict(container_id=cid,topic=topic,high_offsets=expected[1]['offsets'],published_offsets=expected[0]['offsets']))
    attempted = False
    try:
        attempted = True
        subprocess.run(COMPOSE+['stop','-t','10','kafka'],cwd=ROOT,check=True,timeout=60)
        require(not state(cid)['Running'] and tcp_closed(), 'Kafka stop not confirmed')
        probe = unavailable_probe(topic)
        require(not state(cid)['Running'] and tcp_closed(), 'Kafka unexpectedly reachable during probe')
        healthy(pgid); check_state(run,topic,expected[:1],hashes)
        atomic_json(run/'kafka_fault_probe.json',probe)
        print('PASS: Kafka unavailable; native consumer probe failed as expected; PostgreSQL revision 1 unchanged',flush=True)
    finally:
        if attempted:
            start = time.monotonic()
            subprocess.run(COMPOSE+['start','--wait','--wait-timeout','180','kafka'],cwd=ROOT,check=True,timeout=210)
            kafka_healthy(cid)
            restored = time.monotonic()-start
            print('PASS: original Kafka container healthy again',flush=True)
    return dict(probe=probe,broker_start_to_healthy_seconds=restored)


def experiment():
    from confluent_kafka import Producer
    cid=kafka_id(); pgid=postgres_id(); kafka_healthy(cid); healthy(pgid)
    run,topic=initialize(False); waves,expected=oracle(topic)
    atomic_json(run/'kafka_recovery_fixture.json',waves); atomic_json(run/'kafka_recovery_expected.json',expected)
    hashes={}; phases=[]; timings=[]; prior=[0,0,0]
    def publish_wave(i):
        # A fresh producer for each wave; never reuse one across the broker outage.
        producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':30000})
        return send(run,topic,i,waves[i-1],prior,expected[i-1]['offsets'],producer)[0]
    def process(step):
        obj=expected[min(step,3)-1]
        previous=expected[min(step-1,3)-1] if step>1 else None
        phase,timing=run_process(run,topic,step,obj,previous,phases)
        phases.append(phase); check_state(run,topic,expected[:min(step,3)],hashes)
        require(watermarks(topic)==[[0,x] for x in obj['offsets']], 'Unexpected offsets after processing')
        result=dict(step=step,metadata=phase['metadata'],cycle_seconds=phase['seconds'],inserted=phase['publication']['inserted'],**timing)
        timings.append(result); print('RECOVERY STEP:',json.dumps(result),flush=True)
    check_state(run,topic,[],hashes)
    publish_wave(1); process(1); prior=expected[0]['offsets']
    ids=(run/'query_ids.json').read_bytes()
    ack=publish_wave(2); high=expected[1]['offsets']; before=backlog(high,prior)
    require(before==ack['backlog_at_send']==[4,3,3], 'Offline backlog mismatch')
    check_state(run,topic,expected[:1],hashes)
    before_replay=replay(topic,waves[0]+waves[1],high)
    fault=outage(run,topic,cid,pgid,expected,hashes)
    require(watermarks(topic)==[[0,x] for x in high], 'Kafka retained offsets changed')
    after_replay=replay(topic,waves[0]+waves[1],high)
    require(before_replay['exact_records']==after_replay['exact_records']==19, 'Unexpected retained record count')
    check_state(run,topic,expected[:1],hashes)
    print('PASS: 19 retained Kafka records exactly replayed; 10-delivery unpublished backlog preserved',flush=True)
    process(2); prior=high
    require(backlog([h for _,h in watermarks(topic)],prior)==[0,0,0], 'Backlog not recovered')
    publish_wave(3); process(3); prior=expected[2]['offsets']
    final_replay=replay(topic,sum(waves,[]),prior); process(4)
    require((run/'query_ids.json').read_bytes()==ids, 'Checkpoint identities changed')
    require([json.loads(p.read_text()) for p in sorted(run.glob('cycle_*.json'))]==phases,'Persisted cycle evidence differs')
    kafka_healthy(cid); healthy(pgid)
    summary=dict(experiment='I10.6d3',topic=topic,container_id=cid,postgres_container_id=pgid,
        fault=fault,backlog_before=before,backlog_after=[0,0,0],replay_before=before_replay,replay_after=after_replay,
        final_replay=final_replay,steps=timings,metadata=phases[-1]['metadata'],exact_revisions=3,
        stable_checkpoint_ids=True,prior_snapshot_bytes_unchanged=True,limitations=[
            'Worker stopped throughout broker outage; no active Spark query reconnect test.',
            'Only previously acknowledged deliveries tested; no sends during outage or ambiguous acknowledgements.',
            'Single broker and same persistent volume; not replication failover or production exactly-once.'])
    report=run/'kafka_recovery_summary.json'; atomic_json(report,summary)
    print('RECOVERY:',json.dumps(summary),flush=True)
    print('SUCCESS: Kafka interruption, exact retained backlog recovery and no duplicate revisions verified; report:',report.relative_to(ROOT),flush=True)


def self_test():
    waves,expected=oracle('food-scan-live-123456abcdef')
    require(backlog(expected[1]['offsets'],expected[0]['offsets'])==[4,3,3], 'Backlog oracle mismatch')
    records=waves[0]+waves[1]; want=expected_bytes(records); seen=set()
    for coord,(key,value) in want.items(): check_record(want,seen,coord,key,value)
    require(len(seen)==19 and len(expected_bytes(sum(waves,[])))==28, 'Replay oracle mismatch')
    coord=next(iter(want)); key,value=want[coord]
    def reject(fn):
        try: fn()
        except RuntimeError: return
        raise RuntimeError('Negative case accepted')
    reject(lambda: check_record(want,seen,coord,key,value))
    reject(lambda: check_record(want,set(),coord,key,value+b'x'))
    reject(lambda: check_record(want,set(),(3,0),key,value))
    reject(lambda: expected_bytes(records+[deepcopy(records[0])]))
    reject(lambda: backlog([0,0,0],[1,0,0]))
    print('PASS: retained byte replay oracle, 10-delivery backlog, final coordinates and five negative checks')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--run',action='store_true')
    p.add_argument('--confirm-local-outage',action='store_true'); a=p.parse_args()
    if a.self_test: self_test()
    else:
        require(a.confirm_local_outage,'Explicit --confirm-local-outage required; stop other Kafka clients first')
        experiment()
