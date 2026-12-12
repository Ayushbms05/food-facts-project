"""Offline fixtures only: no network or database access."""
import json
import os
import sys
import time
import unittest
import urllib.error
from email.message import Message
from unittest.mock import patch
from . import image_transport as tr
from .product_image_cache import ImageCache, ImageResult, retry_delay, retrieve
from . import test_p25d3_image_cache as fixtures
from .test_p25d3_image_cache import Fake


def row(n=1):
    return fixtures.Tests().row(n)


class TransportTests(unittest.TestCase):
    def test_retry_seconds_and_date(self):
        h=Message(); h['Retry-After']='900'; self.assertEqual(retry_delay(h,now=0),900)
        h=Message(); h['Retry-After']='Thu, 01 Jan 1970 00:15:00 GMT'
        self.assertEqual(retry_delay(h,now=0),900)
        self.assertEqual(retry_delay(h,now=901),0)
        self.assertEqual(retry_delay(h,now=0.1),900)

    def test_retry_invalid_duplicate_and_large(self):
        for val in ('-1','1.5','bad','９０','Wed, 99 Jan 1970 00:15:00 GMT'):
            self.assertEqual(retry_delay({'Retry-After':val},now=0),0)
        h=Message(); h['Retry-After']='200'; h['Retry-After']='900'
        self.assertEqual(retry_delay(h),900)
        self.assertEqual(retry_delay({'Retry-After':'9'*100}),-1)

    def test_http_error_retry_mapping(self):
        class Limited:
            def open(self,req,timeout):
                raise urllib.error.HTTPError(req.full_url,429,'fixture',{'Retry-After':'900'},None)
        self.assertEqual(retrieve(row(),Limited()),ImageResult('upstream_blocked',retry_after=900))

    def test_cooldown_and_no_retry(self):
        now=[0]; calls=[]
        def fetch(r):
            calls.append(r); return ImageResult('upstream_blocked',retry_after=900)
        cache=ImageCache(None,clock=lambda:now[0],fetcher=fetch)
        self.assertEqual(cache.get(row()).status,'upstream_blocked')
        now[0]=899; self.assertEqual(cache.get(row(2)).status,'cooldown'); self.assertEqual(len(calls),1)
        now[0]=900; self.assertEqual(cache.get(row(2)).status,'upstream_blocked'); self.assertEqual(len(calls),2)

    def test_minimum_and_indefinite_cooldown(self):
        for delay,until in ((1,299),(-1,10**15)):
            now=[0]; cache=ImageCache(None,clock=lambda:now[0],fetcher=lambda r:ImageResult('upstream_blocked',retry_after=delay))
            cache.get(row()); now[0]=until; self.assertEqual(cache.get(row(2)).status,'cooldown')

    def test_timeout_and_worker_failure_cooldown(self):
        for status in ('transport_timeout','transport_error'):
            now=[0]; cache=ImageCache(None,clock=lambda:now[0],fetcher=lambda r:ImageResult(status))
            self.assertEqual(cache.get(row()).status,status)
            now[0]=299; self.assertEqual(cache.get(row(2)).status,'cooldown')
            self.assertEqual(cache.usage(),(0,0))

    def test_worker_round_trip(self):
        f=Fake(); raw=tr.worker(json.dumps(row()).encode(),lambda:f)
        self.assertEqual(tr.decode(raw,row()),ImageResult('verified_jpeg',f.body)); self.assertEqual(f.calls,1)
        raw=tr.worker(json.dumps(dict(row(),candidate_url='https://invalid.example/a.jpg')).encode(),lambda:f)
        self.assertEqual(tr.decode(raw,row()).status,'transport_error'); self.assertEqual(f.calls,1)

    def test_bad_worker_messages(self):
        for raw in (b'garbage', b'{}', b'x'*(tr.MAX_OUTPUT+1),
                    tr.encode(ImageResult('verified_jpeg',b'bad')),
                    tr.encode(ImageResult('not_found',b'bad')),
                    tr.encode(ImageResult('upstream_blocked',retry_after=-2)),
                    tr.encode(ImageResult('not_found',retry_after=900))):
            self.assertEqual(tr.decode(raw,row()).status,'transport_error')

    def test_parent_result(self):
        f=Fake()
        with patch.object(tr,'run_child',return_value=('ok',tr.encode(ImageResult('verified_jpeg',f.body)))) as run:
            self.assertEqual(tr.bounded_fetch(row()).body,f.body)
            self.assertEqual(set(json.loads(run.call_args.args[0])),set(tr.FIELDS))
        with patch.object(tr,'run_child',return_value=('transport_timeout',b'')):
            self.assertEqual(tr.bounded_fetch(row()).status,'transport_timeout')

    def test_real_child_timeout_and_failure(self):
        start=time.monotonic()
        status,_=tr.run_child(b'',timeout=0.15,command=[sys.executable,'-c','import time; time.sleep(10)'])
        self.assertEqual(status,'transport_timeout'); self.assertLess(time.monotonic()-start,5)
        self.assertEqual(tr.run_child(b'',command=[sys.executable,'-c','raise SystemExit(3)'])[0],'transport_error')

    def test_actual_worker_invalid_input_no_network(self):
        status,raw=tr.run_child(b'{}'); self.assertEqual(status,'ok')
        self.assertEqual(tr.decode(raw,row()).status,'transport_error')

    def test_child_environment_isolated(self):
        with patch.dict(os.environ,{'FOOD_LOCAL_IMAGE_TEST_TOKEN':'fixture','HTTPS_PROXY':'http://invalid.example'}):
            status,raw=tr.run_child(b'',command=[sys.executable,'-c','import os; print(int(any(k in os.environ for k in ("FOOD_LOCAL_IMAGE_TEST_TOKEN","HTTPS_PROXY"))))'])
        self.assertEqual((status,raw.strip()),('ok',b'0'))

if __name__=='__main__': unittest.main()
