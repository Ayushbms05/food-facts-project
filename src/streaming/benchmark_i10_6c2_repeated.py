"""I10.6c2: repeated, closed-loop bursts into a warm bounded worker.
Run in .venv-integration. One fresh topic per trial, no service disruption.
"""
import argparse
from datetime import datetime, timezone
import json
import os
import statistics
import subprocess
import time
from uuid import uuid4

from .benchmark_i10_6c1_burst import workload, watermarks, percentile
from .streaming_worker import (ROOT, BASE, MAX_ROWS, initialize, atomic_json,
    decisions, snapshot_for, latest, require)
from .test_i10_3b_live_stream import BOOTSTRAP
from .test_i10_3c1_validate_dedup import canonical, classify
from .analytics_db_access import reader_connection, load_snapshot

WAVES = 5
SIZE = 1000
INTERVAL = 10
TOPIC = 'food-scan-live-123456abcdef'


def plan(topic):
    require(WAVES * SIZE <= MAX_ROWS, 'Worker cap exceeded')
    anchor = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    offsets = [0, 0, 0]; waves = []; expected = []; rows = []; previous = None
    for i in range(1, WAVES+1):
        wave = workload(SIZE)
        for r in wave:
            p = r['partition']; r['offset'] = offsets[p]; offsets[p] += 1
            if r['event'] is not None:
                r['event']['event_time'] = anchor
                r['value_hex'] = canonical(r['event']).encode().hex()
            reason, payload, eid, ts = classify(bytes.fromhex(r['key_hex']), bytes.fromhex(r['value_hex']))
            require(reason == r['reason'] and (json.loads(payload) if payload else None) == r['event'], 'Fixture mismatch')
            rows.append(dict(topic=topic, partition=p, offset=r['offset'], reason=reason,
                             event_json=payload, event_id=eid, event_time_text=ts))
        records, high, events = decisions(rows, topic)
        obj, changed = snapshot_for(topic, i, records, high, events, [], previous)
        m = obj['snapshot']['metadata']; n = i*SIZE
        require(changed and (m['received'],m['history_count'],m['duplicates'],m['rejected'],m['finalized_events'],m['pending_events']) ==
                (n,8*n//10,n//10,n//10,0,8*n//10), 'Cumulative oracle mismatch')
        waves.append(wave); expected.append(obj); previous = obj
    return waves, expected


def send(run, topic, wave, records, prior, target, producer):
    require(watermarks(topic) == [[0,x] for x in prior], 'Unexpected offsets before wave; stop')
    atomic_json(run/f'repeated_intent_{wave}.json',dict(wave=wave,prior=prior,target=target))
    acks = {}; errors = []
    def cb(coord, started):
        def delivered(err,msg):
            if err is not None: errors.append(str(err)); return
            if (msg.partition(),msg.offset()) != coord or coord in acks: errors.append('Coordinate mismatch'); return
            acks[coord] = (time.monotonic()-started)*1000
        return delivered
    start = time.monotonic()
    for r in records:
        coord = (r['partition'],r['offset'])
        producer.produce(topic,partition=coord[0],key=bytes.fromhex(r['key_hex']),value=bytes.fromhex(r['value_hex']),on_delivery=cb(coord,time.monotonic()))
        producer.poll(0)
    pending = producer.flush(45); end = time.monotonic()
    require(pending==0 and not errors and set(acks)=={(r['partition'],r['offset']) for r in records}, 'Delivery uncertain; do not resend')
    require(watermarks(topic)==[[0,x] for x in target], 'Unexpected offsets after wave')
    result = dict(wave=wave,acknowledged=len(acks),seconds=end-start,deliveries_per_second=len(acks)/(end-start),
        callback_ms_p50=statistics.median(acks.values()),callback_ms_p95=percentile(list(acks.values()),.95),
        backlog_at_send=[b-a for a,b in zip(prior,target)])
    atomic_json(run/f'repeated_ack_{wave}.json',result)
    print('ACK:',json.dumps(result),flush=True)
    return result,start,end


def check_phase(phase, expected, cycle, changed):
    require(phase['cycle']==cycle and phase['changed'] is changed and phase['publication']['inserted'] is changed and
        phase['metadata']==expected['snapshot']['metadata'] and phase['publication']['sha256']==expected['sha256'] and
        phase['publication']['reader_exact_match'] is True and phase['validation']['input_rows']==(SIZE if changed else 0) and
        all(phase[k]['late_drops']==0 for k in ('validation','history','windows')), 'Unexpected cycle or split wave; inspect log, do not resend')


def wait_phase(proc, log, expected, cycle, changed):
    deadline = time.monotonic()+240
    while time.monotonic()<deadline:
        phases=[]
        for line in log.read_text(errors='replace').splitlines():
            if line.startswith('PASS: {'):
                try: phases.append(json.loads(line[6:]))
                except json.JSONDecodeError: continue
        if len(phases)>=cycle:
            observed=time.monotonic(); phase=phases[cycle-1]; check_phase(phase,expected,cycle,changed)
            return phase,observed
        require(proc.poll() is None,'Worker exited before expected cycle; inspect '+str(log))
        time.sleep(.1)
    raise RuntimeError('Cycle observation timeout; inspect '+str(log))


def trial():
    from confluent_kafka import Producer
    run,topic=initialize(False); waves,expected=plan(topic)
    atomic_json(run/'repeated_fixture.json',waves); atomic_json(run/'repeated_expected.json',expected)
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':30000})
    log=run/'repeated_worker.log'; results=[]; phases=[]; prior=[0,0,0]
    ack,start,end=send(run,topic,1,waves[0],prior,expected[0]['offsets'],producer)
    first_send=start
    cmd=[str(ROOT/'.venv/bin/python'),'-m','src.streaming.streaming_worker','--run-id',topic.rsplit('-',1)[1],
         '--cycles',str(WAVES+1),'--interval',str(INTERVAL)]
    env=dict(os.environ,SPARK_LOCAL_IP='127.0.0.1',PYSPARK_PYTHON=str(ROOT/'.venv/bin/python'))
    with log.open('x') as out:
        proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=out,stderr=subprocess.STDOUT)
        try:
            for i in range(1,WAVES+1):
                obj=expected[i-1]
                if i>1:
                    ack,start,end=send(run,topic,i,waves[i-1],expected[i-2]['offsets'],obj['offsets'],producer)
                phase,observed=wait_phase(proc,log,obj,i,True); phases.append(phase)
                after=watermarks(topic)
                require(after==[[0,x] for x in obj['offsets']],'Unexpected topic growth')
                result=dict(**ack,cycle_seconds=phase['seconds'],cycle_deliveries_per_second=SIZE/phase['seconds'],
                    publication_seconds=phase['publication']['seconds'],send_to_verified_log_seconds=observed-start,
                    flush_to_verified_log_seconds=observed-end,backlog_after=[h-o for (_,h),o in zip(after,obj['offsets'])])
                require(result['backlog_after']==[0]*3,'Backlog remains')
                results.append(result); atomic_json(run/f'repeated_result_{i}.json',result)
                print('WAVE:',json.dumps(result),flush=True)
            final_observed=observed
            idle,_=wait_phase(proc,log,expected[-1],WAVES+1,False); phases.append(idle)
            require(proc.wait(timeout=60)==0,'Worker failed on exit')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=20)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    require(latest(run,topic)==(WAVES,expected[-1]),'Final local revision mismatch')
    require(all(json.loads((run/f'snapshot_{i:06d}.json').read_text())==obj for i,obj in enumerate(expected,1)),'Prior local snapshot mismatch')
    require(len(list(run.glob('cycle_*.json')))==WAVES+1,'Unexpected persisted cycle count')
    for stage in ('validation','history','windows'):
        require(len({p[stage]['query_id'] for p in phases})==1 and len({p[stage]['run_id'] for p in phases})==WAVES+1,'Checkpoint identity mismatch')
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        ids=conn.execute('SELECT run_id FROM analytics.pipeline_runs WHERE topic=%s ORDER BY run_id',(topic,)).fetchall()
        require(ids==[(obj['snapshot']['metadata']['run_id'],) for obj in expected],'Unexpected database revisions')
        require(all(load_snapshot(conn,rid)==obj['snapshot'] for (rid,),obj in zip(ids,expected)),'Database oracle mismatch')
    require(watermarks(topic)==[[0,x] for x in expected[-1]['offsets']],'Final offsets changed')
    summary=dict(experiment='I10.6c2',topic=topic,directory=str(run.relative_to(ROOT)),waves=results,
        metadata=expected[-1]['snapshot']['metadata'],idle_cycle_seconds=idle['seconds'],
        first_send_to_last_verified_seconds=final_observed-first_send,
        achieved_closed_loop_deliveries_per_second=WAVES*SIZE/(final_observed-first_send),exact_revisions=WAVES)
    atomic_json(run/'repeated_summary.json',summary); print('TRIAL:',json.dumps(summary),flush=True); return summary


