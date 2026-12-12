import base64, hashlib, io, os, time, unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from PIL import Image
from . import general_catalogue_images as m, phone_demo as launcher
from .product_image_cache import ImageResult

class GeneralImageTests(unittest.TestCase):
    def setUp(self):
        self.gtin='05000169015285';self.record=43;self.row=dict(m.demo.expected(self.gtin),serving_projection_sha256='a'*64)
        self.doc={'status':1,'product':{'code':self.row['off_code'],'images':{'1':{'uploader':'fixture'},'front_en':{'imgid':1,'rev':3,'sizes':{'400':{'w':300,'h':400}}}}}}
        out=io.BytesIO();Image.new('RGB',(300,400)).save(out,format='JPEG');self.body=out.getvalue()
        self.store=m.Store();self.lookup=Mock(return_value=self.row);self.meta=Mock(return_value=self.doc);self.fetch=Mock(return_value=ImageResult('verified_jpeg',self.body));self.clock=Mock(return_value=10.)
    def get(self,record=None):return self.store.get(self.record if record is None else record,self.gtin,lookup=self.lookup,meta=self.meta,fetch=self.fetch,clock=self.clock,sleep=Mock())
    def test_success_and_cache(self):
        code,_,b=self.get();self.assertEqual(code,200);self.assertEqual(b['jpeg_sha256'],hashlib.sha256(self.body).hexdigest());self.assertEqual(base64.b64decode(b['jpeg_base64']),self.body);self.assertEqual(b['uploader_credit'],'fixture');self.assertEqual(self.get()[2],b);self.fetch.assert_called_once();self.meta.assert_called_once()
    def test_wrong_record(self):self.assertEqual(self.get(44)[0],404);self.meta.assert_not_called()
    def test_credit_missing(self):
        del self.doc['product']['images']['1']['uploader'];self.assertEqual(self.get()[0],404);self.fetch.assert_not_called();self.assertEqual(self.get()[0],404);self.meta.assert_called_once()
    def test_identity_change(self):
        self.lookup.side_effect=[self.row,self.row,dict(self.row,serving_projection_sha256='b'*64)];self.assertEqual(self.get()[0],404);self.assertFalse(self.store.cache)
    def test_blocked(self):
        self.fetch.return_value=ImageResult('upstream_blocked',retry_after=3600);self.assertEqual(self.get()[0],404);self.assertTrue(self.store.blocked);self.assertEqual(self.get()[0],503);self.fetch.assert_called_once()
    def test_meta_error(self):
        self.meta.side_effect=ValueError('fixture');self.assertEqual(self.get()[0],503);self.assertTrue(self.store.blocked);self.assertEqual(self.get()[0],503);self.meta.assert_called_once();self.fetch.assert_not_called()
    def test_limits(self):
        self.store.attempts=m.MAX_ATTEMPTS;self.assertEqual(self.get()[0],503);self.store.attempts=0;self.store.next_fetch=11;self.assertEqual(self.get()[0],429);self.store.lock.acquire()
        try:self.assertEqual(self.get()[0],429)
        finally:self.store.lock.release()
        self.meta.assert_not_called()
    def test_bad_bytes(self):
        self.fetch.return_value=ImageResult('verified_jpeg',b'x'*(m.MAX_BYTES+1));self.assertEqual(self.get()[0],404);self.assertFalse(self.store.cache)
    def test_env_and_gate(self):
        host='mac.example.ts.net';req=SimpleNamespace(client=SimpleNamespace(host='127.0.0.1'),scope={'headers':[(b'host',host.encode())]})
        flags={m.FLAG:'1',m.HOST:host,m.DEADLINE:str(time.monotonic_ns()+30*10**9),m.demo.FLAG:'0',m.auth.FLAG:'0',m.reviewed.FLAG:'0','FOOD_PRODUCT_IMAGES_ENABLED':'0','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'0','FOOD_MOBILE_ANALYTICS_ENABLED':'0'}
        with patch.dict(os.environ,flags,clear=True):
            self.assertEqual(m.status(req).status_code,200);self.assertEqual(m.image('bad',1,req).status_code,404)
            env=launcher.demo_env();self.assertEqual(env[m.FLAG],'0');self.assertNotIn(m.HOST,env);self.assertNotIn(m.DEADLINE,env)
            req.client.host='100.1.1.1';self.assertEqual(m.status(req).status_code,403);req.client.host='127.0.0.1';os.environ[m.DEADLINE]='1';self.assertEqual(m.status(req).status_code,503)
