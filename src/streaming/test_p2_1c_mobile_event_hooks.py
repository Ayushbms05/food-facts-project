"""Offline tests; no real consent, database, model or Kafka activity."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from .mobile_event_hooks import (PilotAnalytics, start_pilot, stop_pilot, observe,
                                 lookup_event, prediction_event, OPT_IN, TOKEN)
from .mobile_event_schema import FIELDS, LOOKUP, PREDICT

SECRET = 'a'*64
GTIN = '00000105000011'
class Headers:
    def __init__(self, values): self.values = values
    def getlist(self, key): return self.values.get(key, [])

def request(pilot, headers=None):
    return NS(app=NS(state=NS(mobile_analytics=pilot)), headers=Headers(headers if headers is not None else {OPT_IN:['opt-in'],TOKEN:[SECRET]}))

def found():
    return dict(status='found', gtin14=GTIN, matching_rows=1,
                product=dict(gtin14=GTIN, recorded_nova=1, ingredients_raw='not telemetry'))

def predicted():
    return dict(status='predicted', input_source='manual', predicted_nova=4,
                prediction_mode='original', model='distilbert_food_nova', confidence=99)

class Tests(unittest.TestCase):
    def setUp(self):
        self.publisher = Mock(); self.pilot = PilotAnalytics(SECRET, self.publisher)
    def test_default_disabled_and_bad_config(self):
        f=Mock()
        for env in ({}, {'FOOD_MOBILE_PILOT_TOKEN':SECRET}, {'FOOD_MOBILE_ANALYTICS_ENABLED':'1'},
                    {'FOOD_MOBILE_ANALYTICS_ENABLED':'1','FOOD_MOBILE_PILOT_TOKEN':'bad'}):
            self.assertIsNone(start_pilot(env,f))
        f.assert_not_called()
    def test_lifecycle(self):
        f=Mock(return_value=self.publisher)
        p=start_pilot({'FOOD_MOBILE_ANALYTICS_ENABLED':'1','FOOD_MOBILE_PILOT_TOKEN':SECRET},f)
        self.publisher.start.assert_called_once(); stop_pilot(p); self.publisher.close.assert_called_once()
    def test_start_failure_isolated(self):
        self.publisher.start.side_effect=RuntimeError('private')
        self.assertIsNone(start_pilot({'FOOD_MOBILE_ANALYTICS_ENABLED':'1','FOOD_MOBILE_PILOT_TOKEN':SECRET},Mock(return_value=self.publisher)))
        self.publisher.close.assert_called_once()
    def test_permission(self):
        for headers in ({}, {OPT_IN:['opt-in']}, {TOKEN:[SECRET]}, {OPT_IN:['off'],TOKEN:[SECRET]},
                        {OPT_IN:['opt-in'],TOKEN:['b'*64]}, {OPT_IN:['opt-in','opt-in'],TOKEN:[SECRET]},
                        {OPT_IN:['opt-in'],TOKEN:[SECRET,SECRET]}, {OPT_IN:['opt-in'],TOKEN:['é'*64]}):
            observe(request(self.pilot,headers),'lookup',found())
        observe(request(None),'lookup',found()); self.publisher.submit.assert_not_called()
        observe(request(self.pilot),'lookup',found()); self.publisher.submit.assert_called_once()
    def test_lookup_outcomes(self):
        e=lookup_event(found()); self.assertEqual(set(e),FIELDS); self.assertEqual(e['gtin14'],GTIN)
        for status in LOOKUP-{'found'}:
            e=lookup_event(dict(status=status,gtin14=GTIN,recorded_nova=1)); self.assertIsNone(e['gtin14']); self.assertIsNone(e['recorded_nova'])
        self.assertIsNone(lookup_event({'status':'catalogue_inconsistent'}))
        self.assertIsNone(lookup_event(dict(found(),matching_rows=2)))
    def test_prediction_outcomes(self):
        e=prediction_event(predicted(),'manual'); self.assertEqual(set(e),FIELDS); self.assertEqual(e['predicted_nova'],4)
        self.assertIsNone(prediction_event(predicted(),'ocr'))
        for status in PREDICT-{'predicted'}:
            for source in ('manual','ocr'):
                e=prediction_event(dict(status=status,predicted_nova=4),source); self.assertIsNone(e['predicted_nova'])
        self.assertIsNone(prediction_event({'status':'invalid_request'},'manual'))
    def test_response_status_and_privacy(self):
        import json
        req=request(self.pilot)
        for code, status in ((400,'needs_review'),(400,'invalid_ingredients'),(503,'model_unavailable')):
            observe(req,'prediction',NS(status_code=code,body=json.dumps(dict(status=status,message='private')).encode()),'ocr')
        self.assertEqual(self.publisher.submit.call_count,3)
        for call in self.publisher.submit.call_args_list: self.assertEqual(set(call.args[0]),FIELDS)
        observe(req,'prediction',NS(status_code=503,body=b'{"status":"needs_review"}'),'ocr')
        self.assertEqual(self.publisher.submit.call_count,3)
    def test_publisher_and_schema_failure_isolated(self):
        self.publisher.submit.side_effect=RuntimeError('private')
        observe(request(self.pilot),'lookup',found())
        observe(request(self.pilot),'lookup',dict(found(),gtin14='bad'))
        stop_pilot(None)

if __name__ == '__main__': unittest.main(verbosity=2)
