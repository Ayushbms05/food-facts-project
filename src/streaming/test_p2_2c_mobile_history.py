"""Fixture-only history snapshot tests, with persistent ignored local artifacts."""
import argparse, json, subprocess, sys, unittest, re
from pathlib import Path
from .mobile_stream_history import manifest, verify_manifest, verify_prefix, publish, read_revision, digest
from .mobile_stream_dedup import reconcile, ConflictingEvent
from .mobile_stream_validation import canonical, validated_frame
from .test_p2_2b_mobile_dedup import reference_rows
from .test_p2_2a_mobile_spark import ROOT, PACKAGE, BOOTSTRAP

TOPIC='food-mobile-test-p22a-123456abcdef'

class Tests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(r,topic=TOPIC) for r in reference_rows()]
        self.ids,self.metrics=reconcile(self.rows,TOPIC)
        self.meta=manifest(TOPIC,1,self.rows,self.ids,self.metrics)
    def test_manifest(self):
        verify_manifest(self.meta,TOPIC,1,self.ids)
        self.assertEqual(self.meta['offsets'],[4,4,4])
        self.assertEqual(self.meta['metrics']['unique'],3)
    def test_order_independence(self):
        self.assertEqual(manifest(TOPIC,1,list(reversed(self.rows)),self.ids,self.metrics),self.meta)
    def test_tampering(self):
        for bad in (dict(self.meta,history_sha256='0'*64),dict(self.meta,revision=2),dict(self.meta,offsets=[3,4,4]),dict(self.meta,metrics=dict(self.metrics,unique=2))):
            with self.assertRaises(RuntimeError): verify_manifest(bad,TOPIC,1,self.ids)
    def test_prefix(self):
        newer=self.rows+[dict(self.rows[0],offset=4)]
        ids,m=reconcile(newer,TOPIC)
        verify_prefix(self.meta,self.ids,newer,ids)
        self.assertEqual(m['duplicates'],2)
        with self.assertRaises(RuntimeError): verify_prefix(self.meta,self.ids,newer[1:],ids)
    def test_real_topic_disabled(self):
        with self.assertRaises(RuntimeError): manifest('food-mobile-serving-v2',1,self.rows,self.ids,self.metrics)
        with self.assertRaises(RuntimeError): publish(None,None,'food-mobile-serving-v2','.')
    def test_conflict(self):
        row=self.rows[0]; e=json.loads(row['event_json']); e['recorded_nova']=2
        with self.assertRaises(ConflictingEvent): manifest(TOPIC,2,self.rows+[dict(row,offset=4,event_json=canonical(e))],self.ids,self.metrics)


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
    run=ROOT/'data'/'phase2_history_fixture'/topic
    subprocess.run(['git','check-ignore','-q',str(run.relative_to(ROOT))+'/manifest.json'],cwd=ROOT,check=True)
    run.mkdir(parents=True,exist_ok=False)
    store=run/'history'; store.mkdir()
    print('Persistent fixture directory:',run,flush=True)
    spark=(SparkSession.builder.appName('IngrediScope-P2.2c').master('local[2]')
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
        q=drain(12); first,changed=publish(spark,frame(),topic,store)
        if not changed or first['metrics']!=dict(received=12,rejected=8,valid=4,unique=3,duplicates=1): raise RuntimeError('Wave 1 mismatch')
        first_path=store/'revision_000001'
        saved=(first_path/'manifest.json').read_bytes()
        first_meta,first_ids=read_revision(spark,first_path,topic,1)
        if first_meta!=first or len(first_ids)!=3: raise RuntimeError('First history readback mismatch')
        print('PASS: revision 1 persisted; 3 unique events',flush=True)
        expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=2,event=a))
        q=drain(2,q); second,changed=publish(spark,frame(),topic,store)
        if not changed or second['metrics']!=dict(received=14,rejected=8,valid=6,unique=4,duplicates=2): raise RuntimeError('Wave 2 mismatch')
        second_path=store/'revision_000002'
        second_meta,second_ids=read_revision(spark,second_path,topic,2)
        if second_meta!=second or not first_ids.items()<=second_ids.items() or (first_path/'manifest.json').read_bytes()!=saved: raise RuntimeError('Cumulative history mismatch')
        print('PASS: revision 2 persisted; 4 unique events; revision 1 unchanged',flush=True)
        q=drain(0,q)
        if publish(spark,frame(),topic,store)!=(second,False): raise RuntimeError('No-input replay changed history')
        print('PASS: no-input drain; no extra revision',flush=True)
        expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=3,event=a))
        drain(1,q)
        try: publish(spark,frame(),topic,store)
        except ConflictingEvent: pass
        else: raise RuntimeError('Conflicting UUID accepted')
        if len(list(store.glob('revision_*')))!=2 or read_revision(spark,first_path,topic,1)!=(first_meta,first_ids) or read_revision(spark,second_path,topic,2)!=(second_meta,second_ids): raise RuntimeError('Conflict changed stored history')
        print('PASS: conflict blocked; both stored revisions verified',flush=True)
        print('SUCCESS: fixture-only persistent Parquet history passed',flush=True)
    finally:
        if query is not None and query.isActive: query.stop()
        spark.stop()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--live',action='store_true'); a=p.parse_args()
    if a.live: live()
    else: unittest.main(argv=[sys.argv[0]],verbosity=2)
