"""Offline contract tests. Fixtures are test-only, never live telemetry."""
import unittest
from uuid import UUID
from .mobile_event_schema import (FIELDS, LOOKUP, PREDICT, make_mobile_event,
                                  validate_mobile_event)

GTIN = '00000105000011'  # known valid GTIN from the V1 synthetic fixtures


class MobileEventSchemaTests(unittest.TestCase):
    def setUp(self):
        self.scan = make_mobile_event('barcode_scan', 'found', gtin14=GTIN, recorded_nova=1)
        self.pred = make_mobile_event('nova_prediction', 'predicted', input_source='manual', predicted_nova=4)

    def assert_rejected(self, sample, changes):
        for change in changes:
            with self.subTest(fields=tuple(change)):
                with self.assertRaises(ValueError):
                    validate_mobile_event(dict(sample, **change))

    def test_all_lookup_statuses(self):
        for status in LOOKUP:
            with self.subTest(status=status):
                event = make_mobile_event('barcode_scan', status,
                    gtin14=GTIN if status == 'found' else None)
                self.assertEqual(set(event), FIELDS)
                self.assertEqual(event['schema_version'], 2)
                self.assertEqual(event['origin'], 'mobile_serving')
                self.assertIs(validate_mobile_event(event), event)

    def test_all_prediction_statuses_and_sources(self):
        for status in PREDICT:
            for source in ('manual', 'ocr'):
                with self.subTest(status=status, source=source):
                    event = make_mobile_event('nova_prediction', status, input_source=source,
                        predicted_nova=2 if status == 'predicted' else None)
                    self.assertIs(validate_mobile_event(event), event)

    def test_server_generated_metadata(self):
        events = [make_mobile_event('barcode_scan', 'not_found') for _ in range(30)]
        self.assertEqual(len({event['event_id'] for event in events}), 30)
        for event in events:
            self.assertEqual(UUID(event['event_id']).version, 4)
            self.assertTrue(event['event_time'].endswith('Z'))

    def test_version_origin_and_types(self):
        self.assert_rejected(self.scan, [dict(schema_version=1), dict(schema_version=True),
            dict(origin='synthetic'), dict(origin='mobile'), dict(origin=None),
            dict(event_id='bad'), dict(event_id='12345678-ABCD-4ABC-8ABC-123456789ABC'),
            dict(event_time='2026-01-01'), dict(event_time='2026-01-01T00:00:00Z'),
            dict(event_time='2026-01-01T00:00:00.000+00:00'),
            dict(event_type=[]), dict(status=[]), dict(status='unknown')])

    def test_unknown_and_missing_fields(self):
        self.assert_rejected(self.scan, [dict(user_id='test'), dict(device_id='test'),
            dict(session_id='test'), dict(ingredient_text='example'), dict(photo='example'),
            dict(location='example'), dict(email='example'), dict(raw_barcode='example')])
        for field in FIELDS:
            with self.subTest(field=field):
                event = dict(self.scan)
                del event[field]
                with self.assertRaises(ValueError):
                    validate_mobile_event(event)
        for event in (None, [], 'event'):
            with self.assertRaises(ValueError):
                validate_mobile_event(event)

    def test_lookup_constraints(self):
        self.assert_rejected(self.scan, [dict(gtin14=None), dict(gtin14='00000105000012'),
            dict(gtin14='00000000000000'), dict(recorded_nova=True), dict(recorded_nova=5),
            dict(predicted_nova=1), dict(input_source='ocr'), dict(status='not_found')])
        for status in LOOKUP - {'found'}:
            failed = make_mobile_event('barcode_scan', status)
            self.assert_rejected(failed, [dict(gtin14=GTIN), dict(recorded_nova=1)])

    def test_prediction_constraints(self):
        self.assert_rejected(self.pred, [dict(predicted_nova=None), dict(predicted_nova=0),
            dict(predicted_nova=True), dict(input_source=None), dict(input_source='unknown'),
            dict(input_source=[]), dict(gtin14=GTIN), dict(recorded_nova=1),
            dict(status='needs_review')])
        self.assert_rejected(make_mobile_event('nova_prediction', 'needs_review', input_source='ocr'),
                             [dict(predicted_nova=1)])

    def test_v1_shaped_event_rejected(self):
        with self.assertRaises(ValueError):
            validate_mobile_event(dict(self.scan, schema_version=1, origin='synthetic'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
