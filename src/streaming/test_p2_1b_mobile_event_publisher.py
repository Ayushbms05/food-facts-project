"""Offline fake-producer tests; no Kafka traffic is generated."""
import json
import time
import unittest
from threading import Event
from .mobile_event_schema import make_mobile_event
from .mobile_event_publisher import MobileEventPublisher, TOPIC

class Message:
    def topic(self): return TOPIC
    def partition(self): return 0
    def offset(self): return 3

class Fake:
    def __init__(self, mode='ok'):
        self.mode = mode
        self.calls = []
        self.entered = Event()
        self.release = Event()
    def produce(self, topic, **kwargs):
        self.calls.append((topic, kwargs))
        if self.mode == 'raise': raise RuntimeError('private details')
    def flush(self, timeout):
        self.entered.set()
        if self.mode == 'block':
            if not self.release.wait(3): raise RuntimeError('test timeout')
        if self.mode == 'timeout': return 1
        self.calls[-1][1]['on_delivery']('error' if self.mode == 'error' else None, Message())
        return 0

class Tests(unittest.TestCase):
    def setUp(self):
        self.event = make_mobile_event('barcode_scan', 'found', gtin14='00000105000011', recorded_nova=1)
    def make(self, fake, capacity=128):
        p = MobileEventPublisher(lambda config: fake, capacity)
        self.addCleanup(p.close)
        self.addCleanup(fake.release.set)
        return p
    def wait_count(self, p, key, count=1):
        until = time.monotonic() + 3
        while time.monotonic() < until:
            if p.stats()[key] == count: return
            time.sleep(.01)
        self.fail(f'{key}: {p.stats()}')
    def test_inactive_and_closed(self):
        f = Fake(); p = self.make(f)
        self.assertFalse(p.submit(self.event)); self.assertEqual(f.calls, [])
        p.start(); self.assertTrue(p.close()); self.assertFalse(p.submit(self.event))
        with self.assertRaises(RuntimeError): p.start()
    def test_success_and_serialization(self):
        f = Fake(); p = self.make(f); p.start(); p.start()
        self.assertTrue(p.submit(self.event)); self.wait_count(p, 'acknowledged')
        topic, args = f.calls[0]
        self.assertEqual(topic, TOPIC); self.assertEqual(args['key'], self.event['event_id'].encode())
        self.assertEqual(json.loads(args['value']), self.event)
    def test_invalid_rejected(self):
        f = Fake(); p = self.make(f); p.start()
        for event in (None, dict(self.event, origin='synthetic'), dict(self.event, ingredient_text='private')):
            self.assertFalse(p.submit(event))
        self.assertEqual(p.stats()['rejected_invalid'], 3); self.assertEqual(f.calls, [])
    def test_delivery_error(self):
        f = Fake('error'); p = self.make(f); p.start(); self.assertTrue(p.submit(self.event))
        self.wait_count(p, 'unconfirmed'); self.assertEqual(p.stats()['acknowledged'], 0)
    def test_flush_timeout(self):
        f = Fake('timeout'); p = self.make(f); p.start(); self.assertTrue(p.submit(self.event))
        self.wait_count(p, 'unconfirmed'); self.assertEqual(len(f.calls), 1)
    def test_produce_failure_and_recovery(self):
        f = Fake('raise'); p = self.make(f); p.start(); self.assertTrue(p.submit(self.event))
        self.wait_count(p, 'unconfirmed'); f.mode = 'ok'
        self.assertTrue(p.submit(make_mobile_event('barcode_scan', 'not_found')))
        self.wait_count(p, 'acknowledged'); self.assertEqual(len(f.calls), 2)
    def test_factory_failure_and_recovery(self):
        f = Fake(); configs = []
        def factory(config):
            configs.append(config)
            if len(configs) == 1: raise ImportError('private details')
            return f
        p = MobileEventPublisher(factory); self.addCleanup(p.close); p.start()
        self.assertTrue(p.submit(self.event)); self.wait_count(p, 'unconfirmed')
        self.assertTrue(p.submit(make_mobile_event('barcode_scan', 'not_found'))); self.wait_count(p, 'acknowledged')
        self.assertFalse(configs[-1]['allow.auto.create.topics']); self.assertTrue(configs[-1]['enable.idempotence'])
    def test_full_queue_is_nonblocking_and_copy_isolated(self):
        f = Fake('block'); p = self.make(f, 1); p.start(); self.assertTrue(p.submit(self.event))
        self.assertTrue(f.entered.wait(2))
        second = make_mobile_event('barcode_scan', 'not_found'); original = dict(second)
        self.assertTrue(p.submit(second)); second['status'] = 'invalid_barcode'
        self.assertFalse(p.submit(self.event)); self.assertEqual(p.stats()['dropped_full'], 1)
        f.release.set(); self.wait_count(p, 'acknowledged', 2)
        self.assertEqual(json.loads(f.calls[1][1]['value']), original)
    def test_shutdown_discards_queue(self):
        f = Fake('block'); p = self.make(f, 1); p.start(); self.assertTrue(p.submit(self.event))
        self.assertTrue(f.entered.wait(2)); self.assertTrue(p.submit(self.event))
        self.assertFalse(p.close(.01)); self.assertEqual(p.stats()['dropped_shutdown'], 1)
        self.assertFalse(p.submit(self.event)); f.release.set(); self.assertTrue(p.close())
        self.assertEqual(len(f.calls), 1)

if __name__ == '__main__': unittest.main(verbosity=2)
