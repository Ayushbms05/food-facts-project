"""Offline synthetic tests; no real catalogue data or network."""
import io
import unittest
import urllib.error
from email.message import Message
from PIL import Image
from src.integration import prepare_p25d2_image_probe as d2
from src.integration.product_image_cache import ImageCache

class Fake:
    def __init__(self):
        b=io.BytesIO(); Image.new('RGB',(20,30)).save(b,format='JPEG'); self.body=b.getvalue()
        self.calls=0; self.code=200; self.callback=None; self.ctype='image/jpeg'
    def open(self,req,timeout):
        self.calls+=1
        if self.callback: self.callback()
        if self.code!=200: raise urllib.error.HTTPError(req.full_url,self.code,'fixture',{},None)
        response=io.BytesIO(self.body); response.status=200; response.headers=Message()
        response.headers['Content-Type']=self.ctype; response.headers['Content-Length']=str(len(self.body))
        response.geturl=lambda:req.full_url
        return response

class Tests(unittest.TestCase):
    def setUp(self):
        self.t=0; self.f=Fake(); self.cache=ImageCache(self.f,clock=lambda:self.t,max_entries=2)
    def row(self,n=1,rev=4):
        code='3168930010883'
        return dict(record_id=n,gtin14='0'+code,off_code=code,serving_projection_sha256='a'*64,image_key='front_fr',image_id=2,revision=rev,width_400=20,height_400=30,candidate_url=d2.d1.url(code,'front_fr',rev))
    def test_hit(self):
        self.assertEqual(self.cache.get(self.row()).status,'verified_jpeg')
        self.assertEqual(self.cache.get(self.row()).status,'cache_hit'); self.assertEqual(self.f.calls,1)
    def test_revision_and_spacing(self):
        self.cache.get(self.row()); self.assertEqual(self.cache.get(self.row(rev=5)).status,'throttled')
        self.t=2; self.assertEqual(self.cache.get(self.row(rev=5)).status,'verified_jpeg')
    def test_image_id_identity(self):
        self.cache.get(self.row()); row=dict(self.row(),image_id=3)
        self.assertEqual(self.cache.get(row).status,'throttled')
        self.t=2; self.assertEqual(self.cache.get(row).status,'verified_jpeg')
        self.assertEqual(self.f.calls,2)
    def test_invalid_image_id(self):
        for bad in (None,0,-1,True,'2'):
            with self.assertRaises(RuntimeError): self.cache.get(dict(self.row(),image_id=bad))
        row=self.row(); del row['image_id']
        with self.assertRaises(RuntimeError): self.cache.get(row)
        self.assertEqual(self.f.calls,0)
    def test_lru(self):
        self.cache.get(self.row(1)); self.t=2; self.cache.get(self.row(2)); self.cache.get(self.row(1))
        self.t=4; self.cache.get(self.row(3)); self.assertEqual(self.cache.usage()[0],2)
        self.t=6; self.assertEqual(self.cache.get(self.row(2)).status,'verified_jpeg')
    def test_byte_bound(self):
        self.cache=ImageCache(self.f,clock=lambda:self.t,max_bytes=len(self.f.body))
        self.cache.get(self.row(1)); self.t=2; self.cache.get(self.row(2)); self.assertEqual(self.cache.usage(),(1,len(self.f.body)))
    def test_expiration(self):
        self.cache.get(self.row()); self.t=3600; self.assertEqual(self.cache.usage(),(0,0)); self.cache.get(self.row()); self.assertEqual(self.f.calls,2)
    def test_negative(self):
        self.f.code=404; self.assertEqual(self.cache.get(self.row()).status,'not_found'); self.t=2
        self.assertEqual(self.cache.get(self.row()).status,'cached_unavailable'); self.t=60; self.f.code=200
        self.assertEqual(self.cache.get(self.row()).status,'verified_jpeg')
    def test_cooldown(self):
        self.f.code=429; self.assertEqual(self.cache.get(self.row()).status,'upstream_blocked'); self.t=299
        self.assertEqual(self.cache.get(self.row(2)).status,'cooldown'); self.assertEqual(self.f.calls,1)
        self.t=300; self.f.code=200; self.assertEqual(self.cache.get(self.row(2)).status,'verified_jpeg')
    def test_busy(self):
        self.f.callback=lambda:self.assertEqual(self.cache.get(self.row()).status,'busy')
        self.cache.get(self.row()); self.assertEqual(self.f.calls,1)
    def test_invalid_url(self):
        self.cache.get(self.row()); row=self.row(); row['candidate_url']='https://example.org/a.jpg'
        with self.assertRaises(RuntimeError): self.cache.get(row)
        self.assertEqual(self.f.calls,1)
    def test_invalid_body(self):
        self.f.body=b'not jpeg'; self.assertIsNone(self.cache.get(self.row()).body); self.assertEqual(self.cache.usage()[1],0)
    def test_bad_content_type(self):
        self.f.ctype='text/html'; self.assertEqual(self.cache.get(self.row()).status,'invalid_response')
    def test_network_error(self):
        def fail(): raise urllib.error.URLError('fixture')
        self.f.callback=fail; self.assertEqual(self.cache.get(self.row()).status,'network_error'); self.t=2
        self.assertEqual(self.cache.get(self.row(2)).status,'cooldown')

if __name__=='__main__': unittest.main()
