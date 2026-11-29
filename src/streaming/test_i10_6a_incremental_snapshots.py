"""I10.6a: checkpointed incremental Kafka -> Parquet -> PostgreSQL snapshots.
Controlled local synthetic experiment; no overwrite of earlier snapshots.
Run with Spark .venv; publisher subprocess uses .venv-integration.
"""
import argparse
from collections import Counter
import json
import subprocess
import time
from uuid import uuid4
from pathlib import Path

from .test_i10_3b_live_stream import ROOT, BASE, PACKAGE, require, native_call, write_json
from .test_i10_4a_historical_pipeline import plan, process_cycle, verify_history, expected_windows, verify_windows, expected_history, PUBLISH_MODULE
from .test_i10_3c1_validate_dedup import verify_validation
from .test_i10_4b_analytics_storage import build_snapshot, validate_snapshot, digest, publish_once, readback, valid_snapshot_identity

REPORT=BASE/'i10_6a_incremental_snapshots_report.json'
MODULE='src.streaming.test_i10_6a_incremental_snapshots'


def make_snapshot(topic, revision, records, events, windows, counts):
    """Same cumulative evidence produces the same immutable snapshot for a revision."""
    rejected=sum(n for k,n in counts.items() if k!='valid')
    finalized=sum(r['event_count'] for r in windows)
    require(sum(counts.values())==len(records),'Validation total mismatch')
    meta=dict(run_id='i10_6_stream_'+topic.rsplit('-',1)[1]+f'_r{revision:06d}',topic=topic,
              source_sha256=digest(records),received=len(records),rejected=rejected,
              duplicates=counts.get('valid',0)-len(events),history_count=len(events),
              finalized_events=finalized,pending_events=len(events)-finalized)
    return build_snapshot(list(events.values()),windows,meta)


def self_test():
    anchor,waves=plan(); topic='food-scan-live-123456abcdef'; records=[]; snapshots=[]
    for i,w in enumerate(waves,1):
        records+=w; events=expected_history(records); counts=Counter(r['reason'] for r in records)
        windows=[dict(zip(('window_start_epoch','window_end_epoch','origin','event_type','status','event_count'),(*key,n))) for key,n in expected_windows(events,anchor,i>=3).items()]
        s=make_snapshot(topic,i,records,events,windows,counts); snapshots.append(s)
        require(s['metadata']['history_count']==[6,10,19][i-1],'Wrong history count')
        require(s['metadata']['finalized_events']==[0,0,10][i-1],'Wrong finalized count')
    require(make_snapshot(topic,3,records,events,windows,counts)==snapshots[-1],'No-input revision changed')
    require(len({s['metadata']['run_id'] for s in snapshots})==3,'Repeated run ID')
    require(valid_snapshot_identity('i10_4a_history_123456abcdef',topic),'Old identity broken')
    for bad in ('i10_6_stream_123456abcdef_r000000','i10_6_stream_123456abcdef_r1','i10_6_stream_abcdef123456_r000001'):
        require(not valid_snapshot_identity(bad,topic),'Invalid identity accepted')
    print('PASS: three cumulative snapshot revisions, unchanged no-input revision, original identity and three invalid identities',flush=True)


