"""Offline tests of actual serving handlers; fake pool/model/publisher only."""
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, MagicMock, patch
from starlette.datastructures import Headers
from src.integration import food_api as api
from src.streaming.mobile_event_hooks import PilotAnalytics, OPT_IN, TOKEN
from src.streaming.mobile_event_schema import FIELDS

GTIN='00000105000011'
SECRET='a'*64

class Tests(unittest.TestCase):
    def setUp(self):
        self.publisher=Mock()
        self.pool=MagicMock()
        self.pool.connection.return_value.__enter__=Mock(return_value=Mock())
        self.pool.connection.return_value.__exit__=Mock(return_value=False)
        self.nova=Mock()
        self.state=NS(pool=self.pool,nova=self.nova,mobile_analytics=PilotAnalytics(SECRET,self.publisher))
        self.req=NS(app=NS(state=self.state),headers=Headers({OPT_IN:'opt-in',TOKEN:SECRET}))
        self.found=dict(status='found',gtin14=GTIN,matching_rows=1,
                        product=dict(gtin14=GTIN,recorded_nova=1,ingredients_raw='Milk'))
        self.pred=dict(status='predicted',predicted_nova=1,input_source='manual',
                       prediction_mode='original',model='distilbert_food_nova')
    def check_event(self,kind,status):
        e=self.publisher.submit.call_args.args[0]
        self.assertEqual(set(e),FIELDS); self.assertEqual((e['event_type'],e['status']),(kind,status))
        return e
    def test_lookup_paths(self):
        for code,status in ((200,'found'),(404,'not_found'),(409,'ambiguous'),(400,'invalid_barcode')):
            result=self.found if status=='found' else dict(status=status,gtin14=GTIN if code!=400 else None)
            with patch.object(api,'lookup',return_value=result):
                response=api.product(GTIN if code!=400 else 'bad',self.req)
            self.assertEqual(response.status_code,code); self.assertEqual(json.loads(response.body),result)
            e=self.check_event('barcode_scan',status); self.assertEqual(e['gtin14'],GTIN if code==200 else None)
        self.assertEqual(self.publisher.submit.call_count,4)
    def test_lookup_error_paths(self):
        with patch.object(api,'lookup',side_effect=api.psycopg.Error('private')):
            self.assertEqual(api.product(GTIN,self.req).status_code,503)
        self.check_event('barcode_scan','database_unavailable')
        with patch.object(api,'lookup',side_effect=RuntimeError('private')):
            self.assertEqual(api.product(GTIN,self.req).status_code,500)
        self.assertEqual(self.publisher.submit.call_count,1)
    def test_prediction_paths(self):
        payload=api.PredictionInput(ingredient_text='Milk')
        self.nova.predict.return_value=self.pred
        with patch.object(api,'assess_ingredients',return_value={'decision':'accept'}):
            self.assertEqual(api.predict(payload,self.req),self.pred)
            self.check_event('nova_prediction','predicted')
            self.state.nova=None
            self.assertEqual(api.predict(payload,self.req).status_code,503)
            self.check_event('nova_prediction','model_unavailable')
        for decision,status in (('review','needs_review'),('reject','invalid_ingredients')):
            with patch.object(api,'assess_ingredients',return_value={'decision':decision,'reason':'heading_without_ingredients'}):
                self.assertEqual(api.predict(payload,self.req).status_code,400)
            self.check_event('nova_prediction',status)
        self.assertEqual(self.publisher.submit.call_count,4)
    def test_disabled_and_publisher_failure(self):
        with patch.object(api,'lookup',return_value=self.found):
            self.req.headers=Headers({})
            self.assertEqual(api.product(GTIN,self.req).status_code,200)
            self.publisher.submit.assert_not_called()
            self.req.headers=Headers({OPT_IN:'opt-in',TOKEN:SECRET})
            self.publisher.submit.side_effect=RuntimeError('private')
            self.assertEqual(api.product(GTIN,self.req).status_code,200)
        self.publisher.submit.assert_called_once()
    def test_no_health_event(self):
        self.pool.connection.return_value.__enter__.return_value.execute.return_value.fetchone.return_value=(1,)
        self.assertEqual(api.health(self.req),{'status':'ok','database':'ready'})
        self.publisher.submit.assert_not_called()

if __name__=='__main__': unittest.main(verbosity=2)
