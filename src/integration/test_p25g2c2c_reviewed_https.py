"""Offline tests with generated JPEG, never the real photograph."""
import copy
import hashlib
import io
import os
import unittest
from unittest.mock import Mock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from . import image_reviewed_https as r, image_https_fixture as f, phone_demo as demo
from .image_reviewed_probe import verify_reviewed
from .product_image_cache import ImageResult
from urllib.error import HTTPError
from email.message import Message

HOST='mac.example.ts.net'
TOKEN='a'*64
HEAD={'Host':HOST,f.HEADER:TOKEN}

class ReviewedTests(unittest.TestCase):
    def setUp(self):
        b=io.BytesIO();Image.new('RGB',(152,400)).save(b,format='JPEG');self.body=b.getvalue()
        p=patch.multiple(r,DIGEST=hashlib.sha256(self.body).hexdigest(),BYTE_COUNT=len(self.body));p.start();self.addCleanup(p.stop)
        self.row=dict(r.review.EXPECTED,serving_projection_sha256='a'*64)
        self.doc={'status':1,'product':{'code':self.row['off_code'],'images':{'7':{'uploader':'synthetic credit'},'front_pt':{'imgid':7,'rev':29,'sizes':{'400':{'w':152,'h':400}}}}}}
        self.lookup=Mock(return_value=self.row);self.fetch=Mock(return_value=ImageResult('verified_jpeg',self.body))
        self.bundle=r.build_bundle(self.doc,fetch=self.fetch,lookup=self.lookup)
        env=demo.demo_env(HOST,TOKEN,self.bundle)
        p=patch.dict(os.environ,env,clear=True);p.start();self.addCleanup(p.stop)
        app=FastAPI();app.include_router(r.router);app.include_router(f.router)
        self.client=TestClient(app,client=('127.0.0.1',12345));self.addCleanup(self.client.close)
    def test_bundle_and_one_fetch(self):
        self.fetch.assert_called_once();self.assertEqual(self.lookup.call_count,2);self.assertEqual(r.validate_bundle(self.bundle),self.body);self.assertFalse(self.bundle['legal_approval'])
    def test_bad_metadata_no_fetch(self):
        self.fetch.reset_mock();self.doc['product']['images']['front_pt']['rev']=30
        with self.assertRaises(ValueError):r.build_bundle(self.doc,fetch=self.fetch,lookup=self.lookup)
        self.fetch.assert_not_called()
    def test_digest_change(self):
        with patch.object(r,'DIGEST','0'*64):
            with self.assertRaises(ValueError):r.validate_bundle(self.bundle)
    def test_credit_and_identity(self):
        for k,v in [('uploader_credit',''),('candidate',{}),('licence_reference','bad'),('legal_approval',True)]:
            with self.assertRaises(ValueError):r.validate_bundle(dict(self.bundle,**{k:v}))
    def test_valid_response(self):
        res=self.client.get(r.PATH,headers=HEAD);self.assertEqual(res.status_code,200);self.assertEqual(res.json(),self.bundle);self.assertEqual(res.headers['cache-control'],'no-store');self.fetch.assert_called_once()
    def test_denial(self):
        for h in ({'Host':HOST},dict(HEAD,Host='other.example.ts.net'),dict(HEAD,**{f.HEADER:'b'*64}),[('Host',HOST),(f.HEADER,TOKEN),(f.HEADER,TOKEN)]):
            self.assertEqual(self.client.get(r.PATH,headers=h).status_code,403)
    def test_disabled_conflicts(self):
        for k,v in ((r.FLAG,'0'),(f.FLAG,'1'),('FOOD_PRODUCT_IMAGES_ENABLED','1'),('FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED','1'),('FOOD_MOBILE_ANALYTICS_ENABLED','1')):
            with patch.dict(os.environ,{k:v}):self.assertEqual(self.client.get(r.PATH,headers=HEAD).status_code,503)
        self.assertEqual(self.client.get(f.PATH,headers=HEAD).status_code,503)
    def test_android_expiry(self):
        with patch.object(r.time,'monotonic_ns',return_value=1000):
            for raw,code in [('1001',200),('1000',503),('bad',503)]:
                with patch.dict(os.environ,{r.DEADLINE_ENV:raw}):
                    self.assertEqual(self.client.get(r.PATH,headers=HEAD).status_code,code)
                    self.assertEqual(self.client.get(r.PATH,headers={'Host':HOST}).status_code,403)
        self.fetch.assert_called_once()
    def test_bad_bundle(self):
        for raw in ('','{','x'*32769):
            with patch.dict(os.environ,{r.BUNDLE_ENV:raw}):self.assertEqual(self.client.get(r.PATH,headers=HEAD).status_code,503)
    def test_normal_env(self):
        env=demo.demo_env();self.assertEqual(env[r.FLAG],'0');self.assertNotIn(r.BUNDLE_ENV,env);self.assertNotIn(f.TOKEN_ENV,env)
        env=demo.demo_env(HOST,TOKEN);self.assertEqual(env[r.FLAG],'0');self.assertNotIn(r.BUNDLE_ENV,env)
        with self.assertRaises(demo.DemoError):demo.demo_env(reviewed_bundle=self.bundle)
    def test_probe(self):
        import json
        bundle=self.bundle
        class Opener:
            calls=0
            def open(self,req,timeout):
                self.calls+=1; h=Message();h['Content-Type']='application/json';h['Cache-Control']='no-store'
                if req.full_url.endswith(r.PATH):code=200 if req.get_header(f.HEADER.capitalize())==TOKEN else 403
                else:code=503
                if code!=200:raise HTTPError(req.full_url,code,'fixture',h,io.BytesIO(b'{}'))
                res=io.BytesIO(json.dumps(bundle).encode());res.status=200;res.headers=h;return res
        op=Opener();verify_reviewed(op,'https://'+HOST,TOKEN,bundle);self.assertEqual(op.calls,5)
        with self.assertRaises(RuntimeError):verify_reviewed(Opener(),'https://'+HOST,TOKEN,dict(bundle,uploader_credit='different'))

if __name__=='__main__':unittest.main()
