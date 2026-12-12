import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from . import image_local_review as review
from .product_image_cache import ImageResult

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(review.EXPECTED,serving_projection_sha256='a'*64)
        self.doc={'status':1,'product':{'code':self.row['off_code'],'images':{'7':{'uploader':'synthetic <credit> & name'},'front_pt':{'imgid':7,'rev':29,'sizes':{'400':{'w':152,'h':400}}}}}}
        out=io.BytesIO(); Image.new('RGB',(152,400)).save(out,format='JPEG'); self.body=out.getvalue()
        self.fetch=Mock(return_value=ImageResult('verified_jpeg',self.body))
        self.lookup=Mock(return_value=self.row)
    def run_review(self): return review.prepare(self.row,self.doc,fetch=self.fetch,lookup=self.lookup)
    def test_success_and_credit_escaping(self):
        evidence,page=self.run_review(); self.fetch.assert_called_once(); self.lookup.assert_called_once_with(review.GTIN)
        self.assertEqual(evidence['status'],'local_jpeg_verified_review_required'); self.assertFalse(evidence['legal_approval']); self.assertNotIn('synthetic',str(evidence))
        self.assertIn('synthetic &lt;credit&gt; &amp; name',page); self.assertIn('data:image/jpeg;base64,',page); self.assertIn('CC BY-SA 3.0',page)
    def test_stale_candidate_no_fetch(self):
        self.row['revision']=30
        with self.assertRaises(ValueError): self.run_review()
        self.fetch.assert_not_called()
    def test_missing_credit_no_fetch(self):
        del self.doc['product']['images']['7']['uploader']
        with self.assertRaises(ValueError): self.run_review()
        self.fetch.assert_not_called()
    def test_bad_metadata_no_fetch(self):
        self.doc['product']['images']['front_pt']['rev']=31
        with self.assertRaises(ValueError): self.run_review()
        self.fetch.assert_not_called()
    def test_invalid_bytes(self):
        self.fetch.return_value=ImageResult('verified_jpeg',b'not jpeg')
        with self.assertRaises(ValueError): self.run_review()
        self.lookup.assert_not_called()
    def test_identity_changed_after_fetch(self):
        self.lookup.return_value=dict(self.row,serving_projection_sha256='b'*64)
        with self.assertRaises(ValueError): self.run_review()
        self.fetch.assert_called_once()
    def test_blocked_no_retry(self):
        self.fetch.return_value=ImageResult('upstream_blocked',retry_after=900)
        evidence,page=self.run_review(); self.assertIsNone(page); self.assertEqual(evidence['retry_after_seconds'],900); self.fetch.assert_called_once(); self.lookup.assert_not_called()
    def test_timeout_no_retry(self):
        self.fetch.return_value=ImageResult('transport_timeout')
        evidence,page=self.run_review(); self.assertIsNone(page); self.assertEqual(evidence['status'],'transport_timeout'); self.fetch.assert_called_once()
    def test_private_output_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            review.write_review(d,'test'); p=Path(d)/'review.html'; self.assertEqual(p.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError): review.write_review(d,'replacement')
            self.assertEqual(p.read_text(),'test')
    def test_public_output_denied(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d,0o755)
            with self.assertRaises(ValueError): review.write_review(d,'test')
            self.assertFalse((Path(d)/'review.html').exists())
