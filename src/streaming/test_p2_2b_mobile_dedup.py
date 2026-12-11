"""Bounded fixture-only Spark deduplication across checkpointed drains."""
import argparse, json, subprocess, sys, tempfile, unittest, re
from pathlib import Path
from .mobile_event_schema import make_mobile_event
from .mobile_stream_validation import canonical, validated_frame
from .mobile_stream_dedup import reconcile, deduplicate, ConflictingEvent
from .test_p2_2a_mobile_spark import fixtures, ROOT, PACKAGE, BOOTSTRAP


def row(topic, partition, offset, decision):
    return dict(topic=topic,partition=partition,offset=offset,**dict(zip(('reason','event_json','event_id','event_time_text'),decision)))


def reference_rows():
    return [row('fixture',i%3,i//3,d) for i,(_,_,d) in enumerate(fixtures())]


class Tests(unittest.TestCase):
    def test_baseline(self):
        ids,m = reconcile(reference_rows(),'fixture')
        self.assertEqual(m,dict(received=12,rejected=8,valid=4,unique=3,duplicates=1))
        self.assertEqual(len(ids),3)
    def test_cross_wave_duplicate(self):
        rows=reference_rows(); rows.append(dict(rows[0],offset=4))
        self.assertEqual(reconcile(rows,'fixture')[1]['duplicates'],2)
    def test_conflict(self):
        rows=reference_rows(); e=json.loads(rows[0]['event_json']); e['recorded_nova']=2
        rows.append(dict(rows[0],offset=4,event_json=canonical(e)))
        with self.assertRaises(ConflictingEvent): reconcile(rows,'fixture')
    def test_coordinate_guards(self):
        rows=reference_rows()
        for bad in (rows[1:],rows+[rows[0]], [dict(rows[0],topic='other')]+rows[1:]):
            with self.assertRaises(RuntimeError): reconcile(bad,'fixture')
    def test_rejected_privacy(self):
        rows=reference_rows(); rows[4]['event_json']='fixture-only'
        with self.assertRaises(RuntimeError): reconcile(rows,'fixture')
    def test_empty(self):
        self.assertEqual(reconcile([],'fixture'),({},dict(received=0,rejected=0,valid=0,unique=0,duplicates=0)))


def append_fixture():
    """Read only controlled fixture instructions from stdin; never target actual topic."""
    from confluent_kafka import Producer
    plan=json.load(sys.stdin); topic=plan['topic']; wave=plan['wave']; a=plan['event']
    if not re.fullmatch(r'food-mobile-test-p22a-[0-9a-f]{12}',topic) or wave not in (2,3): raise RuntimeError('Invalid fixture target')
    if a['gtin14']!='00000105000011' or a['status']!='found' or a['recorded_nova']!=1: raise RuntimeError('Unexpected fixture')
    from .mobile_event_schema import validate_mobile_event
    e=validate_mobile_event(a)
    events=[e, make_mobile_event('nova_prediction','predicted',input_source='ocr',predicted_nova=3)] if wave==2 else [e | {'recorded_nova':2}]
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'acks':'all','enable.idempotence':True,'allow.auto.create.topics':False,'message.timeout.ms':5000})
    rows=[]
    for i,event in enumerate(events):
        event=validate_mobile_event(event); payload=canonical(event); result=[]
        def ack(error,msg): result.append(None if error else (msg.partition(),msg.offset()))
        producer.produce(topic,partition=i,key=event['event_id'].encode(),value=payload.encode(),on_delivery=ack)
        expected=(i,4 if wave==2 else 5)
        if producer.flush(7) or result!=[expected]: raise RuntimeError('Fixture delivery or coordinates unconfirmed')
        rows.append(row(topic,*expected,('valid',payload,event['event_id'],event['event_time'])))
    print(json.dumps(rows))


