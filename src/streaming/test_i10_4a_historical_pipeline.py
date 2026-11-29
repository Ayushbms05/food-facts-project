"""I10.4a: integrate Kafka -> validation -> typed history -> finalized windows.
Bounded synthetic pilot with reusable stage functions, no production service changes.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import subprocess
import time
from uuid import uuid4

from .scan_event_schema import fixtures, validate_event, FIELDS
from .test_i10_3b_live_stream import ROOT, BASE, PACKAGE, BOOTSTRAP, require, native_call, write_json
from .test_i10_3c1_validate_dedup import plan as dedup_plan, classify, canonical, verify_validation

REPORT = BASE / 'i10_4a_historical_pipeline_report.json'
PUBLISH_MODULE = 'src.streaming.test_i10_3c1_validate_dedup'


def iso(t):
    return t.isoformat(timespec='milliseconds').replace('+00:00','Z')


def plan():
    anchor = datetime.now(timezone.utc).replace(second=0,microsecond=0)-timedelta(minutes=10)
    waves = dedup_plan()
    # Retain the verified malformed fixtures; shift valid payloads, including repeats.
    for r in sum(waves, []):
        if r['event'] is not None:
            r['event']['event_time'] = iso(anchor+timedelta(seconds=10))
            validate_event(r['event'])
            r['value_hex'] = canonical(r['event']).encode().hex()
    offsets = [sum(r['partition']==p for r in sum(waves, [])) for p in range(3)]
    third = []
    for i,e in enumerate(fixtures()[:9]):
        e['event_time'] = iso(anchor+timedelta(minutes=5,seconds=5))
        validate_event(e)
        p = i%3
        third.append(dict(partition=p,offset=offsets[p],key_hex=e['event_id'].encode().hex(),
                          value_hex=canonical(e).encode().hex(),reason='valid',event=e))
        offsets[p]+=1
    return anchor, waves+[third]


def expected_history(records):
    result={}
    for r in records:
        e=r['event']
        if e is None: continue
        if e['event_id'] in result:
            require(result[e['event_id']]==e,'Conflicting fixture ID')
        result[e['event_id']]=e
    return result


def verify_history(rows, records, topic):
    expected=expected_history(records)
    coords={(r['partition'],r['offset']):r['event'] for r in records if r['event'] is not None}
    seen={}
    for row in rows:
        r=dict(row) if isinstance(row,dict) else row.asDict()
        e={k:r[k] for k in FIELDS}; validate_event(e)
        require(r['topic']==topic and coords.get((r['partition'],r['offset']))==e,'History provenance mismatch')
        require(r['timestamp_check']==e['event_time'],'History timestamp mismatch')
        require(e['event_id'] not in seen,'Duplicate historical ID')
        seen[e['event_id']]=e
    require(seen==expected,'Missing or unexpected historical event')
    return seen


def expected_windows(events, anchor, finalized):
    if not finalized: return Counter()
    start=int(anchor.timestamp())
    return Counter((start,start+60,e['origin'],e['event_type'],e['status'])
                   for e in events.values() if e['event_time']==iso(anchor+timedelta(seconds=10)))


def verify_windows(rows, expected):
    actual={}
    for r in rows:
        k=tuple(r[x] for x in ('window_start_epoch','window_end_epoch','origin','event_type','status'))
        require(k not in actual,'Repeated finalized group')
        actual[k]=r['event_count']
    require(actual==dict(expected),'Finalized window mismatch')
    return sum(actual.values())


def self_test():
    anchor,waves=plan(); records=sum(waves,[])
    require([len(w) for w in waves]==[9,10,9],'Unexpected wave sizes')
    require(len({(r['partition'],r['offset']) for r in records})==28,'Duplicate fixture coordinates')
    for r in records:
        require(classify(bytes.fromhex(r['key_hex']),bytes.fromhex(r['value_hex']))[0]==r['reason'],'Invalid fixture expectation')
    require(Counter(r['reason'] for r in records)=={'valid':22,'invalid_json':2,'invalid_schema':3,'key_mismatch':1},'Invalid plan totals')
    events=expected_history(records); require(len(events)==19,'Wrong unique count')
    rows=[]; seen=set()
    for r in records:
        e=r['event']
        if e and e['event_id'] not in seen:
            seen.add(e['event_id']); rows.append(dict(e,topic='test',partition=r['partition'],offset=r['offset'],timestamp_check=e['event_time']))
    require(verify_history(rows,records,'test')==events,'History verification failed')
    windows=expected_windows(events,anchor,True)
    require(sum(windows.values())==10 and len(windows)==6,'Window plan mismatch')
    wrows=[dict(zip(('window_start_epoch','window_end_epoch','origin','event_type','status','event_count'),(*k,n))) for k,n in windows.items()]
    require(verify_windows(wrows,windows)==10,'Window verification failed')
    for fn in (lambda: verify_history(rows[:-1],records,'test'),lambda:verify_history(rows+[rows[0]],records,'test'),
               lambda:verify_history([dict(rows[0],timestamp_check='wrong')]+rows[1:],records,'test'),
               lambda:verify_windows(wrows[:-1],windows),lambda:verify_windows(wrows+[wrows[0]],windows)):
        try: fn()
        except RuntimeError: pass
        else: raise RuntimeError('Negative verification failed')
    print('PASS: 28-record plan, 19 unique events, six finalized groups and negative checks',flush=True)


def process_cycle(spark, run, topic, run_query):
    """Three independent checkpointed stages, sequential AvailableNow draining."""
    from pyspark.sql import functions as F, types as T
    decision_type=T.StructType([T.StructField(n,T.StringType(),True) for n in ('reason','event_json','event_id','event_time_text')])
    validator=F.udf(classify,decision_type)
    stream=(spark.readStream.format('kafka').option('kafka.bootstrap.servers',BOOTSTRAP)
            .option('subscribe',topic).option('startingOffsets',json.dumps({topic:{str(p):0 for p in range(3)}}))
            .option('failOnDataLoss','true').load())
    decisions=stream.select('topic','partition','offset',validator('key','value').alias('d')).select('topic','partition','offset','d.*')
    vp=run_query(decisions,'validated')
    saved=spark.read.parquet(str(run/'validated'))
    typed_schema=T.StructType([T.StructField(n,T.IntegerType() if n in ('schema_version','recorded_nova','predicted_nova') else T.StringType(),True) for n in sorted(FIELDS)])
    incoming=spark.readStream.schema(saved.schema).parquet(str(run/'validated'))
    typed=(incoming.filter(F.col('reason')=='valid')
           .select('topic','partition','offset',F.from_json('event_json',typed_schema).alias('e'))
           .select('topic','partition','offset','e.*')
           .withColumn('event_ts',F.to_timestamp('event_time',"yyyy-MM-dd'T'HH:mm:ss.SSSX")))
    clean=typed.withWatermark('event_ts','2 minutes').dropDuplicatesWithinWatermark(['event_id'])
    hp=run_query(clean,'history')
    history=spark.read.parquet(str(run/'history'))
    hist_stream=spark.readStream.schema(history.schema).parquet(str(run/'history'))
    windows=(hist_stream.withWatermark('event_ts','2 minutes')
             .groupBy(F.window('event_ts','1 minute'),'origin','event_type','status').count()
             .select(F.col('window.start').cast('long').alias('window_start_epoch'),
                     F.col('window.end').cast('long').alias('window_end_epoch'),
                     'origin','event_type','status',F.col('count').alias('event_count')))
    wp=run_query(windows,'finalized')
    return vp,hp,wp


def main():
    import pyspark
    from pyspark.sql import SparkSession, functions as F
    require(pyspark.__version__=='4.1.4','Use Spark 4.1.4')
    require(not REPORT.exists(),f'Preserve existing report: {REPORT}')
    suffix=uuid4().hex[:12]; topic='food-scan-live-'+suffix
    run=BASE/('i10_4a_history_'+suffix); run.mkdir(parents=True,exist_ok=False)
    anchor,waves=plan(); records=[]; phases=[]; spark=query=None; ids={}; run_ids={}
    print('Pilot directory:',run.relative_to(ROOT),'Topic:',topic,flush=True)
    try:
        native_call('create',topic)
        spark=(SparkSession.builder.appName('FoodFacts-I10.4a').master('local[2]')
               .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
               .config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false')
               .config('spark.sql.streaming.noDataMicroBatches.enabled','true')
               .config('spark.sql.streaming.numRecentProgressUpdates','1000')
               .config('spark.jars.packages',PACKAGE).getOrCreate())
        require(spark.version=='4.1.4','Unexpected JVM Spark version')
        spark.sparkContext.setLogLevel('WARN')
        def run_query(df,name):
            nonlocal query
            start=time.monotonic()
            query=(df.writeStream.format('parquet').outputMode('append')
                   .option('path',str(run/name)).option('checkpointLocation',str(run/(name+'_checkpoint')))
                   .trigger(availableNow=True).start())
            qid,rid=str(query.id),str(query.runId)
            if name in ids: require(qid==ids[name] and rid!=run_ids[name],f'{name} checkpoint identity mismatch')
            ids[name]=qid; run_ids[name]=rid
            require(query.awaitTermination(180),f'{name} query did not terminate')
            batches=[]
            for p in query.recentProgress:
                operators=[]
                for op in p.get('stateOperators',[]):
                    operators.append({'name':str(op['operatorName']),'rows_total':int(op['numRowsTotal']),
                        'late_drops':int(op['numRowsDroppedByWatermark']),
                        'duplicates':int(op.get('customMetrics',{}).get('numDroppedDuplicateRows',0))})
                batches.append({'batch_id':int(p['batchId']),'input_rows':int(p['numInputRows']),
                    'event_time':dict(p.get('eventTime',{})),'state_operators':operators,
                    'duration_ms':dict(p.get('durationMs',{}))})
            return dict(query_id=qid,run_id=rid,input_rows=sum(b['input_rows'] for b in batches),
                        batches=batches,elapsed_seconds=time.monotonic()-start)
        for i,wave in enumerate(waves+[[]],1):
            ack=None
            if wave:
                path=run/f'wave_{i}.json'; write_json(path,wave)
                p=subprocess.run([str(ROOT/'.venv-integration/bin/python'),'-m',PUBLISH_MODULE,'--publish',str(path),'--topic',topic],
                                 cwd=ROOT,capture_output=True,text=True,timeout=100)
                require(p.returncode==0,'Publication failed; do not automatically retry:\n'+p.stdout+'\n'+p.stderr)
                ack=json.loads(p.stdout); require(ack['acknowledged']==len(wave),'Incorrect ack count'); write_json(run/f'ack_{i}.json',ack)
                records+=wave
            vp,hp,wp=process_cycle(spark,run,topic,run_query)
            require(vp['input_rows']==len(wave),'Unexpected Kafka input count')
            counts=verify_validation(spark.read.parquet(str(run/'validated')).limit(len(records)+1).collect(),records,topic)
            hrows=(spark.read.parquet(str(run/'history')).withColumn('timestamp_check',F.date_format('event_ts',"yyyy-MM-dd'T'HH:mm:ss.SSS'Z'"))
                   .limit(len(records)+1).collect())
            events=verify_history(hrows,records,topic)
            expected=expected_windows(events,anchor,i>=3)
            wrows=[r.asDict() for r in spark.read.parquet(str(run/'finalized')).limit(len(expected)+1).collect()]
            finalized=verify_windows(wrows,expected)
            ops=[op for b in hp['batches'] for op in b['state_operators']]
            wops=[op for b in wp['batches'] for op in b['state_operators']]
            require(sum(op['duplicates'] for op in ops)==(3 if i==2 else 0),'Unexpected duplicate metric')
            require(sum(op['late_drops'] for op in ops+wops)==0,'Unexpected late drop in ordered pilot')
            require(len(events)==[6,10,19,19][i-1] and finalized==[0,0,10,10][i-1],'Unexpected cumulative totals')
            phase=dict(cycle=i,ack=ack,received=len(records),validation_counts=counts,history_count=len(events),
                       finalized_count=finalized,pending_count=len(events)-finalized,finalized_groups=wrows,
                       validation_progress=vp,history_progress=hp,window_progress=wp)
            phases.append(phase); write_json(run/f'phase_{i}.json',phase)
            print(f'PASS: cycle {i}: received={len(records)}, history={len(events)}, finalized={finalized}, pending={len(events)-finalized}',flush=True)
        report=dict(experiment='I10.4a',topic=topic,anchor_utc=iso(anchor),spark_version=spark.version,connector=PACKAGE,
                    records_received=28,validation_counts=counts,duplicate_deliveries_removed=3,history_count=19,
                    finalized_events=10,pending_events=9,finalized_groups=6,no_input_rerun_unchanged=True,
                    counts_by_type=dict(Counter(e['event_type'] for e in events.values())),
                    counts_by_status=dict(Counter(e['status'] for e in events.values())),phases=phases,
                    pilot_output=str(run.relative_to(ROOT)),passed=True,
                    limitations=['Synthetic fixtures, not real API/mobile traffic. Fresh isolated topic.',
                                 'Sequential AvailableNow cycles, not an unattended continuously running service.',
                                 'Bounded watermark deduplication, no global permanent ID uniqueness guarantee.',
                                 'Nine events remain in open windows; no late drops intended in this integrated pilot.',
                                 'Local Parquet with no compaction/retention or PostgreSQL sink yet.'])
        write_json(REPORT,report); print(json.dumps({k:v for k,v in report.items() if k!='phases'},indent=2))
        print('SUCCESS: 28 deliveries, six rejected, three duplicates removed, 19 typed historical events; ten finalized, nine pending; no-input rerun unchanged.')
    except BaseException as exc:
        try: write_json(run/'failure.json',{'error':str(exc),'phases':phases,'topic':topic})
        except Exception as report_exc: print('WARNING: failure report could not be written:',report_exc)
        raise
    finally:
        if query is not None and query.isActive: query.stop()
        if spark is not None: spark.stop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--self-test',action='store_true'); args=parser.parse_args()
    self_test()
    if not args.self_test: main()
