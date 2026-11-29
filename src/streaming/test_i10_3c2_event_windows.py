"""Isolated event-time aggregation pilot over prevalidated synthetic file-stream waves."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import time
from uuid import UUID, uuid4
from .scan_event_schema import fixtures, validate_event
from .test_i10_3b_live_stream import ROOT, BASE, require, write_json

REPORT = BASE / 'i10_3c2_event_windows_report.json'


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def epoch(text):
    return int(datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp())


def plan():
    anchor = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=10)
    samples = fixtures()
    # Wave 2: +40 is out of order (prior max +70), still eligible.
    # Wave 3: +30 is beyond the already advanced watermark; +190 is eligible.
    specs = [[(0,10),(1,20),(8,70)], [(6,40),(3,245)], [(2,30),(9,190)], [(10,425)]]
    waves = []
    for group in specs:
        wave=[]
        for index, seconds in group:
            event = dict(samples[index], event_time=iso(anchor+timedelta(seconds=seconds)))
            validate_event(event)
            wave.append(event)
        waves.append(wave)
    return anchor, waves


def expected(anchor, phase):
    base = int(anchor.timestamp())
    def key(minute, kind, status):
        return (base+60*minute, base+60*(minute+1), 'synthetic', kind, status)
    result = {}
    if phase >= 2:
        result.update({key(0,'barcode_scan','found'):3, key(1,'nova_prediction','predicted'):1})
    if phase >= 4:
        result.update({key(3,'nova_prediction','predicted'):1, key(4,'barcode_scan','not_found'):1})
    return result


def verify_rows(rows, want):
    actual={}
    for row in rows:
        key=tuple(row[k] for k in ('window_start_epoch','window_end_epoch','origin','event_type','status'))
        require(key not in actual and type(row['event_count']) is int and row['event_count']>0, 'Duplicate or invalid aggregate row')
        actual[key]=row['event_count']
    require(actual==want, f'Aggregate mismatch: actual={actual!r}, expected={want!r}')
    return actual


def self_test():
    anchor,waves=plan(); base=int(anchor.timestamp()); events=sum(waves,[])
    require([len(w) for w in waves]==[3,2,2,1] and len({e['event_id'] for e in events})==8,'Unexpected wave plan')
    require([[epoch(e['event_time'])-base for e in w] for w in waves]==[[10,20,70],[40,245],[30,190],[425]],'Timestamp plan mismatch')
    # Independent simple reference: discard closed windows based on prior maximum, finalize at new watermark.
    maximum=None; state=Counter(); final={}; dropped=0
    for i,wave in enumerate(waves,1):
        watermark=None if maximum is None else maximum-120
        for e in wave:
            t=epoch(e['event_time']); start=t//60*60; end=start+60
            if watermark is not None and end<=watermark: dropped+=1; continue
            state[(start,end,e['origin'],e['event_type'],e['status'])]+=1
        maximum=max([epoch(e['event_time']) for e in wave]+([] if maximum is None else [maximum]))
        for key in list(state):
            if key[1]<=maximum-120: final[key]=state.pop(key)
        require(final==expected(anchor,i),'Reference window mismatch')
    require(dropped==1 and sum(final.values())==6 and sum(state.values())==1,'Reconciliation failed')
    names=('window_start_epoch','window_end_epoch','origin','event_type','status')
    rows=[dict(zip(names,k),event_count=v) for k,v in final.items()]
    verify_rows(rows,final)
    for bad in (rows[:-1], rows+[rows[0]], [dict(rows[0],event_count=99)]+rows[1:]):
        try: verify_rows(bad,final)
        except RuntimeError: pass
        else: raise RuntimeError('Negative verification failed')
    print('PASS: eight-event plan, reference windows, late-event and negative verification checks')


def json_default(value):
    """Preserve UUIDs as strings; refuse unexpected non-JSON values."""
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f'Object of type {type(value).__name__} is not JSON serializable')


def snapshot_progress(updates):
    # Spark progress dict subclasses can contain UUIDs even when indexed IDs
    # appear as strings. Normalize at the report boundary, not in the query.
    return json.loads(json.dumps(list(updates), default=json_default))


def serialization_self_test():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    query_id, run_id = uuid4(), uuid4()
    class MockProgress(dict):
        def __getitem__(self, key):
            value = super().__getitem__(key)
            return str(value) if key in ('id', 'runId') else value
    raw = MockProgress(id=query_id, runId=run_id, numInputRows=3,
                       eventTime={'watermark':'1970-01-01T00:00:00.000Z'},
                       stateOperators=[{'numRowsTotal':2,'numRowsRemoved':0,
                                        'numRowsDroppedByWatermark':0}],
                       durationMs={'triggerExecution':123})
    require(raw['id']==str(query_id),'Mock does not reproduce Spark indexed access')
    try: json.dumps([raw])
    except TypeError: pass
    else: raise RuntimeError('Mock did not reproduce UUID serialization failure')
    progress = snapshot_progress([raw])
    expected = dict(raw, id=str(query_id), runId=str(run_id))
    require(progress==[expected],'Progress normalization changed metrics')
    phase={'progress':progress,'finalized_groups':[]}
    with TemporaryDirectory() as temp:
        for name,obj in [('phase.json',phase),('failure.json',{'error':'test','phases':[phase]}),
                         ('report.json',{'passed':True,'phases':[phase]})]:
            path=Path(temp)/name
            write_json(path,obj)
            require(json.loads(path.read_text())==obj,'Report round trip failed')
    try: snapshot_progress([{'unexpected':object()}])
    except TypeError: pass
    else: raise RuntimeError('Unexpected object silently serialized')
    print('PASS: Spark-style UUID progress, phase/failure/final report JSON round trips')


def main():
    import pyspark
    from pyspark.sql import SparkSession, functions as F, types as T
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4')
    require(not REPORT.exists(), f'Preserve existing success report: {REPORT}')
    run=BASE/('i10_3c2_event_windows_'+uuid4().hex[:12]); run.mkdir(parents=True,exist_ok=False)
    incoming=run/'input'; incoming.mkdir(); output=run/'finalized'; checkpoint=run/'checkpoint'
    anchor,waves=plan(); base=int(anchor.timestamp()); write_json(run/'fixture_plan.json', {'anchor':iso(anchor),'waves':waves})
    spark=query=None; phases=[]; query_id=None; run_ids=set()
    print('Pilot directory:',run.relative_to(ROOT),'Anchor UTC:',iso(anchor),flush=True)
    try:
        spark=(SparkSession.builder.appName('FoodFacts-I10.3c2').master('local[2]')
               .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
               .config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false')
               .config('spark.sql.streaming.noDataMicroBatches.enabled','true')
               .config('spark.sql.streaming.numRecentProgressUpdates','1000').getOrCreate())
        require(spark.version=='4.1.4','Unexpected JVM Spark version'); spark.sparkContext.setLogLevel('WARN')
        schema=T.StructType([T.StructField(n,T.IntegerType() if n in ('schema_version','recorded_nova','predicted_nova') else T.StringType(),True) for n in sorted(waves[0][0])])
        out_schema='window_start_epoch long, window_end_epoch long, origin string, event_type string, status string, event_count long'
        total_dropped=0; total_removed=0
        for phase,wave in enumerate(waves,1):
            # Write outside source dir, then atomic move; one input file per wave.
            pending=run/f'wave_{phase}.pending'
            with pending.open('x') as f:
                for e in wave: f.write(json.dumps(validate_event(e),separators=(',',':'))+'\n')
            pending.rename(incoming/f'wave_{phase}.json')
            stream=spark.readStream.schema(schema).option('mode','FAILFAST').json(str(incoming))
            typed=stream.withColumn('event_ts',F.to_timestamp('event_time',"yyyy-MM-dd'T'HH:mm:ss.SSSX"))
            aggregated=(typed.withWatermark('event_ts','2 minutes')
                        .groupBy(F.window('event_ts','1 minute'),'origin','event_type','status').count()
                        .select(F.col('window.start').cast('long').alias('window_start_epoch'),
                                F.col('window.end').cast('long').alias('window_end_epoch'),
                                'origin','event_type','status',F.col('count').alias('event_count')))
            start=time.monotonic()
            query=(aggregated.writeStream.format('parquet').outputMode('append')
                   .option('path',str(output)).option('checkpointLocation',str(checkpoint))
                   .trigger(availableNow=True).start())
            qid,rid=str(query.id),str(query.runId)
            require(query_id is None or query_id==qid,'Checkpoint query ID changed')
            require(rid not in run_ids,'Run ID unexpectedly repeated'); query_id=qid; run_ids.add(rid)
            require(query.awaitTermination(180),'Query exceeded wait budget')
            progress=snapshot_progress(query.recentProgress); elapsed=time.monotonic()-start
            total=sum(int(p['numInputRows']) for p in progress)
            require(total==len(wave),f'Wave {phase} input count {total}, expected {len(wave)}')
            ops=[o for p in progress for o in p.get('stateOperators',[])]
            require(ops,'Missing state-store metrics')
            dropped=sum(int(o['numRowsDroppedByWatermark']) for o in ops)
            removed=sum(int(o['numRowsRemoved']) for o in ops)
            total_dropped+=dropped; total_removed+=removed
            watermarks=[p.get('eventTime',{}).get('watermark') for p in progress]
            watermarks=[w for w in watermarks if w]
            require(watermarks,'No observed watermark')
            expected_wm=base+[-50,125,125,305][phase-1]
            require(epoch(watermarks[-1])==expected_wm,f'Wave {phase} watermark {watermarks[-1]} != {iso(datetime.fromtimestamp(expected_wm,timezone.utc))}')
            rows=(spark.read.schema(out_schema).parquet(str(output)).limit(20).collect() if any(output.glob('*.parquet')) else [])
            actual=verify_rows(rows,expected(anchor,phase)); finalized=sum(actual.values())
            entry={'wave':phase,'input_rows':total,'query_id':qid,'run_id':rid,'watermark':watermarks[-1],
                   'dropped_by_watermark':dropped,'state_rows_removed':removed,'state_rows_remaining':ops[-1]['numRowsTotal'],
                   'finalized_count':finalized,'finalized_groups':[r.asDict() for r in rows], 'elapsed_seconds':elapsed,'progress':progress}
            phases.append(entry); write_json(run/f'phase_{phase}.json',entry)
            require(dropped==(1 if phase==3 else 0),f'Wave {phase} unexpected late drops: {dropped}')
            require(ops[-1]['numRowsTotal']==[2,1,2,1][phase-1],f'Wave {phase} unexpected remaining group state')
            print(f'PASS: wave {phase}: inputs={total}, finalized={finalized}, late_drops={dropped}, watermark={watermarks[-1]}',flush=True)
        require(total_dropped==1 and total_removed==4 and finalized==6,'Final state reconciliation failed')
        report={'experiment':'I10.3c2','spark_version':spark.version,'anchor_utc':iso(anchor),'source':'prevalidated synthetic JSON file stream',
                'window':'1 minute','watermark_delay':'2 minutes','input_events':8,'finalized_events':6,'late_events_dropped':1,
                'pending_events':1,'finalized_groups':4,'state_rows_removed':total_removed,'phases':phases,
                'pilot_output':str(run.relative_to(ROOT)),'passed':True,
                'limitations':['Isolated prevalidated file-stream input, not live Kafka or API traffic.','AvailableNow per wave in one Spark session; no JVM crash test.',
                               'Synthetic timestamps and chosen delay; no measurement of real mobile lateness.','Append mode emits finalized windows only; one final event intentionally remains pending.','No permanent event-ID deduplication or production guarantee in this window-only test.']}
        write_json(REPORT,report); print(json.dumps(report,indent=2)); print('SUCCESS: eight input events, six finalized, one too late, one pending; four exact window groups verified.')
    except BaseException as exc:
        try:
            write_json(run/'failure.json',{'error':str(exc),'phases':phases})
        except Exception as report_exc:
            # Do not hide the original exception if failure-report writing fails.
            print(f'WARNING: failure report could not be saved: {report_exc}',flush=True)
        raise
    finally:
        if query is not None and query.isActive: query.stop()
        if spark is not None: spark.stop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--self-test',action='store_true'); args=parser.parse_args()
    self_test()
    serialization_self_test()
    if not args.self_test: main()
