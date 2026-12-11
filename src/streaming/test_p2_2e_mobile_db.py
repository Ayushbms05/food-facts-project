"""P2.2e offline tests, Spark fixture export and isolated database publication."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from uuid import uuid4
from .mobile_stream_history import TOPIC_PATTERN, digest
from .mobile_stream_aggregation import aggregate_revision, reference, totals
from .mobile_stream_db import validate, provision, publish, read, require
from .test_p2_2d_mobile_aggregation import fixture
from .test_p2_2a_mobile_spark import ROOT


def example():
    meta,ids=fixture(); rows=reference(meta,ids)
    return dict(version=1,topic=meta['topic'],history_revision=1,history_sha256=meta['history_sha256'],window_minutes=5,rows=rows,totals=totals(rows),aggregate_sha256=digest(rows))


class Tests(unittest.TestCase):
    def setUp(self): self.s=example()
    def test_valid(self): self.assertEqual(validate(self.s),digest(self.s))
    def test_real_topic(self):
        with self.assertRaises(RuntimeError): validate(dict(self.s,topic='food-mobile-serving-v2'))
    def test_extra_fields(self):
        self.s['rows'][0]['event_id']='fixture'
        with self.assertRaises(RuntimeError): validate(self.s)
    def test_duplicate(self):
        self.s['rows'].insert(0,deepcopy(self.s['rows'][0]));self.s['aggregate_sha256']=digest(self.s['rows'])
        with self.assertRaises(RuntimeError): validate(self.s)
    def test_reconcile(self):
        row=next(r for r in self.s['rows'] if r['metric']=='lookup_status');row['count']+=1
        self.s['totals']=totals(self.s['rows']);self.s['aggregate_sha256']=digest(self.s['rows'])
        with self.assertRaises(RuntimeError): validate(self.s)
    def test_hash(self):
        with self.assertRaises(RuntimeError): validate(dict(self.s,aggregate_sha256='0'*64))
    def test_window_category(self):
        for field,value in [('window_start_utc','2026-12-10T14:01:00Z'),('category','other'),('count',True)]:
            s=deepcopy(self.s);s['rows'][0][field]=value;s['aggregate_sha256']=digest(s['rows'])
            with self.assertRaises(RuntimeError): validate(s)
    def test_empty(self):
        s=dict(self.s,rows=[],totals=totals([]),aggregate_sha256=digest([]));self.assertEqual(validate(s),digest(s))


def fixture_root(topic):
    require(re.fullmatch(TOPIC_PATTERN,topic),'Fixture topic required')
    root=ROOT/'data'/'phase2_history_fixture'/topic
    require(root.is_dir() and root.resolve()==root.absolute(),'Fixture directory missing or symlinked')
    require(subprocess.run(['git','check-ignore','-q',str(root.relative_to(ROOT))+'/'],cwd=ROOT).returncode==0,'Fixture data must be ignored')
    return root


def expected_totals(rev):
    return dict(requests=rev+2,lookups=2,found=1,predictions=rev,predicted=rev,manual=1,ocr=rev-1)


def export(topic):
    import pyspark
    from pyspark.sql import SparkSession
    root=fixture_root(topic)
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4')
    spark=(SparkSession.builder.appName('IngrediScope-P2.2e-export').master('local[2]').config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3').config('spark.sql.session.timeZone','UTC').getOrCreate())
    try:
        require(spark.version=='4.1.4','Unexpected Spark JVM')
        snapshots=[]
        for rev in (1,2):
            path=root/'history'/f'revision_{rev:06d}'
            require(path.is_dir() and path.resolve()==path.absolute(),'Unexpected revision path')
            s=aggregate_revision(spark,path,topic,rev)
            require(s['totals']==expected_totals(rev),'Unexpected fixture totals')
            snapshots.append(dict(snapshot=s,sha256=validate(s)))
        target=root/'p22e_aggregate_export.json'
        payload=dict(version=1,snapshots=snapshots)
        require(not target.is_symlink(),'Export symlink forbidden')
        if target.exists(): require(json.loads(target.read_text())==payload,'Existing export differs; no overwrite')
        else:
            with target.open('x') as f: json.dump(payload,f,sort_keys=True,indent=2)
        print('PASS: two independently verified aggregate revisions exported:',target.relative_to(ROOT),flush=True)
    finally: spark.stop()


def load_export(topic):
    path=fixture_root(topic)/'p22e_aggregate_export.json'
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<10_000_000,'Expected bounded fixture export')
    wrapper=json.loads(path.read_text()); require(set(wrapper)=={'version','snapshots'} and wrapper['version']==1 and len(wrapper['snapshots'])==2,'Bad export envelope')
    result=[]
    for rev,item in enumerate(wrapper['snapshots'],1):
        require(set(item)=={'snapshot','sha256'},'Bad snapshot envelope')
        s=item['snapshot'];require(validate(s)==item['sha256'] and s['topic']==topic and s['history_revision']==rev and s['totals']==expected_totals(rev),'Export reconciliation failed')
        result.append(s)
    return result


def database(topic):
    import psycopg
    from src.integration.api_db_access import read_password
    snapshots=load_export(topic)
    # Existing local admin is used for this fixture-only DDL and insert test.
    # No role/grant changes; production writer and read-only reader are future work.
    def connect():
        return psycopg.connect(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',password=read_password(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,options='-c statement_timeout=10000 -c lock_timeout=5000')
    with connect() as conn:
        require(conn.execute('SELECT current_database(),current_user').fetchone()==('foodfacts','food_admin'),'Unexpected database identity')
        provision(conn)
    for s in snapshots:
        with connect() as conn: inserted=publish(conn,s)
        print(f"PASS: revision {s['history_revision']} {'inserted' if inserted else 'already present'}; {len(s['rows'])} aggregate rows verified",flush=True)
    with connect() as conn:
        for s in snapshots: require(not publish(conn,s),'Repeat created duplicate revision')
    print('PASS: repeat publication is a no-op',flush=True)
    # Change only source fingerprint: valid snapshot shape, different immutable identity contents.
    bad=dict(snapshots[1],history_sha256=('0' if snapshots[1]['history_sha256'][0]!='0' else '1')+snapshots[1]['history_sha256'][1:])
    try:
        with connect() as conn: publish(conn,bad)
    except RuntimeError as exc:
        require(str(exc)=='Conflicting snapshot; no overwrite','Unexpected conflict failure')
    else: raise RuntimeError('Conflict accepted')
    print('PASS: conflicting revision refused',flush=True)
    # Deliberately roll back an otherwise valid insert on a fresh fixture topic.
    class PlannedRollback(Exception): pass
    trial=dict(snapshots[0],topic='food-mobile-test-p22a-'+uuid4().hex[:12])
    try:
        with connect() as conn:
            require(publish(conn,trial),'Rollback fixture identity collision')
            raise PlannedRollback()
    except PlannedRollback: pass
    with connect() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        for s in snapshots: require(read(conn,topic,s['history_revision'])==s,'Post-commit readback changed')
        require(conn.execute('SELECT count(*) FROM analytics_v2_fixture.snapshots WHERE topic=%s',(topic,)).fetchone()==(2,),'Unexpected revision count')
        for table in ('snapshots','window_counts'):
            require(conn.execute(f'SELECT count(*) FROM analytics_v2_fixture.{table} WHERE topic=%s',(trial['topic'],)).fetchone()==(0,),'Rollback left rows')
    print('PASS: forced rollback left no rows; both committed revisions unchanged',flush=True)
    print('SUCCESS: fixture-only PostgreSQL aggregate storage passed',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--export',metavar='FIXTURE_TOPIC');g.add_argument('--publish',metavar='FIXTURE_TOPIC');a=p.parse_args()
    if a.export: export(a.export)
    elif a.publish: database(a.publish)
    else: unittest.main(argv=[sys.argv[0]],verbosity=2)
