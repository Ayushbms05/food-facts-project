"""Bounded, best-effort V2 delivery; no collection or HTTP endpoint here.
Only enqueue server-generated events after serving-layer permission checks.
"""
import json
import logging
from queue import Queue, Empty, Full
from threading import Event, Lock, Thread
from .mobile_event_schema import validate_mobile_event

TOPIC = 'food-mobile-serving-v2'
BOOTSTRAP = '127.0.0.1:9092'
CAPACITY = 128
log = logging.getLogger(__name__)


class MobileEventPublisher:
    def __init__(self, factory=None, capacity=CAPACITY):
        if type(capacity) is not int or not 1 <= capacity <= CAPACITY:
            raise ValueError('Invalid queue capacity')
        self._factory = factory
        self._queue = Queue(maxsize=capacity)
        self._lock = Lock()
        self._stop = Event()
        self._thread = None
        self._counts = dict(queued=0, acknowledged=0, unconfirmed=0,
                            dropped_full=0, rejected_invalid=0,
                            rejected_inactive=0, dropped_shutdown=0)

    def _add(self, name):
        with self._lock:
            self._counts[name] += 1

    def start(self):
        """Explicit lifecycle; no connection/import at module load."""
        with self._lock:
            if self._stop.is_set():
                raise RuntimeError('Publisher cannot restart after close')
            if self._thread is None:
                self._thread = Thread(target=self._run, name='mobile-event-publisher', daemon=True)
                self._thread.start()

    def submit(self, event):
        """True means queued locally, NOT delivered. No network wait."""
        try:
            value = dict(event) if isinstance(event, dict) else event
            validate_mobile_event(value)
            payload = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
            key = value['event_id'].encode('ascii')
        except (ValueError, TypeError, AttributeError):
            self._add('rejected_invalid')
            return False
        with self._lock:
            if self._thread is None or self._stop.is_set() or not self._thread.is_alive():
                self._counts['rejected_inactive'] += 1
                return False
            try:
                self._queue.put_nowait((key, payload))
            except Full:
                self._counts['dropped_full'] += 1
                return False
            self._counts['queued'] += 1
            return True

    def stats(self):
        with self._lock:
            return dict(self._counts, pending=self._queue.qsize())

    def _new_producer(self):
        factory = self._factory
        if factory is None:
            from confluent_kafka import Producer
            factory = Producer
        return factory({'bootstrap.servers': BOOTSTRAP, 'enable.idempotence': True,
                        'acks': 'all', 'allow.auto.create.topics': False,
                        'message.timeout.ms': 3000, 'socket.timeout.ms': 3000,
                        'queue.buffering.max.messages': CAPACITY,
                        'log_level': 0})

    @staticmethod
    def _deliver(producer, key, payload):
        result = []
        def ack(error, message):
            result.append(error is None and message is not None and
                          message.topic() == TOPIC and message.partition() >= 0 and message.offset() >= 0)
        producer.produce(TOPIC, key=key, value=payload, on_delivery=ack)
        remaining = producer.flush(4)
        return remaining == 0 and result == [True]

    def _run(self):
        producer = None
        while not self._stop.is_set():
            try:
                key, payload = self._queue.get(timeout=0.1)
            except Empty:
                continue
            try:
                if self._stop.is_set():
                    self._add('dropped_shutdown')
                    continue
                if producer is None:
                    producer = self._new_producer()
                if self._deliver(producer, key, payload):
                    self._add('acknowledged')
                else:
                    self._add('unconfirmed')
            except Exception as exc:
                # Never log event contents or exception messages.
                log.warning('Mobile event delivery unconfirmed: %s', type(exc).__name__)
                self._add('unconfirmed')
            finally:
                self._queue.task_done()
        # Closing deliberately does not flush pending local items or retry.

    def close(self, timeout=5.0):
        """Stop accepting, discard queued work, join the in-flight worker.
        False indicates the worker has not exited; delivery remains uncertain.
        """
        with self._lock:
            self._stop.set()
            thread = self._thread
            while True:
                try:
                    self._queue.get_nowait()
                except Empty:
                    break
                self._counts['dropped_shutdown'] += 1
                self._queue.task_done()
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()
