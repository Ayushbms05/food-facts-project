"""Bounded single-burst benchmark; run using .venv-integration on the existing Mac.
Fresh topic/checkpoints per trial; no real users, no API calls or service outages.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
import statistics
import subprocess
import time
from uuid import uuid4

from .streaming_worker import (ROOT, BASE, MAX_ROWS, atomic_json, initialize,
    decisions, snapshot_for, latest, require)
from .scan_event_schema import fixtures, validate_event
from .test_i10_3b_live_stream import BOOTSTRAP
from .test_i10_3c1_validate_dedup import canonical, classify
from .analytics_db_access import reader_connection, load_snapshot

SIZES = (100, 1000, 5000)


def workload(n):
    require(n in SIZES and n <= MAX_ROWS, 'Unsupported bounded workload')
    templates = fixtures()
    anchor = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    records = []; offsets = [0, 0, 0]; group = None
    for i in range(n):
        slot = i % 10
        if slot < 8:
            event = dict(templates[(i//10*8+slot) % len(templates)], event_id=str(uuid4()), event_time=anchor)
            validate_event(event)
            if slot == 0: group = event
        elif slot == 8: event = group
        else: event = None
        key = event['event_id'].encode() if event else b'bad'
        val = canonical(event).encode() if event else b'{broken'
        p = i % 3
        records.append(dict(partition=p, offset=offsets[p], reason='valid' if event else 'invalid_json',
                            event=event, key_hex=key.hex(), value_hex=val.hex()))
        offsets[p] += 1
    return records


def oracle(records, topic):
    rows = []
    for r in records:
        reason, payload, eid, ts = classify(bytes.fromhex(r['key_hex']), bytes.fromhex(r['value_hex']))
        require(reason == r['reason'] and (json.loads(payload) if payload else None) == r['event'], 'Fixture mismatch')
        rows.append(dict(topic=topic, partition=r['partition'], offset=r['offset'], reason=reason,
                         event_json=payload, event_id=eid, event_time_text=ts))
    parsed, offsets, events = decisions(rows, topic)
    obj, changed = snapshot_for(topic, 1, parsed, offsets, events, [])
    n = len(records); m = obj['snapshot']['metadata']
    require(changed and (m['received'], m['rejected'], m['duplicates'], m['history_count'], m['finalized_events'], m['pending_events']) ==
            (n,n//10,n//10,8*n//10,0,8*n//10), 'Benchmark oracle counts mismatch')
    return obj


def percentile(values, q):
    return sorted(values)[math.ceil(q*len(values))-1]


def watermarks(topic):
    from confluent_kafka import Consumer, TopicPartition
    c = Consumer({'bootstrap.servers':BOOTSTRAP, 'group.id':'bench-check-'+uuid4().hex,
                  'enable.auto.commit':False,'enable.auto.offset.store':False,'allow.auto.create.topics':False})
    try:
        return [list(c.get_watermark_offsets(TopicPartition(topic,p),timeout=5,cached=False)) for p in range(3)]
    finally: c.close()


def publish(run, topic, records, expected):
    from confluent_kafka import Producer
    require(watermarks(topic)==[[0,0]]*3,'Topic not empty; stop')
    atomic_json(run/'benchmark_intent.json', {'topic':topic,'count':len(records)})
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':30000})
    acks={}; errors=[]
    def callback(coord, started):
        def ack(err,msg):
            if err is not None: errors.append(str(err)); return
            observed=(msg.partition(),msg.offset())
            if observed!=coord or coord in acks: errors.append('Ack coordinate mismatch'); return
            acks[coord]=time.monotonic()-started
        return ack
    start=time.monotonic()
    for r in records:
        coord=(r['partition'],r['offset']); enqueued=time.monotonic()
        producer.produce(topic,partition=coord[0],key=bytes.fromhex(r['key_hex']),value=bytes.fromhex(r['value_hex']),on_delivery=callback(coord,enqueued))
        producer.poll(0)
    pending=producer.flush(45); ack_end=time.monotonic()
    require(pending==0 and not errors and set(acks)=={(r['partition'],r['offset']) for r in records},'Unconfirmed publication; do not resend')
    after=watermarks(topic)
    require(after==[[0,x] for x in expected['offsets']],'Kafka offsets mismatch')
    lat=[1000*x for x in acks.values()]
    summary=dict(acknowledged=len(acks),watermarks=after,seconds=ack_end-start,
        deliveries_per_second=len(acks)/(ack_end-start), callback_ms_p50=statistics.median(lat), callback_ms_p95=percentile(lat,.95))
    atomic_json(run/'benchmark_ack.json', summary)
    return summary, start, ack_end


def run_worker(run, topic, ack_end):
    suffix=topic.rsplit('-',1)[1]
    env=dict(os.environ,SPARK_LOCAL_IP='127.0.0.1',PYSPARK_PYTHON=str(ROOT/'.venv/bin/python'))
    cmd=[str(ROOT/'.venv/bin/python'),'-m','src.streaming.streaming_worker','--run-id',suffix,'--cycles','2','--interval','0']
    log=run/'benchmark_worker.log'; start=time.monotonic(); observed=None
    with log.open('x') as out:
        proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=out,stderr=subprocess.STDOUT)
        try:
            while True:
                exited = proc.poll() is not None
                if observed is None:
                    # Read only complete lines; a concurrent writer can leave a partial final line.
                    for line in log.read_text(errors='replace').splitlines():
                        if line.startswith('PASS: {'):
                            try: phase=json.loads(line[6:])
                            except json.JSONDecodeError: continue
                            if phase['changed'] and phase['publication']['reader_exact_match']:
                                observed=time.monotonic(); break
                if exited: break
                require(time.monotonic()-start<900,'Worker exceeded 900-second trial limit')
                time.sleep(.1)
            require(proc.returncode==0,'Worker failed; inspect '+str(log))
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=20)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    require(observed is not None,'No verified publication observed in worker output')
    return dict(process_wall_seconds=time.monotonic()-start,launch_to_first_verified_log_seconds=observed-start,
                last_ack_to_first_verified_log_seconds=observed-ack_end)


def trial(n):
    run,topic=initialize(False)
    records=workload(n); expected=oracle(records,topic)
    atomic_json(run/'benchmark_fixture.json',records)
    atomic_json(run/'benchmark_expected.json',expected)
    ack, send_start, ack_end=publish(run,topic,records,expected)
    print('ACK:',json.dumps({'deliveries':n,**ack}),flush=True)
    timing=run_worker(run,topic,ack_end)
    count,obj=latest(run,topic)
    require(count==1 and obj==expected,'Exact snapshot oracle mismatch')
    cycles=[json.loads(p.read_text()) for p in sorted(run.glob('cycle_*.json'))]
    require(len(cycles)==2 and [c['cycle'] for c in cycles]==[1,2],'Unexpected cycle count')
    c1,c2=cycles
    require(c1['changed'] and c1['publication']['inserted'] and c1['validation']['input_rows']==n and
        not c2['changed'] and not c2['publication']['inserted'] and c2['validation']['input_rows']==0 and
        all(c['publication']['reader_exact_match'] and c['publication']['sha256']==expected['sha256'] and
            c['metadata']==expected['snapshot']['metadata'] and all(c[k]['late_drops']==0 for k in ('validation','history','windows')) for c in cycles), 'Cycle verification failed')
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        ids=conn.execute('SELECT run_id FROM analytics.pipeline_runs WHERE topic=%s ORDER BY run_id',(topic,)).fetchall()
        require(ids==[(expected['snapshot']['metadata']['run_id'],)],'Unexpected published revisions')
        require(load_snapshot(conn,ids[0][0])==expected['snapshot'],'Exact database oracle mismatch')
    after=watermarks(topic); require(after==ack['watermarks'],'Topic changed during isolated benchmark')
    backlog=[high-offset for (_,high),offset in zip(after,obj['offsets'])]; require(backlog==[0]*3,'Publication backlog nonzero')
    result=dict(experiment='I10.6c1',topic=topic,directory=str(run.relative_to(ROOT)),deliveries=n,metadata=obj['snapshot']['metadata'],
        producer=ack,timing=timing, cycle_seconds=c1['seconds'], cycle_deliveries_per_second=n/c1['seconds'],
        publication_seconds=c1['publication']['seconds'],idle_cycle_seconds=c2['seconds'],
        publication_backlog_before=[high for _,high in ack['watermarks']],publication_backlog_after=backlog,
        reader_exact_match=True,one_revision=True,first_verified_log_from_send_start_seconds=(ack_end-send_start)+timing['last_ack_to_first_verified_log_seconds'])
    atomic_json(run/'benchmark_result.json',result)
    print('RESULT:',json.dumps(result),flush=True); return result


def self_test():
    for n in SIZES:
        r=workload(n); obj=oracle(r,'food-scan-live-123456abcdef')
        require(sum(obj['offsets'])==n and max(obj['offsets'])-min(obj['offsets'])<=1,'Offset distribution mismatch')
    require(percentile([1,2,3,4],.95)==4,'Percentile mismatch')
    r=workload(100); r[0]['reason']='invalid_json'
    try: oracle(r,'food-scan-live-123456abcdef')
    except RuntimeError: pass
    else: raise RuntimeError('Negative fixture test failed')
    print('PASS: 100/1000/5000 delivery oracles, partition balance, percentile and invalid fixture rejection')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--size',type=int,choices=SIZES); g.add_argument('--all',action='store_true'); a=p.parse_args()
    if a.self_test: self_test()
    else:
        require(os.environ.get('JAVA_HOME') and (ROOT/'.venv/bin/python').is_file(),'Set Java 17 and use existing Spark environment')
        results=[trial(n) for n in (SIZES if a.all else (a.size,))]
        path=BASE/f'i10_6c1_burst_{uuid4().hex[:12]}.json'; atomic_json(path,results)
        print('SUCCESS: bounded burst benchmark verified; report:',path.relative_to(ROOT),flush=True)
