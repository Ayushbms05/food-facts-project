import os
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from . import catalogue_demo_images as m, phone_demo as launcher

class DemoImagesTests(unittest.TestCase):
    def test_expected(self):
        a,b=[m.expected(x) for x in m.SPECS]
        self.assertEqual((a['record_id'],b['record_id']),(27,43))
        self.assertEqual((b['width_400'],b['height_400']),(300,400))
        self.assertTrue(b['candidate_url'].endswith('/front_en.3.400.jpg'))
    def test_host(self):
        h='mac.example.ts.net';header=[(b'host',h.encode())]
        self.assertTrue(m.allowed('127.0.0.1',header,h))
        self.assertFalse(m.allowed('100.1.2.3',header,h))
        self.assertFalse(m.allowed('127.0.0.1',header+header,h))
        self.assertFalse(m.allowed('127.0.0.1',header,'other.example.ts.net'))
    def test_deadline(self):
        self.assertTrue(m.alive('101',100));self.assertFalse(m.alive('100',100));self.assertFalse(m.alive(None,100));self.assertFalse(m.alive(str(100+1801*10**9),100))
    def test_normal_env(self):
        with patch.dict(os.environ,{m.FLAG:'1',m.HOST:'mac.example.ts.net',m.DEADLINE:'123',m.PREFIX+next(iter(m.SPECS)):'secret'}):
            env=launcher.demo_env()
            self.assertEqual(env[m.FLAG],'0');self.assertNotIn(m.HOST,env);self.assertNotIn(m.DEADLINE,env);self.assertNotIn(m.PREFIX+next(iter(m.SPECS)),env)
    def test_route_denials(self):
        h='mac.example.ts.net';r=SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'),scope={'headers':[(b'host',h.encode())]})
        env={m.FLAG:'1',m.HOST:h,m.DEADLINE:str(time.monotonic_ns()+10**9),m.auth.FLAG:'0',m.reviewed.FLAG:'0','FOOD_PRODUCT_IMAGES_ENABLED':'0','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'0','FOOD_MOBILE_ANALYTICS_ENABLED':'0'}
        with patch.dict(os.environ,env,clear=True),patch.object(m,'metadata',side_effect=AssertionError('no network')):
            self.assertEqual(m.catalogue_demo_image('00000000000000',r).status_code,404)
            self.assertEqual(m.catalogue_demo_image(next(iter(m.SPECS)),r).status_code,503)
            r.client.host='100.1.2.3';self.assertEqual(m.catalogue_demo_image(next(iter(m.SPECS)),r).status_code,403)
            os.environ[m.FLAG]='0';self.assertEqual(m.catalogue_demo_image(next(iter(m.SPECS)),r).status_code,503)
    def test_invalid_bundle(self):
        with self.assertRaises(ValueError):m.validate(next(iter(m.SPECS)),{})
    def test_success_and_changed_digest(self):
        import io, base64, hashlib, json
        from PIL import Image
        gtin=next(iter(m.SPECS)); spec=m.SPECS[gtin]; out=io.BytesIO()
        Image.new('RGB',(spec[4],spec[5]),'green').save(out,format='JPEG');body=out.getvalue()
        digest=hashlib.sha256(body).hexdigest()
        with patch.dict(m.SPECS,{gtin:spec[:-2]+(len(body),digest)}):
            c=m.expected(gtin)
            bundle=dict(status='reviewed_image_rehearsal',schema_version=1,candidate=c,jpeg_base64=base64.b64encode(body).decode(),jpeg_bytes=len(body),jpeg_sha256=digest,uploader_credit='fixture',licence_reference=m.audit.LICENCE,source_product_url='https://world.openfoodfacts.org/product/'+c['off_code'],modification_notice=m.reviewed.NOTICE,legal_approval=False)
            self.assertEqual(m.validate(gtin,bundle),body)
            h='mac.example.ts.net';r=SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'),scope={'headers':[(b'host',h.encode())]})
            env={m.FLAG:'1',m.HOST:h,m.DEADLINE:str(time.monotonic_ns()+10**9),m.auth.FLAG:'0',m.reviewed.FLAG:'0','FOOD_PRODUCT_IMAGES_ENABLED':'0','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'0','FOOD_MOBILE_ANALYTICS_ENABLED':'0',m.PREFIX+gtin:json.dumps(bundle)}
            with patch.dict(os.environ,env,clear=True),patch.object(m,'metadata',side_effect=AssertionError('no network')):
                res=m.catalogue_demo_image(gtin,r);self.assertEqual(res.status_code,200);self.assertEqual(json.loads(res.body),bundle)
                bundle['jpeg_sha256']='0'*64;os.environ[m.PREFIX+gtin]=json.dumps(bundle)
                self.assertEqual(m.catalogue_demo_image(gtin,r).status_code,503)
