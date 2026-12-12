"""Synthetic HTTP tests; no real database or image requests."""
import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from . import category_browse_api as api

H='ab'*32
C={'namespace':'off_food_group','category_hash':H,'category_value':'en:milk-and-dairy-products','snapshot_product_count':100}

def row(i):
    return dict(record_id=i,gtin14='00000000000017',product_name='Example',brands=None,recorded_nova=1,india_tagged=True,barcode_conflict=False)

class Fake:
    def __init__(self): self.calls=[]; self.category=C; self.rows=[row(1),row(2),row(3)]; self.error=None
    @contextmanager
    def connection(self,**kw): yield self
    @contextmanager
    def transaction(self): yield self
    @contextmanager
    def cursor(self,**kw): yield self
    def execute(self,sql,params=None):
        self.calls.append((sql,params))
        if self.error: raise self.error
    def fetchone(self): return self.category
    def fetchall(self): return self.rows

class TestBrowse(unittest.TestCase):
    def setUp(self):
        self.fake=Fake(); app=FastAPI(); app.state.pool=self.fake; app.include_router(api.router)
        self.client=TestClient(app); self.addCleanup(self.client.close)
        flag=patch.dict(os.environ,{api.FLAG:'1'}); flag.start(); self.addCleanup(flag.stop)
    def get(self,**kwargs):
        params=dict(namespace='off_food_group',category_hash=H,limit=2); params.update(kwargs)
        return self.client.get('/browse/products',params=params)
    def test_disabled(self):
        with patch.dict(os.environ,{api.FLAG:'0'}):
            self.assertEqual(self.get().status_code,503)
            self.assertEqual(self.client.get('/browse/categories').status_code,503)
        self.assertFalse(self.fake.calls)
    def test_shortcuts(self):
        self.fake.rows=[dict(C,display_order=i,display_name=str(i)) for i in range(1,9)]
        r=self.client.get('/browse/categories'); self.assertEqual(r.status_code,200); self.assertEqual(len(r.json()['items']),8)
    def test_bad_shortcuts(self): self.assertEqual(self.client.get('/browse/categories').status_code,500)
    def test_first(self):
        r=self.get(); self.assertEqual(r.status_code,200); b=r.json(); self.assertEqual(b['items'],[row(1),row(2)]); self.assertTrue(b['has_more']); self.assertEqual(b['next_after_id'],2); self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertIn('READ ONLY',self.fake.calls[0][0]); self.assertIn('2500ms',self.fake.calls[1][0])
    def test_next(self):
        self.fake.rows=[row(3)]; b=self.get(after_id=2).json(); self.assertFalse(b['has_more']); self.assertIsNone(b['next_after_id']); self.assertIn('m.record_id>%s',self.fake.calls[-1][0])
    def test_empty(self):
        self.fake.rows=[]; self.assertEqual(self.get().json()['items'],[])
    def test_missing(self):
        self.fake.category=None; self.assertEqual(self.get().status_code,404); self.assertEqual(len(self.fake.calls),3)
    def test_filters(self):
        self.assertEqual(self.get(q='milk%_!',scope='all',nova=1,india_only='true').status_code,200)
        sql,params=self.fake.calls[-1]; self.assertIn('p.india_tagged IS TRUE',sql); self.assertIn('p.recorded_nova=%s',sql); self.assertIn('p.brands ILIKE',sql); self.assertEqual(params,(C['namespace'],bytes.fromhex(H),'%milk!%!_!!%','%milk!%!_!!%',1,3)); self.assertNotIn('milk',sql)
    def test_scope(self):
        for scope,col in [('name','product_name'),('brand','brands')]:
            self.assertEqual(self.get(q='milk',scope=scope).status_code,200); self.assertIn('p.'+col+' ILIKE',self.fake.calls[-1][0])
    def test_invalid(self):
        for args in [dict(category_hash='z'*64),dict(q='ab'),dict(q='ab!cd'),dict(q='milk\x00')]: self.assertEqual(self.get(**args).status_code,400)
        for args in [dict(namespace='other'),dict(limit=51),dict(nova=5),dict(after_id=-1),dict(scope='other'),dict(category_hash='abc')]: self.assertEqual(self.get(**args).status_code,422)
        self.assertFalse(self.fake.calls)
    def test_bad_page(self):
        self.fake.rows=[row(2),row(1)]; self.assertEqual(self.get().status_code,500)
    def test_timeout(self):
        self.fake.error=psycopg.errors.QueryCanceled(); self.assertEqual(self.get().json()['status'],'category_browse_timeout')
    def test_db_error(self):
        self.fake.error=psycopg.Error(); self.assertEqual(self.get().json()['status'],'database_unavailable')

if __name__=='__main__': unittest.main()