def self_test():
    waves,expected=plan(TOPIC)
    require(len(waves)==len(expected)==WAVES and all(len(w)==SIZE for w in waves),'Wrong plan size')
    require(expected[-1]['offsets']==[1670,1665,1665],'Unexpected final offsets')
    for i,obj in enumerate(expected,1):
        phase=dict(cycle=i,changed=True,metadata=obj['snapshot']['metadata'],publication=dict(inserted=True,sha256=obj['sha256'],reader_exact_match=True),
            validation=dict(input_rows=SIZE,late_drops=0),history=dict(late_drops=0),windows=dict(late_drops=0))
        check_phase(phase,obj,i,True)
        try: check_phase(dict(phase,changed=False),obj,i,True)
        except RuntimeError: pass
        else: raise RuntimeError('Negative check failed')
    print('PASS: five cumulative wave oracles, final offsets, phase checks and negative cases')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--trials',type=int,choices=(1,3)); a=p.parse_args()
    if a.self_test: self_test()
    else:
        require(os.environ.get('JAVA_HOME') and (ROOT/'.venv/bin/python').is_file(),'Set Java 17 and use existing Spark environment')
        trials=[trial() for _ in range(a.trials)]
        cold=[t['waves'][0]['cycle_seconds'] for t in trials]; warm=[w['cycle_seconds'] for t in trials for w in t['waves'][1:]]
        summary=dict(trials=trials,cold_cycle_seconds_median=statistics.median(cold),warm_cycle_seconds_median=statistics.median(warm),
            warm_cycle_seconds_p95=percentile(warm,.95),warm_cycle_deliveries_per_second_median=statistics.median([SIZE/s for s in warm]),
            warm_send_to_verified_log_seconds_median=statistics.median([w['send_to_verified_log_seconds'] for t in trials for w in t['waves'][1:]]),
            achieved_closed_loop_deliveries_per_second_median=statistics.median([t['achieved_closed_loop_deliveries_per_second'] for t in trials]))
        path=BASE/f'i10_6c2_repeated_{uuid4().hex[:12]}.json'; atomic_json(path,summary)
        print('SUMMARY:',json.dumps({k:v for k,v in summary.items() if k!='trials'}),flush=True)
        print('SUCCESS: repeated warm-worker benchmark verified; report:',path.relative_to(ROOT),flush=True)
