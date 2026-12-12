import copy
import unittest
from .image_attribution_audit import verify, unique, number
from .prepare_p25d1_image_candidates import url


class AttributionTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(record_id=1,gtin14='03168930010883',off_code='3168930010883',image_key='front_fr',image_id=1,revision=4,width_400=283,height_400=400,candidate_url=url('3168930010883','front_fr',4))
        self.doc={'status':1,'code':self.row['off_code'],'product':{'code':self.row['off_code'],'images':{'1':{'uploader':'synthetic-credit'},'front_fr':{'imgid':'1','rev':'4','sizes':{'400':{'w':283,'h':400}}}}}}

    def test_match(self):
        r=verify(self.row,self.doc)
        self.assertTrue(r['uploader_credit_present'])
        self.assertFalse(r['legal_approval'])
        self.assertNotIn('synthetic-credit',str(r))

    def test_source_code(self):
        self.doc['product']['code']='0000000000000'
        with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_revision(self):
        self.doc['product']['images']['front_fr']['rev']=5
        with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_image_id(self):
        self.doc['product']['images']['front_fr']['imgid']=2
        with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_dimensions(self):
        self.doc['product']['images']['front_fr']['sizes']['400']['w']=282
        with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_missing_credit(self):
        for credit in (None,'','  ','line\nbreak','x'*257):
            with self.subTest(credit=credit):
                self.doc['product']['images']['1']['uploader']=credit
                with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_missing_raw_or_selected(self):
        for key in ('1','front_fr'):
            doc=copy.deepcopy(self.doc); del doc['product']['images'][key]
            with self.assertRaises(ValueError): verify(self.row,doc)

    def test_url(self):
        self.row['candidate_url']='https://example.invalid/image.jpg'
        with self.assertRaises(ValueError): verify(self.row,self.doc)

    def test_numeric_and_duplicate(self):
        for value in (True,0,-1,'01','1\n',1.0):
            with self.assertRaises(ValueError): number(value)
        with self.assertRaises(ValueError): unique([('a',1),('a',2)])
