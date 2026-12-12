"""P2.5g.4a launcher readiness regression; no live connections."""
import copy
import os
import unittest
from unittest.mock import patch
from . import phone_demo as demo

class CatalogueReadinessTests(unittest.TestCase):
    def setUp(self):
        self.categories={'status':'ok','schema_version':1,'count_basis':'snapshot_before_live_filters',
            'items':[{'display_order':i,'display_name':f'Category {i}', 'namespace':'off_food_group',
                      'category_hash':f'{i:064x}','category_value':f'en:category-{i}',
                      'snapshot_product_count':i} for i in range(1,9)]}
        self.details={'status':'found','schema_version':1,'gtin14':'05607047021262','record_id':27,
                      'off_metadata':{},'usda_metadata':{},'has_image_candidate':True}

    def check(self, categories=None, details=None):
        with patch.object(demo,'fetch',side_effect=[self.categories if categories is None else categories,
                                                  self.details if details is None else details]) as f:
            result=demo.catalogue_features_ready('https://mac.example.ts.net')
            self.assertEqual([c.args for c in f.call_args_list],[
                ('https://mac.example.ts.net','/browse/categories'),
                ('https://mac.example.ts.net','/products/05607047021262/extended')])
            return result

    def test_success(self):
        self.assertTrue(self.check())

    def test_disabled_or_missing_categories(self):
        for value in ({'status':'category_browse_disabled'},dict(self.categories,items=[]),dict(self.categories,schema_version=True)):
            with self.subTest(value=value),self.assertRaises(demo.DemoError):self.check(categories=value)

    def test_bad_category_identity(self):
        for field,value in [('category_hash','bad'),('display_order',2),('snapshot_product_count',True),('namespace','off_category')]:
            rows=copy.deepcopy(self.categories);rows['items'][0][field]=value
            with self.subTest(field=field),self.assertRaises(demo.DemoError):self.check(categories=rows)
        rows=copy.deepcopy(self.categories);rows['items'][0]['category_hash']=rows['items'][1]['category_hash']
        with self.assertRaises(demo.DemoError):self.check(categories=rows)

    def test_bad_extended_details(self):
        for field,value in [('status','extended_details_disabled'),('gtin14','wrong'),('record_id',28),('off_metadata',None),('has_image_candidate',False)]:
            with self.subTest(field=field),self.assertRaises(demo.DemoError):self.check(details=dict(self.details,**{field:value}))

    def test_normal_and_fixture_env(self):
        overrides={'FOOD_CATEGORY_BROWSE_ENABLED':'0','FOOD_EXTENDED_DETAILS_ENABLED':'0',
                   'FOOD_MOBILE_ANALYTICS_ENABLED':'1','FOOD_PRODUCT_IMAGES_ENABLED':'1','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'1'}
        with patch.dict(os.environ,overrides,clear=False):
            for args in ((),('mac.example.ts.net','a'*64)):
                env=demo.demo_env(*args)
                self.assertEqual(env['FOOD_CATEGORY_BROWSE_ENABLED'],'1')
                self.assertEqual(env['FOOD_EXTENDED_DETAILS_ENABLED'],'1')
                for name in ('FOOD_MOBILE_ANALYTICS_ENABLED','FOOD_PRODUCT_IMAGES_ENABLED','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED'):
                    self.assertEqual(env[name],'0')
            self.assertEqual(os.environ['FOOD_CATEGORY_BROWSE_ENABLED'],'0')
