"""Offline endpoint tests; no live connections or credentials."""
import json
import os
import unittest
from copy import deepcopy
from unittest.mock import patch, MagicMock
from . import mobile_fixture_insights as api
from .test_p2_2e_mobile_db import example
from .mobile_stream_aggregation import totals
from .mobile_stream_history import digest


class Tests(unittest.TestCase):
    def setUp(self):
        self.s=example();self.topic=self.s['topic']
        self.conn=MagicMock();self.conn.__enter__.return_value=self.conn
        self.env=patch.dict(os.environ,{api.FLAG:'1'})
        self.env.start();self.addCleanup(self.env.stop)
        self.connect=patch.object(api,'connection',return_value=self.conn).start();self.addCleanup(patch.stopall)
        self.permissions=patch.object(api,'verify_permissions').start()
        self.list=patch.object(api,'list_latest',return_value={self.topic:1}).start()
        self.load=patch.object(api,'load_latest',return_value=self.s).start()
    def get(self,code):
        r=api.fixture_insights();self.assertEqual(r.status_code,code)
        self.assertEqual(r.headers['cache-control'],'no-store')
        return json.loads(r.body)
    def test_disabled(self):
        for flag in ('','0','true'):
            with patch.dict(os.environ,{api.FLAG:flag}):
                self.assertEqual(self.get(404),{'status':'fixture_disabled'})
        self.connect.assert_not_called()
    def test_valid(self):
        v=self.get(200)
        self.assertEqual(set(v),{'status','schema_version','data_source','topic','revision','window_minutes','totals','lookup_success_pct','prediction_completion_pct','counts'})
        self.assertEqual(v['data_source'],'development_fixture');self.assertEqual(v['totals'],self.s['totals'])
        self.load.assert_called_once_with(self.conn,self.topic)
        self.permissions.assert_called_once_with(self.conn)
        self.conn.execute.assert_called_once_with('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        self.assertNotIn('rows',v);self.assertNotIn('event_id',json.dumps(v));self.assertNotIn('gtin14',json.dumps(v))
    def test_preferred(self):
        s=dict(self.s,topic=api.PREFERRED);self.list.return_value={self.topic:1,api.PREFERRED:1};self.load.return_value=s
        self.assertEqual(self.get(200)['topic'],api.PREFERRED)
    def test_empty_database(self):
        self.list.return_value={};self.assertEqual(self.get(404),{'status':'no_fixture_snapshot'});self.load.assert_not_called()
    def test_empty_snapshot(self):
        self.load.return_value=dict(self.s,rows=[],totals=totals([]),aggregate_sha256=digest([]))
        v=self.get(200);self.assertIsNone(v['lookup_success_pct']);self.assertIsNone(v['prediction_completion_pct'])
    def test_tampered(self):
        s=deepcopy(self.s);s['rows'][0]['count']+=1;self.load.return_value=s
        self.assertEqual(self.get(503),{'status':'fixture_unavailable'})
    def test_real_topic(self):
        self.list.return_value={'food-mobile-serving-v2':1};self.load.return_value=dict(self.s,topic='food-mobile-serving-v2')
        self.assertEqual(self.get(503),{'status':'fixture_unavailable'})
    def test_failure_redacted(self):
        self.connect.side_effect=RuntimeError('secret-path-and-password')
        self.assertEqual(self.get(503),{'status':'fixture_unavailable'})
    def test_revision_mismatch(self):
        self.list.return_value={self.topic:2};self.assertEqual(self.get(503),{'status':'fixture_unavailable'})
    def test_router(self):
        self.assertEqual([(r.path,r.methods) for r in api.router.routes],[('/insights/fixture',{'GET'})])

if __name__=='__main__': unittest.main(verbosity=2)