def publish_file(path):
    """Publish only a local generated pilot file, then verify through restricted reader."""
    import psycopg
    from src.integration.api_db_access import read_password
    from .analytics_db_access import reader_connection, load_snapshot
    path=Path(path).resolve()
    require(path.parent.parent==BASE.resolve() and path.parent.name.startswith('i10_6a_incremental_') and path.name.startswith('snapshot_'),'Unexpected snapshot path')
    obj=json.loads(path.read_text()); s=obj['snapshot']; sha=obj['sha256']; validate_snapshot(s)
    require(digest(s)==sha,'Snapshot fingerprint mismatch')
    rid=s['metadata']['run_id']; require(rid.startswith('i10_6_stream_') and rid.split('_')[3]==path.parent.name.rsplit('_',1)[1],'Snapshot directory mismatch')
    kw=dict(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',password=read_password(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,options='-c statement_timeout=10000 -c lock_timeout=5000')
    start=time.monotonic()
    with psycopg.connect(**kw) as conn: inserted=publish_once(conn,s,sha)
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        require(load_snapshot(conn,rid)==s,'Reader snapshot differs')
    print(json.dumps(dict(run_id=rid,sha256=sha,inserted=inserted,reader_exact_match=True,seconds=time.monotonic()-start)))


def main():
    import pyspark
    from pyspark.sql import SparkSession, functions as F
    require(pyspark.__version__=='4.1.4','Use Spark 4.1.4')
    require(not REPORT.exists(),'Preserve completed report; inspect before new experiment')
    suffix=uuid4().hex[:12]; topic='food-scan-live-'+suffix
    run=BASE/('i10_6a_incremental_'+suffix); run.mkdir(parents=True,exist_ok=False)
    anchor,waves=plan(); records=[]; phases=[]; spark=query=None; ids={}; run_ids={}; snapshots=[]
    print('Pilot directory:',run.relative_to(ROOT),'Topic:',topic,flush=True)
    try:
        native_call('create',topic)
        spark=(SparkSession.builder.appName('FoodFacts-I10.6a').master('local[2]')
               .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
               .config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false')
               .config('spark.sql.streaming.noDataMicroBatches.enabled','true')
               .config('spark.sql.streaming.numRecentProgressUpdates','1000')
               .config('spark.jars.packages',PACKAGE).getOrCreate())
        require(spark.version=='4.1.4','Unexpected JVM Spark version'); spark.sparkContext.setLogLevel('WARN')
        def run_query(df,name):
            nonlocal query
            query=(df.writeStream.format('parquet').outputMode('append').option('path',str(run/name))
                   .option('checkpointLocation',str(run/(name+'_checkpoint'))).trigger(availableNow=True).start())
            qid,rid=str(query.id),str(query.runId)
            if name in ids: require(qid==ids[name] and rid!=run_ids[name],name+' checkpoint identity mismatch')
            ids[name]=qid; run_ids[name]=rid
            require(query.awaitTermination(180),name+' query timeout')
            p=query.recentProgress
            return dict(query_id=qid,run_id=rid,input_rows=sum(int(x['numInputRows']) for x in p),
                        late_drops=sum(int(op['numRowsDroppedByWatermark']) for x in p for op in x.get('stateOperators',[])),
                        duplicates=sum(int(op.get('customMetrics',{}).get('numDroppedDuplicateRows',0)) for x in p for op in x.get('stateOperators',[])))
        def publish_path(path):
            p=subprocess.run([str(ROOT/'.venv-integration/bin/python'),'-m',MODULE,'--publish-snapshot',str(path)],cwd=ROOT,capture_output=True,text=True,timeout=90)
            require(p.returncode==0,'Publication failed; preserve snapshot and inspect error:\n'+p.stderr)
            return json.loads(p.stdout)
        for i,wave in enumerate(waves+[[]],1):
            start=time.monotonic()
            if wave:
                path=run/f'wave_{i}.json'; write_json(path,wave)
                p=subprocess.run([str(ROOT/'.venv-integration/bin/python'),'-m',PUBLISH_MODULE,'--publish',str(path),'--topic',topic],cwd=ROOT,capture_output=True,text=True,timeout=100)
                require(p.returncode==0,'Kafka publish failed; do not retry blindly:\n'+p.stderr)
                ack=json.loads(p.stdout); require(ack['acknowledged']==len(wave),'Wrong ack count'); write_json(run/f'ack_{i}.json',ack); records+=wave
            vp,hp,wp=process_cycle(spark,run,topic,run_query)
            require(vp['input_rows']==len(wave),'Unexpected Kafka input count')
            counts=verify_validation(spark.read.parquet(str(run/'validated')).limit(len(records)+1).collect(),records,topic)
            rows=(spark.read.parquet(str(run/'history')).withColumn('timestamp_check',F.date_format('event_ts',"yyyy-MM-dd'T'HH:mm:ss.SSS'Z'")).limit(len(records)+1).collect())
            events=verify_history(rows,records,topic); expected=expected_windows(events,anchor,i>=3)
            windows=[r.asDict() for r in spark.read.parquet(str(run/'finalized')).limit(len(expected)+1).collect()]
            finalized=verify_windows(windows,expected)
            require(hp['duplicates']==(3 if i==2 else 0) and hp['late_drops']+wp['late_drops']==0,'Unexpected state metrics')
            require(len(events)==[6,10,19,19][i-1] and finalized==[0,0,10,10][i-1],'Cumulative totals mismatch')
            s=make_snapshot(topic,min(i,3),records,events,windows,counts); sha=digest(s)
            path=run/f'snapshot_{min(i,3):06d}.json'
            if i==4: require(s==snapshots[-1] and json.loads(path.read_text())=={'snapshot':s,'sha256':sha},'No-input snapshot changed')
            else: write_json(path,{'snapshot':s,'sha256':sha}); snapshots.append(s)
            result=publish_path(path)
            require(result['inserted']==(i<4) and result['reader_exact_match'] and result['sha256']==sha,'Publication result mismatch')
            phase=dict(cycle=i,new_inputs=len(wave),metadata=s['metadata'],sha256=sha,publication=result,validation=vp,history=hp,windows=wp,elapsed_seconds=time.monotonic()-start)
            phases.append(phase); write_json(run/f'phase_{i}.json',phase)
            print(f'PASS: cycle {i}: historical={len(events)}, finalized={finalized}, inserted={result["inserted"]}; reader exact match',flush=True)
        # Re-read all earlier immutable revisions without making any additional changes.
        for i,s in enumerate(snapshots,1):
            result=publish_path(run/f'snapshot_{i:06d}.json')
            require(not result['inserted'] and result['reader_exact_match'] and result['sha256']==digest(s),'Earlier revision changed')
        report=dict(experiment='I10.6a',topic=topic,pilot_output=str(run.relative_to(ROOT)),snapshot_count=3,
                    no_input_revision_unchanged=True,prior_revisions_unchanged=True,phases=phases,passed=True,
                    limitations=['Controlled synthetic pilot; sequential AvailableNow cycles, not an unattended service.', 'Immutable cumulative snapshots must not be summed across revisions.', 'Existing local administrator publishes; reader only reads.', 'No late drops intended; bounded watermark deduplication, not permanent uniqueness.', 'Full bounded history readback; not yet a scalable incremental aggregate sink.'])
        write_json(REPORT,report); print(json.dumps(report,indent=2)); print('SUCCESS: three cumulative snapshots published; no-input cycle unchanged; prior revisions preserved.')
    except BaseException as exc:
        try: write_json(run/'failure.json',{'error':str(exc),'phases':phases,'topic':topic})
        except Exception as e: print('WARNING: failed to save failure report:',e)
        raise
    finally:
        if query is not None and query.isActive: query.stop()
        if spark is not None: spark.stop()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(); g.add_argument('--self-test',action='store_true'); g.add_argument('--publish-snapshot'); a=p.parse_args()
    if a.publish_snapshot: publish_file(a.publish_snapshot)
    else:
        self_test()
        if not a.self_test: main()