def live():
    import pyspark
    from pyspark.sql import SparkSession
    if pyspark.__version__!='4.1.4': raise RuntimeError('Use existing Spark 4.1.4')
    native=ROOT/'.venv-integration/bin/python'
    def call(module,*args,body=None):
        return json.loads(subprocess.check_output([str(native),'-m',module,*args],cwd=ROOT,text=True,input=json.dumps(body) if body is not None else None,timeout=150))
    plan=call('src.streaming.test_p2_2a_mobile_spark','--seed'); topic=plan['topic']; expected=plan['expected']
    if not re.fullmatch(r'food-mobile-test-p22a-[0-9a-f]{12}',topic) or len(expected)!=12: raise RuntimeError('Unexpected fixture plan')
    a=json.loads(expected[0]['event_json']); print('Fixture topic:',topic,flush=True)
    with tempfile.TemporaryDirectory(prefix='food-p22b-') as tmp:
        run=Path(tmp); spark=(SparkSession.builder.appName('IngrediScope-P2.2b').master('local[2]')
            .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3').config('spark.sql.session.timeZone','UTC')
            .config('spark.sql.adaptive.enabled','false').config('spark.jars.packages',PACKAGE).getOrCreate())
        query=None
        try:
            if spark.version!='4.1.4': raise RuntimeError('Unexpected Spark JVM version')
            spark.sparkContext.setLogLevel('WARN')
            source=(spark.readStream.format('kafka').option('kafka.bootstrap.servers',BOOTSTRAP).option('subscribe',topic)
                    .option('startingOffsets','earliest').option('failOnDataLoss','true').option('maxOffsetsPerTrigger','12').load())
            def drain(count,prior=None):
                nonlocal query
                query=(validated_frame(source).writeStream.format('parquet').outputMode('append').option('path',str(run/'validated'))
                       .option('checkpointLocation',str(run/'checkpoint')).trigger(availableNow=True).start())
                if not query.awaitTermination(180): raise RuntimeError('Spark query timed out')
                identity=(str(query.id),str(query.runId))
                if sum(int(p['numInputRows']) for p in query.recentProgress)!=count or (prior and (identity[0]!=prior[0] or identity[1]==prior[1])):
                    raise RuntimeError('Checkpoint/input mismatch')
                return identity
            def frame():
                df=spark.read.parquet(str(run/'validated'))
                key=lambda r:(r['partition'],r['offset'])
                if sorted([r.asDict() for r in df.limit(len(expected)+1).collect()],key=key)!=sorted(expected,key=key): raise RuntimeError('Validation readback mismatch')
                return df
            q=drain(12); first,m=deduplicate(frame(),topic)
            if m!=dict(received=12,rejected=8,valid=4,unique=3,duplicates=1): raise RuntimeError('Wave 1 mismatch')
            print('PASS: wave 1',json.dumps(m),flush=True)
            expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=2,event=a))
            q=drain(2,q); second,m=deduplicate(frame(),topic)
            if m!=dict(received=14,rejected=8,valid=6,unique=4,duplicates=2) or not first.items()<=second.items(): raise RuntimeError('Wave 2 mismatch')
            print('PASS: wave 2',json.dumps(m),flush=True)
            q=drain(0,q)
            if deduplicate(frame(),topic)!=(second,m): raise RuntimeError('Replay changed logical events')
            print('PASS: same checkpoint; zero new input; unique events unchanged',flush=True)
            expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=3,event=a))
            drain(1,q)
            try: deduplicate(frame(),topic)
            except ConflictingEvent: print('PASS: conflicting UUID rejected; no downstream output',flush=True)
            else: raise RuntimeError('Conflicting UUID accepted')
            print('SUCCESS: isolated V2 bounded deduplication passed',flush=True)
        finally:
            if query is not None and query.isActive: query.stop()
            spark.stop()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group();g.add_argument('--live',action='store_true');g.add_argument('--append-fixture',action='store_true');a=p.parse_args()
    if a.live: live()
    elif a.append_fixture: append_fixture()
    else: unittest.main(argv=[sys.argv[0]],verbosity=2)
