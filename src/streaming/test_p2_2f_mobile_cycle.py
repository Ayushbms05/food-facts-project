"""Offline orchestration tests and fresh-process fixture recovery test."""
import argparse
from copy import deepcopy
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import unittest
from .mobile_stream_cycle import cycle, check_topic, PlannedStop, db_request, db_operation
from .mobile_stream_db import require
from .mobile_stream_history import publish, read_revision
from .mobile_stream_aggregation import aggregate_revision
from .mobile_stream_validation import validated_frame
from .mobile_stream_dedup import ConflictingEvent
from .test_p2_2e_mobile_db import example, fixture_root, expected_totals
from .test_p2_2a_mobile_spark import ROOT, PACKAGE, BOOTSTRAP

NATIVE=ROOT/'.venv-integration/bin/python'


class Tests(unittest.TestCase):
    def setUp(self):
        self.s=example(); self.topic=self.s['topic']; self.calls=[]
    def run_cycle(self,fault=None,topic=None,snapshots=None):
        def drain(): self.calls.append('drain'); return 12
        def history(): self.calls.append('history'); return dict(revision=1,history_sha256=self.s['history_sha256']),True
        def aggregate(rev): self.calls.append('aggregate'); return [self.s] if snapshots is None else snapshots
        def database(s): self.calls.append('database'); return 1
        return cycle(topic or self.topic,drain,history,aggregate,database,fault)
    def test_normal(self):
        self.assertEqual(self.run_cycle(),dict(new_input=12,history_revision=1,history_changed=True,inserted=1))
        self.assertEqual(self.calls,['drain','history','aggregate','database'])
    def test_after_history(self):
        with self.assertRaisesRegex(PlannedStop,'after_history'): self.run_cycle('after_history')
        self.assertEqual(self.calls,['drain','history'])
    def test_after_database(self):
        with self.assertRaisesRegex(PlannedStop,'after_database'): self.run_cycle('after_database')
        self.assertEqual(self.calls,['drain','history','aggregate','database'])
    def test_real_topic(self):
        with self.assertRaises(RuntimeError): self.run_cycle(topic='food-mobile-serving-v2')
        self.assertEqual(self.calls,[])
    def test_missing_snapshot(self):
        with self.assertRaises(RuntimeError): self.run_cycle(snapshots=[])
        self.assertNotIn('database',self.calls)
    def test_bad_snapshot(self):
        s=dict(self.s,history_sha256='0'*64)
        with self.assertRaises(RuntimeError): self.run_cycle(snapshots=[s])
        self.assertNotIn('database',self.calls)
    def test_conflict(self):
        def fail(): raise ConflictingEvent('fixture conflict')
        with self.assertRaises(ConflictingEvent): cycle(self.topic,lambda:1,fail,lambda _:self.fail('aggregate'),lambda _:self.fail('database'))


