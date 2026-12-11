"""Offline view-model tests for the fixture-only V2 dashboard."""
from copy import deepcopy
import unittest
from unittest.mock import patch
from .mobile_fixture_dashboard import view_model
from .mobile_fixture_reader import list_latest, load_latest, ROLE
from .mobile_stream_history import digest
from .mobile_stream_aggregation import totals
from .test_p2_2e_mobile_db import example


class Result:
    def __init__(self,value): self.value=value
    def fetchone(self): return self.value
    def fetchall(self): return self.value


class Conn:
    def __init__(self,rows,role=ROLE): self.rows=rows;self.role=role
    def execute(self,query,args=None):
        if query.startswith('SELECT current_database'): return Result(('foodfacts',self.role))
        if query.startswith('SHOW'): return Result(('on',))
        if query.startswith('SELECT topic,max'): return Result(self.rows)
        raise AssertionError('Unexpected SQL')


class Tests(unittest.TestCase):
    def test_totals(self):
        s=example();v=view_model(s)
        self.assertEqual(v['totals'],s['totals']);self.assertEqual(v['revision'],1)
        self.assertEqual(sum(w['lookups']+w['predictions'] for w in v['windows']),s['totals']['requests'])
    def test_empty(self):
        s=dict(example(),rows=[],totals=totals([]),aggregate_sha256=digest([]));v=view_model(s)
        self.assertIsNone(v['lookup_rate']);self.assertIsNone(v['completion_rate']);self.assertEqual(v['windows'],[])
    def test_separate_labels(self):
        s=example();v=view_model(s)
        for metric in ('recorded_nova','predicted_nova'):
            self.assertEqual(sum(v['counts'][metric].values()),sum(r['count'] for r in s['rows'] if r['metric']==metric))
        self.assertIn('unknown',v['counts']['recorded_nova']);self.assertNotIn('unknown',v['counts']['predicted_nova'])
    def test_tamper(self):
        s=deepcopy(example());s['rows'][0]['count']+=1
        with self.assertRaises(RuntimeError): view_model(s)
    def test_latest(self):
        t=example()['topic'];c=Conn([(t,2)])
        with patch('src.streaming.mobile_fixture_reader.read',return_value='snapshot') as read:
            self.assertEqual(load_latest(c,t),'snapshot');read.assert_called_once_with(c,t,2)
    def test_real_topic(self):
        with self.assertRaises(RuntimeError): list_latest(Conn([('food-mobile-serving-v2',1)]))
        with self.assertRaises(RuntimeError): load_latest(Conn([]),'food-mobile-serving-v2')
    def test_reader_identity(self):
        with self.assertRaises(RuntimeError): list_latest(Conn([],role='food_admin'))
    def test_missing(self):
        self.assertEqual(list_latest(Conn([])),{})
        with self.assertRaises(RuntimeError): load_latest(Conn([]),example()['topic'])

if __name__=='__main__': unittest.main(verbosity=2)
