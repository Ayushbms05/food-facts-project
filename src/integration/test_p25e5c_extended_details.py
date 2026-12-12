"""Synthetic endpoint tests: no database, images, model or analytics required."""
import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from . import extended_details_api as api

GTIN = '00000000000017'
BASE = {'record_id': 1, 'gtin14': GTIN, 'obsolete': False, 'conflict': False}
DETAIL = {'record_id': 1, 'gtin14': GTIN, 'off_metadata': dict.fromkeys(api.META_FIELDS),
          'usda_branded_category': None, 'usda_food_category_id': None, 'has_image_candidate': False}

class Cursor:
    def __init__(self, responses): self.responses = iter(responses); self.calls = []
    def execute(self, sql, params): self.calls.append((sql,params))
    def fetchall(self): return next(self.responses)

class Pool:
    def __init__(self, responses, error=None): self.cur=Cursor(responses); self.error=error; self.settings=[]
    @contextmanager
    def connection(self, timeout):
        if self.error: raise self.error
        yield self
    @contextmanager
    def transaction(self): yield
    def execute(self, sql): self.settings.append(sql)
    @contextmanager
    def cursor(self, row_factory): yield self.cur

class Tests(unittest.TestCase):
    def call(self, rows, barcode=GTIN, enabled=True, error=None):
        app=FastAPI(); app.include_router(api.router); pool=Pool(rows,error); app.state.pool=pool
        with patch.dict(os.environ,{api.FLAG:'1' if enabled else '0'}):
            with TestClient(app) as client: response=client.get('/products/'+barcode+'/extended')
        self.assertEqual(response.headers['cache-control'],'no-store')
        return response,pool
    def test_found(self):
        r,p=self.call([[BASE],[DETAIL]]); self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['off_metadata'],DETAIL['off_metadata'])
        self.assertEqual(r.json()['usda_metadata'],{'branded_food_category':None,'food_category_id':None})
        self.assertEqual(p.cur.calls,[(api.BASE_SQL,(GTIN,)),(api.DETAIL_SQL,(1,GTIN))])
        self.assertIn('READ ONLY',p.settings[0]); self.assertIn('REPEATABLE READ',p.settings[0])
    def test_checked_metadata(self):
        detail={**DETAIL,'has_image_candidate':True,'usda_branded_category':'Fixture category'}
        r,_=self.call([[BASE],[detail]]); self.assertEqual(r.status_code,200)
        self.assertTrue(r.json()['has_image_candidate']); self.assertNotIn('image_url',r.json())
    def test_disabled(self):
        r,p=self.call([],enabled=False); self.assertEqual(r.status_code,503); self.assertFalse(p.cur.calls)
    def test_invalid(self):
        r,p=self.call([],barcode='bad'); self.assertEqual(r.status_code,400); self.assertFalse(p.cur.calls)
    def test_absent(self): self.assertEqual(self.call([[]])[0].status_code,404)
    def test_obsolete(self): self.assertEqual(self.call([[{**BASE,'obsolete':True}]])[0].status_code,404)
    def test_conflict(self): self.assertEqual(self.call([[{**BASE,'conflict':True}]])[0].status_code,409)
    def test_duplicate(self): self.assertEqual(self.call([[BASE,{**BASE,'record_id':2}]])[0].status_code,409)
    def test_no_enrichment(self):
        r,_=self.call([[BASE],[]]); self.assertEqual(r.json()['status'],'extended_metadata_unavailable')
    def test_identity(self): self.assertEqual(self.call([[BASE],[{**DETAIL,'record_id':2}]])[0].status_code,500)
    def test_unexpected_field(self):
        self.assertEqual(self.call([[BASE],[{**DETAIL,'off_metadata':{**DETAIL['off_metadata'],'unknown':'x'}}]])[0].status_code,500)
    def test_timeout(self): self.assertEqual(self.call([],error=psycopg.errors.QueryCanceled())[0].status_code,503)
    def test_database(self): self.assertEqual(self.call([],error=psycopg.OperationalError())[0].status_code,503)

if __name__=='__main__': unittest.main()
