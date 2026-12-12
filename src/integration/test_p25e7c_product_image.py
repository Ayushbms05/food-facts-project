"""Synthetic endpoint tests: no upstream requests or database access."""
import io
import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import psycopg
from . import product_image_api as api
from .product_image_cache import ImageResult
from .image_access_policy import TOKEN_ENV, TOKEN_HEADER

FIXTURE_TOKEN='a'*64
HEADER=TOKEN_HEADER.decode('ascii')

CODE='3168930010883'
GTIN='0'+CODE
BASE=dict(record_id=42,gtin14=GTIN,obsolete=False,conflict=False)
ROW=dict(record_id=42,gtin14=GTIN,off_code=CODE,serving_projection_sha256='a'*64,
         image_key='front_fr',image_id=2,revision=4,height_400=30,width_400=20)

class FakePool:
    def __init__(self): self.base=[dict(BASE)]; self.rows=[dict(ROW)]; self.calls=[]; self.error=None; self.active=False
    @contextmanager
    def connection(self,**kw):
        self.active=True
        try: yield self
        finally: self.active=False
    @contextmanager
    def transaction(self): yield self
    @contextmanager
    def cursor(self,**kw): yield self
    def execute(self,sql,params=None):
        self.calls.append((sql,params)); self.sql=sql
        if self.error: raise self.error
    def fetchall(self): return self.base if self.sql==api.BASE_SQL else self.rows

class TestImage(unittest.TestCase):
    def setUp(self):
        self.pool=FakePool(); app=FastAPI(); app.state.pool=self.pool; app.include_router(api.router)
        # ASGI TestClient supports explicit client address on recent Starlette.
        # Rewrite the scope here for compatibility with the existing test environment.
        async def local_app(scope,receive,send):
            if scope['type']=='http': scope={**scope,'client':('127.0.0.1',12345)}
            await app(scope,receive,send)
        self.client=TestClient(local_app); self.addCleanup(self.client.close)
        flags=patch.dict(os.environ,{api.FLAG:'1',api.UPSTREAM_FLAG:'0',TOKEN_ENV:FIXTURE_TOKEN}); flags.start(); self.addCleanup(flags.stop)
        self.cache=patch.object(api,'_CACHE'); self.mock=self.cache.start(); self.addCleanup(self.cache.stop)
    def get(self,code=CODE,headers=None):
        return self.client.get('/products/'+code+'/image',headers={HEADER:FIXTURE_TOKEN} if headers is None else headers)
    def test_missing_wrong_or_forwarded_credential(self):
        for headers in ({},{HEADER:'b'*64},{HEADER:FIXTURE_TOKEN,'X-Forwarded-For':'100.64.0.1'},[(HEADER,FIXTURE_TOKEN),(HEADER,FIXTURE_TOKEN)]):
            self.assertEqual(self.get(headers=headers).status_code,403)
        self.assertFalse(self.pool.calls); self.mock.get.assert_not_called()
    def test_bad_server_credential(self):
        for token in ('','short','A'*64):
            with patch.dict(os.environ,{TOKEN_ENV:token}):
                self.assertEqual(self.get().status_code,403)
        self.assertFalse(self.pool.calls); self.mock.get.assert_not_called()
    def test_disabled(self):
        with patch.dict(os.environ,{api.FLAG:'0'}): self.assertEqual(self.get().json()['status'],'product_images_disabled')
        self.assertFalse(self.pool.calls); self.mock.get.assert_not_called()
    def test_invalid(self):
        self.assertEqual(self.get('invalid').status_code,400); self.assertFalse(self.pool.calls)
    def test_candidate_upstream_disabled(self):
        r=self.get(); self.assertEqual(r.status_code,503); self.assertEqual(r.json()['status'],'image_upstream_disabled')
        self.assertIn('READ ONLY',self.pool.calls[0][0]); self.assertEqual(self.pool.calls[-1][1],(42,GTIN)); self.mock.get.assert_not_called()
    def test_missing_product(self):
        self.pool.base=[]; self.assertEqual(self.get().json()['status'],'not_found')
    def test_obsolete(self):
        self.pool.base[0]['obsolete']=True; self.assertEqual(self.get().status_code,404)
    def test_conflict(self):
        self.pool.base[0]['conflict']=True; self.assertEqual(self.get().status_code,409)
        self.pool.base=[dict(BASE),dict(BASE)]; self.assertEqual(self.get().status_code,409)
    def test_missing_image(self):
        self.pool.rows=[]; self.assertEqual(self.get().json()['status'],'image_unavailable')
    def test_bad_identity(self):
        self.pool.rows[0]['gtin14']='0'*14; self.assertEqual(self.get().status_code,500); self.mock.get.assert_not_called()
    def test_bad_reference(self):
        self.pool.rows[0]['image_key']='../front_fr'; self.assertEqual(self.get().status_code,500); self.mock.get.assert_not_called()
    def test_success(self):
        buf=io.BytesIO(); Image.new('RGB',(20,30)).save(buf,format='JPEG'); jpeg=buf.getvalue()
        def result(row):
            self.assertFalse(self.pool.active); self.assertEqual(row['candidate_url'],'https://images.openfoodfacts.org/images/products/316/893/001/0883/front_fr.4.400.jpg'); return ImageResult('verified_jpeg',jpeg)
        self.mock.get.side_effect=result
        with patch.dict(os.environ,{api.UPSTREAM_FLAG:'1'}): r=self.get()
        self.assertEqual(r.status_code,200); self.assertEqual(r.content,jpeg); self.assertEqual(r.headers['content-type'],'image/jpeg'); self.assertEqual(r.headers['cache-control'],'no-store'); self.assertIn('Open Food Facts',r.headers['x-image-attribution'])
    def test_cache_outcomes(self):
        with patch.dict(os.environ,{api.UPSTREAM_FLAG:'1'}):
            for status in ('busy','throttled','cooldown','upstream_blocked','network_error','transport_timeout','transport_error'):
                self.mock.get.return_value=ImageResult(status); self.assertEqual(self.get().status_code,503)
            self.mock.get.return_value=ImageResult('invalid_jpeg'); self.assertEqual(self.get().status_code,404)
    def test_db_timeout(self):
        self.pool.error=psycopg.errors.QueryCanceled(); self.assertEqual(self.get().json()['status'],'image_lookup_timeout')
    def test_db_error(self):
        self.pool.error=psycopg.Error(); self.assertEqual(self.get().json()['status'],'database_unavailable')

if __name__=='__main__': unittest.main()
