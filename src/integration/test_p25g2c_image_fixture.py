"""Offline ASGI and launcher checks; no live services or external images."""
import hashlib
import io
import os
import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from . import image_https_fixture as f
from . import phone_demo as demo
from .image_fixture_probe import verify_fixture
from urllib.error import HTTPError
from email.message import Message

HOST='mac.example.ts.net'
TOKEN='a'*64
HEADERS={'Host':HOST,f.HEADER:TOKEN}
ENV={f.FLAG:'1',f.TOKEN_ENV:TOKEN,f.HOST_ENV:HOST,'FOOD_PRODUCT_IMAGES_ENABLED':'0','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'0','FOOD_MOBILE_ANALYTICS_ENABLED':'0'}

class FixtureTests(unittest.TestCase):
    def setUp(self):
        app=FastAPI();app.include_router(f.router)
        self.client=TestClient(app,client=('127.0.0.1',12345))
        self.env=patch.dict(os.environ,ENV,clear=True);self.env.start();self.addCleanup(self.env.stop)
        self.addCleanup(self.client.close)
    def test_valid_jpeg(self):
        res=self.client.get(f.PATH,headers=HEADERS)
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.headers['content-type'],'image/jpeg')
        self.assertEqual(res.headers['cache-control'],'no-store')
        self.assertEqual(res.headers['x-image-source'],'development_fixture')
        self.assertEqual(res.headers['x-content-type-options'],'nosniff')
        self.assertEqual(res.headers['x-image-sha256'],hashlib.sha256(res.content).hexdigest())
        self.assertEqual(res.content,f.fixture_bytes())
        with Image.open(io.BytesIO(res.content)) as im:
            self.assertEqual((im.format,im.size),('JPEG',(240,160)));im.load()
    def test_disabled_and_conflicting_flags(self):
        for flag,val in ((f.FLAG,'0'),('FOOD_PRODUCT_IMAGES_ENABLED','1'),('FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED','1'),('FOOD_MOBILE_ANALYTICS_ENABLED','1')):
            with patch.dict(os.environ,{flag:val}):
                self.assertEqual(self.client.get(f.PATH,headers=HEADERS).status_code,503)
    def test_missing_wrong_and_duplicate(self):
        for h in ({'Host':HOST},{'Host':HOST,f.HEADER:'b'*64}, [('Host',HOST),(f.HEADER,TOKEN),(f.HEADER,TOKEN)]):
            self.assertEqual(self.client.get(f.PATH,headers=h).status_code,403)
    def test_host_binding(self):
        for host in ('127.0.0.1','other.example.ts.net',HOST+':80'):
            self.assertEqual(self.client.get(f.PATH,headers=dict(HEADERS,Host=host)).status_code,403)
        self.assertEqual(self.client.get(f.PATH,headers=dict(HEADERS,Host=HOST+':443')).status_code,200)
        self.assertEqual(self.client.get(f.PATH,headers=[('Host',HOST),('Host',HOST),(f.HEADER,TOKEN)]).status_code,403)
    def test_non_loopback(self):
        app=FastAPI();app.include_router(f.router)
        with TestClient(app,client=('100.64.0.1',12345)) as c:
            self.assertEqual(c.get(f.PATH,headers=HEADERS).status_code,403)
    def test_bad_server_config(self):
        for k,v in ((f.HOST_ENV,'bad'),(f.TOKEN_ENV,''),(f.TOKEN_ENV,'A'*64)):
            with patch.dict(os.environ,{k:v}):
                self.assertEqual(self.client.get(f.PATH,headers=HEADERS).status_code,403)
    def test_no_identity_header_trust(self):
        self.assertEqual(self.client.get(f.PATH,headers={'Host':HOST,'Tailscale-User-Login':'fixture@example.invalid','X-Forwarded-Proto':'https'}).status_code,403)
    def test_normal_launcher_strips_fixture(self):
        with patch.dict(os.environ,{f.FLAG:'1',f.TOKEN_ENV:TOKEN,f.HOST_ENV:HOST}):
            env=demo.demo_env()
        self.assertEqual(env[f.FLAG],'0');self.assertNotIn(f.TOKEN_ENV,env);self.assertNotIn(f.HOST_ENV,env)
        self.assertEqual(env['FOOD_PRODUCT_IMAGES_ENABLED'],'0');self.assertEqual(env['FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED'],'0')
    def test_explicit_fixture_launcher(self):
        env=demo.demo_env(HOST,TOKEN)
        self.assertEqual((env[f.FLAG],env[f.HOST_ENV],env[f.TOKEN_ENV]),('1',HOST,TOKEN))
        self.assertEqual(env['FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED'],'0');self.assertEqual(env['FOOD_MOBILE_ANALYTICS_ENABLED'],'0')
        with self.assertRaises(demo.DemoError):demo.demo_env(HOST,None)
        with self.assertRaises(demo.DemoError):demo.demo_env('bad',TOKEN)

class ProbeTests(unittest.TestCase):
    class Opener:
        def __init__(self, fail=None):self.fail=fail;self.calls=[]
        def open(self,req,timeout):
            self.calls.append(req)
            credential=req.get_header(f.HEADER.capitalize())
            if req.full_url.endswith('/image'):
                code=200 if self.fail=='real' else 503
                body=b'{"status":"product_images_disabled"}'
            elif credential!=TOKEN:
                code=200 if self.fail=='denial' else 403;body=b'{}'
            else:
                code=200;body=f.fixture_bytes()
                if self.fail=='body':body=b'bad'
            headers=Message()
            headers['Content-Type']='image/jpeg';headers['Cache-Control']='no-store';headers['X-Image-Source']='development_fixture'
            headers['X-Image-SHA256']=hashlib.sha256(body).hexdigest()
            if code!=200:raise HTTPError(req.full_url,code,'fixture',headers,io.BytesIO(body))
            res=io.BytesIO(body);res.status=code;res.headers=headers;return res
    def test_probe_success(self):
        op=self.Opener();verify_fixture(op,'https://'+HOST,TOKEN)
        self.assertEqual(len(op.calls),4)
        self.assertIsNone(op.calls[0].get_header(f.HEADER.capitalize()))
    def test_probe_denial_failure(self):
        with self.assertRaises(RuntimeError):verify_fixture(self.Opener('denial'),'https://'+HOST,TOKEN)
    def test_probe_bad_body_and_real_route(self):
        for fail in ('body','real'):
            with self.assertRaises(RuntimeError):verify_fixture(self.Opener(fail),'https://'+HOST,TOKEN)

if __name__=='__main__':unittest.main()
