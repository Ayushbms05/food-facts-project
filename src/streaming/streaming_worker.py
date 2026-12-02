"""I10.6b bounded synthetic streaming worker. Run with .venv (Spark).
Serial AvailableNow drains, immutable snapshots, fail closed on late/conflicting input.
"""
import argparse
from collections import Counter
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from uuid import uuid4

from .test_i10_3b_live_stream import ROOT, BASE, PACKAGE, native_call, require
from .test_i10_4a_historical_pipeline import process_cycle, plan, verify_history, verify_windows, PUBLISH_MODULE
from .test_i10_3c1_validate_dedup import canonical, verify_validation
from .test_i10_4b_analytics_storage import build_snapshot, digest, validate_snapshot
from .scan_event_schema import validate_event

MAX_ROWS=10000
WRITER='src.streaming.analytics_db_writer'
STAGES=('validated','history','finalized')
REASONS={'valid','invalid_payload_size','invalid_json','invalid_schema','key_mismatch'}


def atomic_json(path,obj):
    require(not path.exists(),'Refusing to overwrite '+str(path))
    fd,name=tempfile.mkstemp(prefix='.pending-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as out:
            json.dump(obj,out,sort_keys=True,indent=2,allow_nan=False); out.write('\n'); out.flush(); os.fsync(out.fileno())
        # Exclusive creation; no replacement of an existing revision.
        os.link(name,path)
    finally: os.unlink(name)


def native(module,*args):
    p=subprocess.run([str(ROOT/'.venv-integration/bin/python'),'-m',module,*map(str,args)],cwd=ROOT,capture_output=True,text=True,timeout=100)
    require(p.returncode==0,'Native helper failed; inspect before retry:\n'+p.stderr[-4000:])
    return json.loads(p.stdout)


def decisions(rows,topic):
    records=[]; ids={}; offsets=[0,0,0]
    for row in sorted(map(dict,rows),key=lambda r:(r['partition'],r['offset'])):
        p,o=row['partition'],row['offset']; reason=row['reason']
        require(row['topic']==topic and type(p) is int and p in range(3) and type(o) is int and o==offsets[p],'Missing/repeated Kafka coordinate')
        offsets[p]+=1; require(reason in REASONS,'Unknown decision')
        event=None
        if reason=='valid':
            event=validate_event(json.loads(row['event_json']))
            require(canonical(event)==row['event_json'] and event['event_id']==row['event_id'] and event['event_time']==row['event_time_text'],'Invalid canonical decision')
            require(ids.setdefault(event['event_id'],event)==event,'Conflicting duplicate ID; stop')
        else: require(all(row[k] is None for k in ('event_json','event_id','event_time_text')),'Invalid payload retained')
        records.append(dict(partition=p,offset=o,reason=reason,event=event))
    return records,offsets,ids


def expected_windows(events):
    seconds=[int(datetime.fromisoformat(e['event_time'].replace('Z','+00:00')).timestamp()) for e in events.values()]
    if not seconds: return Counter()
    watermark=max(seconds)-120
    result=Counter()
    for e,t in zip(events.values(),seconds):
        start=t//60*60
        if start+60<=watermark: result[start,start+60,e['origin'],e['event_type'],e['status']]+=1
    return result


def snapshot_for(topic,revision,records,offsets,events,windows,previous=None):
    source=digest(records)
    if previous:
        old=previous['snapshot']['metadata']; old_offsets=previous['offsets']
        require(all(a<=b for a,b in zip(old_offsets,offsets)),'Kafka input shrank')
        prefix=[r for r in records if r['offset']<old_offsets[r['partition']]]
        require(len(prefix)==old['received'] and digest(prefix)==old['source_sha256'],'Previously published input changed')
        if source==old['source_sha256']: revision-=1
    counts=Counter(r['reason'] for r in records); finalized=sum(r['event_count'] for r in windows)
    meta=dict(run_id=f'i10_6_stream_{topic.rsplit("-",1)[1]}_r{revision:06d}',topic=topic,source_sha256=source,
              received=len(records),rejected=len(records)-counts['valid'],duplicates=counts['valid']-len(events),history_count=len(events),
              finalized_events=finalized,pending_events=len(events)-finalized)
    s=build_snapshot(list(events.values()),windows,meta)
    if previous:
        require(meta['history_count']>=old['history_count'] and meta['finalized_events']>=old['finalized_events'],'Cumulative counts shrank')
        require({tuple(r) for r in previous['snapshot']['tables']['minute_counts']} <= {tuple(r) for r in s['tables']['minute_counts']},'Finalized window changed')
    obj=dict(snapshot=s,sha256=digest(s),offsets=offsets)
    if previous and source==previous['snapshot']['metadata']['source_sha256']:
        require(obj==previous,'No-input snapshot changed; inspect before proceeding'); return previous,False
    return obj,True


def latest(run,topic):
    paths=sorted(run.glob('snapshot_*.json')); previous=None
    for i,path in enumerate(paths,1):
        require(path.name==f'snapshot_{i:06d}.json','Revision sequence invalid')
        obj=json.loads(path.read_text()); s=obj['snapshot']; validate_snapshot(s)
        require(s['metadata']['run_id']==f'i10_6_stream_{topic.rsplit("-",1)[1]}_r{i:06d}' and s['metadata']['topic']==topic and digest(s)==obj['sha256'],'Invalid saved revision')
        require(len(obj['offsets'])==3 and all(type(n) is int and n>=0 for n in obj['offsets']) and sum(obj['offsets'])==s['metadata']['received'],'Invalid saved offsets')
        previous=obj
    return len(paths),previous


def publish(path,obj):
    result=native(WRITER,'--publish-snapshot',path)
    require(result['reader_exact_match'] is True and result['sha256']==obj['sha256'] and result['run_id']==obj['snapshot']['metadata']['run_id'],'Publisher readback mismatch')
    return result


def worker(run,topic,cycles,interval,demo=False):
    import pyspark
    from pyspark.sql import SparkSession,functions as F
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4')
    with (run/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        revision,previous=latest(run,topic)
        if previous:
            # Reconcile any locally prepared revision before consuming more input.
            print('Reconciliation:',publish(run/f'snapshot_{revision:06d}.json',previous),flush=True)
        spark=None; query=None
        try:
            spark=(SparkSession.builder.appName('FoodFacts-I10.6b').master('local[2]')
                   .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
                   .config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false')
                   .config('spark.sql.streaming.noDataMicroBatches.enabled','true')
                   .config('spark.sql.streaming.numRecentProgressUpdates','1000')
                   .config('spark.jars.packages',PACKAGE).getOrCreate())
            require(spark.version=='4.1.4','Unexpected JVM Spark version'); spark.sparkContext.setLogLevel('WARN')
            identity_path=run/'query_ids.json'
            ids=json.loads(identity_path.read_text()) if identity_path.exists() else {}
            if previous: require(set(ids)==set(STAGES),'Missing saved checkpoint identities')
            run_ids={}
            def run_query(df,name):
                nonlocal query
                if name in ids: require((run/(name+'_checkpoint')/'metadata').is_file(),'Missing checkpoint metadata: '+name)
                query=(df.writeStream.format('parquet').outputMode('append').option('path',str(run/name))
                       .option('checkpointLocation',str(run/(name+'_checkpoint'))).trigger(availableNow=True).start())
                qid,rid=str(query.id),str(query.runId)
                if name in ids: require(qid==ids[name],'Checkpoint identity changed: '+name)
                if name in run_ids: require(rid!=run_ids[name],'Query run ID did not change')
                ids[name]=qid; run_ids[name]=rid
                require(query.awaitTermination(180),name+' query timeout')
                progress=query.recentProgress
                late=sum(int(op['numRowsDroppedByWatermark']) for p in progress for op in p.get('stateOperators',[]))
                require(late==0,'Late data outside bounded worker policy; stop')
                return dict(query_id=qid,run_id=rid,input_rows=sum(int(p['numInputRows']) for p in progress),late_drops=late)
            def collect(name,df):
                rows=df.limit(MAX_ROWS+1).collect(); require(len(rows)<=MAX_ROWS,name+' exceeds bounded pilot cap'); return [r.asDict() for r in rows]
            for i in range(1,cycles+1):
                start=time.monotonic()
                if demo and i<=3:
                    path=run/f'wave_{i}.json'; ack=native(PUBLISH_MODULE,'--publish',path,'--topic',topic)
                    require(ack['acknowledged']==len(json.loads(path.read_text())),'Unexpected acknowledgements')
                    atomic_json(run/f'ack_{i}.json',ack)
                vp,hp,wp=process_cycle(spark,run,topic,run_query)
                if not identity_path.exists(): atomic_json(identity_path,ids)
                else: require(json.loads(identity_path.read_text())==ids,'Checkpoint IDs changed')
                decision_rows=collect('validated',spark.read.parquet(str(run/'validated')))
                if demo:
                    fixture_records=sum([json.loads((run/f'wave_{j}.json').read_text()) for j in range(1,min(i,3)+1)],[])
                    verify_validation(decision_rows,fixture_records,topic)
                    require(vp['input_rows']==(len(json.loads((run/f'wave_{i}.json').read_text())) if i<=3 else 0),'Unexpected demo Kafka input count')
                records,offsets,expected=decisions(decision_rows,topic)
                require(records,'Seed the topic before the first worker cycle')
                history=spark.read.parquet(str(run/'history')).withColumn('timestamp_check',F.date_format('event_ts',"yyyy-MM-dd'T'HH:mm:ss.SSS'Z'"))
                events=verify_history(collect('history',history),records,topic)
                require(events==expected,'History mismatch')
                windows=collect('finalized',spark.read.parquet(str(run/'finalized')))
                verify_windows(windows,expected_windows(events))
                obj,changed=snapshot_for(topic,revision+1,records,offsets,events,windows,previous)
                if demo:
                    meta=obj['snapshot']['metadata']
                    require(meta['history_count']==[6,10,19,19][i-1] and meta['finalized_events']==[0,0,10,10][i-1] and changed==(i<4),'Demo oracle mismatch before publication')
                if changed:
                    revision+=1; atomic_json(run/f'snapshot_{revision:06d}.json',obj)
                result=publish(run/f'snapshot_{revision:06d}.json',obj)
                require(changed or not result['inserted'],'Existing revision unexpectedly absent')
                previous=obj; meta=obj['snapshot']['metadata']
                if demo:
                    require(meta['history_count']==[6,10,19,19][i-1] and meta['finalized_events']==[0,0,10,10][i-1] and changed==(i<4) and result['inserted']==(i<4),'Demo oracle mismatch')
                phase=dict(cycle=i,metadata=meta,changed=changed,publication=result,validation=vp,history=hp,windows=wp,seconds=time.monotonic()-start)
                atomic_json(run/f'cycle_{time.time_ns()}.json',phase)
                print('PASS:',json.dumps(phase),flush=True)
                if i<cycles: time.sleep(interval)
            if demo:
                for j in range(1,4):
                    path=run/f'snapshot_{j:06d}.json'; obj=json.loads(path.read_text())
                    require(not publish(path,obj)['inserted'],'Earlier revision unexpectedly inserted')
                print('SUCCESS: automated demo, three revisions, no-input repeat, prior snapshots verified.',flush=True)
            else: print('SUCCESS: worker cycles complete.',flush=True)
        finally:
            if query is not None and query.isActive: query.stop()
            if spark is not None: spark.stop()


def initialize(demo):
    suffix=uuid4().hex[:12]; topic='food-scan-live-'+suffix; run=BASE/('i10_6b_worker_'+suffix)
    run.mkdir(parents=True,exist_ok=False)
    print('Worker ID:',suffix,'Topic:',topic,'Directory:',run,flush=True)
    native_call('create',topic)
    atomic_json(run/'manifest.json',dict(topic=topic,version=1))
    if demo:
        _,waves=plan()
        for i,w in enumerate(waves,1): atomic_json(run/f'wave_{i}.json',w)
    return run,topic


def self_test():
    _,waves=plan(); topic='food-scan-live-123456abcdef'; cumulative=[]; previous=None
    for i,w in enumerate(waves+[[]],1):
        cumulative+=w
        rows=[dict(topic=topic,partition=r['partition'],offset=r['offset'],reason=r['reason'],event_json=canonical(r['event']) if r['event'] else None,event_id=r['event']['event_id'] if r['event'] else None,event_time_text=r['event']['event_time'] if r['event'] else None) for r in cumulative]
        records,offsets,events=decisions(rows,topic)
        keys=('window_start_epoch','window_end_epoch','origin','event_type','status','event_count')
        windows=[dict(zip(keys,(*k,v))) for k,v in expected_windows(events).items()]
        obj,changed=snapshot_for(topic,min(i,4),records,offsets,events,windows,previous)
        require(changed==(i<4) and obj['snapshot']['metadata']['history_count']==[6,10,19,19][i-1] and obj['snapshot']['metadata']['finalized_events']==[0,0,10,10][i-1],'Self-test mismatch')
        previous=obj
    for broken in (rows[1:],rows+[rows[0]], [dict(rows[0],topic='wrong')]+rows[1:]):
        try: decisions(broken,topic)
        except RuntimeError: pass
        else: raise RuntimeError('Negative coordinate test failed')
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'test.json'; atomic_json(path,previous)
        require(json.loads(path.read_text())==previous,'Atomic write mismatch')
        try: atomic_json(path,{})
        except RuntimeError: pass
        else: raise RuntimeError('Overwrite guard failed')
    print('PASS: cumulative revisions, no-input repeat, coordinate rejection and immutable local write')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--demo',action='store_true'); g.add_argument('--init',action='store_true'); g.add_argument('--run-id')
    p.add_argument('--cycles',type=int,default=4); p.add_argument('--interval',type=float,default=5); a=p.parse_args()
    require(1<=a.cycles<=100 and 0<=a.interval<=300,'Invalid bounded polling settings')
    if a.self_test: self_test()
    elif a.demo:
        run,topic=initialize(True); worker(run,topic,4,0,True)
    elif a.init: initialize(False)
    else:
        require(re.fullmatch('[0-9a-f]{12}',a.run_id),'Invalid worker ID')
        run=BASE/('i10_6b_worker_'+a.run_id); topic='food-scan-live-'+a.run_id
        require(json.loads((run/'manifest.json').read_text())==dict(topic=topic,version=1),'Worker manifest mismatch')
        worker(run,topic,a.cycles,a.interval)