def db(topic):
    import psycopg
    from src.integration.api_db_access import read_password
    check_topic(topic)
    request=json.load(sys.stdin); require(set(request)=={'snapshots'},'Invalid DB request')
    with psycopg.connect(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',password=read_password(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,options='-c statement_timeout=10000 -c lock_timeout=5000') as conn:
        if request['snapshots'] is None: conn.execute('SET TRANSACTION READ ONLY')
        require(conn.execute('SELECT current_database(),current_user').fetchone()==('foodfacts','food_admin'),'Unexpected database identity')
        result=db_operation(conn,topic,request['snapshots'])
    print(json.dumps(result,sort_keys=True))


def run_one(topic,fault):
    import pyspark
    from pyspark.sql import SparkSession
    check_topic(topic); root=fixture_root(topic)
    require((root/'p22f_fixture_marker').is_file() and (root/'p22f_fixture_marker').read_text()==topic,'Not a P2.2f fixture')
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4')
    with (root/'cycle.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spark=(SparkSession.builder.appName('IngrediScope-P2.2f').master('local[2]').config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3').config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false').config('spark.jars.packages',PACKAGE).getOrCreate())
        query=None
        try:
            require(spark.version=='4.1.4','Unexpected Spark JVM')
            spark.sparkContext.setLogLevel('WARN')
            def drain():
                nonlocal query
                source=(spark.readStream.format('kafka').option('kafka.bootstrap.servers',BOOTSTRAP).option('subscribe',topic).option('startingOffsets','earliest').option('failOnDataLoss','true').option('maxOffsetsPerTrigger','12').load())
                query=(validated_frame(source).writeStream.format('parquet').outputMode('append').option('path',str(root/'validated')).option('checkpointLocation',str(root/'checkpoint')).trigger(availableNow=True).start())
                require(query.awaitTermination(180),'Spark query timed out')
                return sum(int(p['numInputRows']) for p in query.recentProgress)
            def history():
                frame=spark.read.parquet(str(root/'validated'))
                expected=json.loads((root/'expected.json').read_text())
                order=lambda r:(r['partition'],r['offset'])
                require(sorted([r.asDict() for r in frame.limit(len(expected)+1).collect()],key=order)==sorted(expected,key=order),'Exact validation mismatch')
                return publish(spark,frame,topic,root/'history')
            def aggregate(revision):
                return [aggregate_revision(spark,root/'history'/f'revision_{r:06d}',topic,r) for r in range(1,revision+1)]
            result=cycle(topic,drain,history,aggregate,lambda s:db_request(NATIVE,ROOT,topic,s)['inserted'],fault)
            print('CYCLE_RESULT '+json.dumps(result,sort_keys=True),flush=True)
        finally:
            if query is not None and query.isActive: query.stop()
            spark.stop()


def live():
    def call(module,*args,body=None):
        return json.loads(subprocess.check_output([str(NATIVE),'-m',module,*args],cwd=ROOT,text=True,input=json.dumps(body) if body is not None else None,timeout=150))
    plan=call('src.streaming.test_p2_2a_mobile_spark','--seed'); topic=plan['topic']; check_topic(topic)
    expected=plan['expected']; require(len(expected)==12,'Unexpected seed')
    root=ROOT/'data'/'phase2_history_fixture'/topic
    require(subprocess.run(['git','check-ignore','-q',str(root.relative_to(ROOT))+'/'],cwd=ROOT).returncode==0,'Fixture data must be ignored')
    root.mkdir(parents=True,exist_ok=False); fixture_root(topic); (root/'history').mkdir()
    (root/'p22f_fixture_marker').write_text(topic)
    def save(): (root/'expected.json').write_text(json.dumps(expected))
    save(); print('Fixture topic:',topic,flush=True)
    def child(fault=None,conflict=False):
        args=[sys.executable,'-m','src.streaming.test_p2_2f_mobile_cycle','--cycle',topic]
        if fault: args+=['--fault',fault]
        p=subprocess.run(args,cwd=ROOT,text=True,stdout=subprocess.PIPE,timeout=420)
        print(p.stdout,end='',flush=True)
        if fault or conflict:
            require(p.returncode==75 and ('EXPECTED_STOP '+(fault or 'conflict')) in p.stdout,'Expected interruption missing')
            return
        require(p.returncode==0,'Cycle child failed')
        lines=[x[13:] for x in p.stdout.splitlines() if x.startswith('CYCLE_RESULT ')]
        require(len(lines)==1,'Missing cycle result'); return json.loads(lines[0])
    def inspect(): return db_request(NATIVE,ROOT,topic)['revisions']
    require(inspect()==[],'Fresh topic already has DB rows')
    child('after_history')
    require((root/'history'/'revision_000001'/'manifest.json').is_file() and inspect()==[],'History boundary mismatch')
    first=child(); require(first==dict(new_input=0,history_revision=1,history_changed=False,inserted=1),'History recovery mismatch')
    before=inspect(); require(len(before)==1 and before[0]['totals']==expected_totals(1),'First DB snapshot mismatch')
    print('PASS: restart after history commit; zero replay; missing DB revision repaired',flush=True)
    a=json.loads(expected[0]['event_json'])
    expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=2,event=a)); save()
    child('after_database'); after=inspect()
    require(len(after)==2 and after[0]==before[0] and after[1]['totals']==expected_totals(2),'Second DB snapshot mismatch')
    second=child(); require(second==dict(new_input=0,history_revision=2,history_changed=False,inserted=0) and inspect()==after,'Post-commit recovery mismatch')
    print('PASS: restart after DB commit; zero replay; no duplicate publication',flush=True)
    expected+=call('src.streaming.test_p2_2b_mobile_dedup','--append-fixture',body=dict(topic=topic,wave=3,event=a)); save()
    child(conflict=True)
    require(len(list((root/'history').glob('revision_*')))==2 and inspect()==after,'Conflict changed publication')
    print('PASS: conflicting UUID blocked; both DB revisions unchanged',flush=True)
    print('SUCCESS: fixture-only cross-process recovery passed',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--live',action='store_true');g.add_argument('--cycle');g.add_argument('--db');p.add_argument('--fault',choices=['after_history','after_database']);a=p.parse_args()
    if a.live: live()
    elif a.db: db(a.db)
    elif a.cycle:
        try: run_one(a.cycle,a.fault)
        except PlannedStop as exc: print('EXPECTED_STOP '+str(exc),flush=True);sys.exit(75)
        except ConflictingEvent: print('EXPECTED_STOP conflict',flush=True);sys.exit(75)
    else: unittest.main(argv=[sys.argv[0]],verbosity=2)
