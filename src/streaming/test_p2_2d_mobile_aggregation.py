"""Offline aggregate oracle tests and read-only Spark fixture history tests."""
import argparse
import json
import re
import sys
import unittest
from .mobile_event_schema import make_mobile_event
from .mobile_stream_validation import canonical
from .mobile_stream_dedup import reconcile
from .mobile_stream_history import TOPIC_PATTERN, manifest
from .mobile_stream_aggregation import reference, totals, window_start, aggregate, aggregate_revision
from .test_p2_2a_mobile_spark import ROOT

TOPIC='food-mobile-test-p22a-123456abcdef'


def fixture():
    events = [
        make_mobile_event('barcode_scan','found',gtin14='00000105000011',recorded_nova=1),
        make_mobile_event('barcode_scan','not_found'),
        make_mobile_event('nova_prediction','predicted',input_source='manual',predicted_nova=1),
        make_mobile_event('nova_prediction','predicted',input_source='ocr',predicted_nova=3),
        make_mobile_event('barcode_scan','found',gtin14='00000105000011'),
        make_mobile_event('nova_prediction','needs_review',input_source='ocr')]
    stamps=['2026-12-10T14:04:59.999Z','2026-12-10T14:05:00.000Z','2026-12-10T14:05:01.000Z',
            '2026-12-10T14:09:59.999Z','2026-12-10T14:10:00.000Z','2026-12-10T14:10:01.000Z']
    rows=[]
    for i,(e,t) in enumerate(zip(events,stamps)):
        e['event_time']=t
        rows.append(dict(topic=TOPIC,partition=i%3,offset=i//3,reason='valid',event_json=canonical(e),event_id=e['event_id'],event_time_text=t))
    ids,metrics=reconcile(rows,TOPIC)
    return manifest(TOPIC,1,rows,ids,metrics),ids


class Tests(unittest.TestCase):
    def setUp(self): self.meta,self.ids=fixture()
    def test_boundary(self):
        self.assertEqual(window_start('2026-12-10T14:04:59.999Z'),'2026-12-10T14:00:00Z')
        self.assertEqual(window_start('2026-12-10T14:05:00.000Z'),'2026-12-10T14:05:00Z')
        self.assertEqual([r['count'] for r in reference(self.meta,self.ids) if r['metric']=='requests'],[1,3,2])
    def test_totals(self):
        self.assertEqual(totals(reference(self.meta,self.ids)),dict(requests=6,lookups=3,found=2,predictions=3,predicted=2,manual=1,ocr=2))
    def test_nova(self):
        rows=reference(self.meta,self.ids)
        self.assertEqual(sorted(r['category'] for r in rows if r['metric']=='recorded_nova'),['1','unknown'])
        self.assertEqual(sorted(r['category'] for r in rows if r['metric']=='predicted_nova'),['1','3'])
    def test_privacy(self):
        self.assertTrue(all(set(r)=={'window_start_utc','metric','category','count'} for r in reference(self.meta,self.ids)))
        with self.assertRaises(RuntimeError): reference(dict(self.meta,topic='food-mobile-serving-v2'),self.ids)
    def test_tamper(self):
        with self.assertRaises(RuntimeError): reference(dict(self.meta,history_sha256='0'*64),self.ids)
    def test_empty_and_order(self):
        self.assertEqual(reference(self.meta,self.ids),reference(self.meta,dict(reversed(list(self.ids.items())))))
        ids,metrics=reconcile([],TOPIC)
        self.assertEqual(reference(manifest(TOPIC,1,[],ids,metrics),ids),[])


def live(topic):
    import pyspark
    from pyspark.sql import SparkSession
    if not re.fullmatch(TOPIC_PATTERN,topic): raise RuntimeError('Fixture topic required')
    root=ROOT/'data'/'phase2_history_fixture'/topic/'history'
    if not root.is_dir() or root.resolve()!=root.absolute(): raise RuntimeError('Expected existing non-symlink fixture history')
    if pyspark.__version__!='4.1.4': raise RuntimeError('Use existing Spark 4.1.4')
    spark=(SparkSession.builder.appName('IngrediScope-P2.2d').master('local[2]')
        .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
        .config('spark.sql.session.timeZone','UTC').getOrCreate())
    try:
        if spark.version!='4.1.4': raise RuntimeError('Unexpected Spark JVM version')
        spark.sparkContext.setLogLevel('WARN')
        results=[]
        for rev in (1,2):
            path=root/f'revision_{rev:06d}'
            if path.is_symlink(): raise RuntimeError('Unexpected symlink')
            result=aggregate_revision(spark,path,topic,rev)
            expected=dict(requests=rev+2,lookups=2,found=1,predictions=rev,predicted=rev,manual=1,ocr=rev-1)
            if result['totals']!=expected: raise RuntimeError('History aggregate totals mismatch')
            results.append(result)
            print(f'PASS: revision {rev}',json.dumps(result['totals'],sort_keys=True),flush=True)
        if aggregate_revision(spark,root/'revision_000002',topic,2)!=results[1]: raise RuntimeError('Repeat aggregation changed result')
        print('PASS: repeat read unchanged; no cross-revision double counting',flush=True)
        meta,ids=fixture(); result=aggregate(spark,meta,ids)
        if [r['count'] for r in result['rows'] if r['metric']=='requests']!=[1,3,2]: raise RuntimeError('Window boundary mismatch')
        print('PASS: UTC window boundaries, unknown NOVA and needs-review cases',flush=True)
        empty,metrics=reconcile([],TOPIC)
        if aggregate(spark,manifest(TOPIC,1,[],empty,metrics),empty)['rows']!=[]: raise RuntimeError('Empty aggregation mismatch')
        print('PASS: empty history produces no metric rows',flush=True)
        print('SUCCESS: fixture-only snapshot aggregation passed',flush=True)
    finally: spark.stop()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--live',metavar='FIXTURE_TOPIC');a=p.parse_args()
    if a.live: live(a.live)
    else: unittest.main(argv=[sys.argv[0]],verbosity=2)
