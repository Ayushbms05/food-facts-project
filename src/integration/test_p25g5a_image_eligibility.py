import copy
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from PIL import Image
from . import image_eligibility as e
from . import image_local_review as review
from .product_image_cache import ImageResult
from .prepare_p25d1_image_candidates import url

class EligibilityTests(unittest.TestCase):
    def setUp(self):
        # Synthetic second candidate, not a claim about its live image metadata.
        self.row=dict(review.EXPECTED,record_id=43,gtin14='05000169015285',off_code='5000169015285',image_key='front_en',image_id=3,revision=8,width_400=200,height_400=400,serving_projection_sha256='a'*64)
        self.row['candidate_url']=url(self.row['off_code'],self.row['image_key'],self.row['revision'])
        self.gtin=self.row['gtin14']
        self.doc={'status':1,'product':{'code':self.row['off_code'],'images':{'3':{'uploader':'synthetic <credit>'},'front_en':{'imgid':3,'rev':8,'sizes':{'400':{'w':200,'h':400}}}}}}
        out=io.BytesIO();Image.new('RGB',(200,400)).save(out,format='JPEG');self.body=out.getvalue()
        self.fetch=Mock(return_value=ImageResult('verified_jpeg',self.body));self.lookup=Mock(return_value=self.row)
    def run_fetch(self):return e.fetch_review(self.gtin,self.row,self.doc,fetch=self.fetch,lookup=self.lookup)
    def test_second_product_metadata(self):
        result=e.eligible(self.gtin,self.row,self.doc)
        self.assertEqual(result['status'],'eligible_for_local_review');self.assertFalse(result['legal_approval']);self.assertFalse(result['image_serving_enabled']);self.assertEqual(result['upstream_image_requests'],0);self.assertNotIn('synthetic',str(result))
    def test_original_product_supported(self):
        row=dict(review.EXPECTED,serving_projection_sha256='a'*64)
        doc={'status':1,'product':{'code':row['off_code'],'images':{'7':{'uploader':'fixture'},'front_pt':{'imgid':7,'rev':29,'sizes':{'400':{'w':152,'h':400}}}}}}
        self.assertEqual(e.eligible(row['gtin14'],row,doc)['candidate']['record_id'],27)
    def test_wrong_gtin(self):
        self.gtin=review.GTIN
        with self.assertRaises(ValueError):self.run_fetch()
        self.fetch.assert_not_called()
    def test_wrong_revision(self):
        self.doc['product']['images']['front_en']['rev']=9
        with self.assertRaises(ValueError):self.run_fetch()
        self.fetch.assert_not_called()
    def test_missing_credit(self):
        del self.doc['product']['images']['3']['uploader']
        with self.assertRaises(ValueError):self.run_fetch()
        self.fetch.assert_not_called()
    def test_pre_fetch_change(self):
        self.lookup.return_value=dict(self.row,serving_projection_sha256='b'*64)
        with self.assertRaises(ValueError):self.run_fetch()
        self.fetch.assert_not_called()
    def test_post_fetch_change(self):
        self.lookup.side_effect=[self.row,dict(self.row,serving_projection_sha256='b'*64)]
        with self.assertRaises(ValueError):self.run_fetch()
        self.fetch.assert_called_once()
    def test_invalid_jpeg(self):
        self.fetch.return_value=ImageResult('verified_jpeg',b'not jpeg')
        with self.assertRaises(ValueError):self.run_fetch()
    def test_no_retry(self):
        self.fetch.return_value=ImageResult('upstream_blocked',retry_after=900)
        evidence,page=self.run_fetch();self.assertIsNone(page);self.assertEqual(evidence['retry_after_seconds'],900);self.fetch.assert_called_once();self.lookup.assert_called_once()
    def test_success(self):
        evidence,page=self.run_fetch();self.fetch.assert_called_once();self.assertEqual(self.lookup.call_count,2);self.assertEqual(evidence['jpeg_bytes'],len(self.body));self.assertEqual(evidence['upstream_image_requests'],1);self.assertIn('synthetic &lt;credit&gt;',page);self.assertIn('CC BY-SA 3.0',page);self.assertFalse(evidence['legal_approval'])
    def test_output_directory(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(e.check_directory(d),Path(d).resolve());(Path(d)/'review.html').write_text('existing')
            with self.assertRaises(ValueError):e.check_directory(d)
            (Path(d)/'review.html').unlink();os.chmod(d,0o755)
            with self.assertRaises(ValueError):e.check_directory(d)
