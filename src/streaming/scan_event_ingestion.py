"""Synthetic-only local event ingestion; not a public or trusted telemetry API."""
import json
import logging
import os
import re
from threading import Lock
from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse
from .scan_event_schema import validate_event

BOOTSTRAP = '127.0.0.1:9092'
TOPIC = os.getenv('FOOD_SCAN_TOPIC', 'food-scan-ingest-v1')
if not re.fullmatch(r'food-scan-ingest-[a-z0-9-]{1,60}', TOPIC):
    raise ValueError('Expected isolated food-scan-ingest topic name')
log = logging.getLogger(__name__)
router = APIRouter()


class DeliveryUnavailable(RuntimeError):
    pass


class EventPublisher:
    def __init__(self, factory=None):
        self.factory = factory
        self.producer = None
        self.lock = Lock()

    def publish(self, event):
        if not self.lock.acquire(timeout=1):
            raise DeliveryUnavailable('Publisher busy')
        try:
            if self.producer is None:
                factory = self.factory
                if factory is None:
                    from confluent_kafka import Producer
                    factory = Producer
                self.producer = factory({'bootstrap.servers': BOOTSTRAP,
                    'enable.idempotence': True, 'acks': 'all',
                    'allow.auto.create.topics': False, 'message.timeout.ms': 3000})
            result = []
            def ack(error, message):
                result.append(None if error is not None else
                              (message.partition(), message.offset()))
            self.producer.produce(TOPIC, key=event['event_id'].encode(),
                value=json.dumps(event, sort_keys=True, separators=(',', ':')).encode(),
                on_delivery=ack)
            remaining = self.producer.flush(4)
            if remaining or len(result) != 1 or result[0] is None:
                raise DeliveryUnavailable('Delivery not confirmed')
            partition, offset = result[0]
            if partition < 0 or offset < 0:
                raise DeliveryUnavailable('Invalid delivery coordinates')
            return {'status':'accepted', 'event_id':event['event_id'],
                    'topic':TOPIC, 'partition':partition, 'offset':offset}
        finally:
            self.lock.release()


publisher = EventPublisher()


@router.post('/scan-events', status_code=202, responses={400:{'description':'Invalid event'},
    503:{'description':'Delivery not confirmed'}})
def ingest(event: dict = Body(...)):
    try:
        validate_event(event)
    except (ValueError, TypeError):
        return JSONResponse(status_code=400, content={'status':'invalid_event'})
    try:
        return publisher.publish(event)
    except Exception as exc:
        # No event content in error logs; a timeout is not proof of non-delivery.
        log.warning('Event publication not confirmed: %s', type(exc).__name__)
        return JSONResponse(status_code=503, content={'status':'event_delivery_unconfirmed'})
