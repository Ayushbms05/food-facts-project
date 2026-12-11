"""Restricted opt-in pilot hooks. No client event ingestion or network waits."""
import hmac
import logging
import os
import re
from .mobile_event_schema import make_mobile_event, LOOKUP, PREDICT
from .mobile_event_publisher import MobileEventPublisher

log = logging.getLogger(__name__)
OPT_IN = 'x-ingrediscope-analytics'
TOKEN = 'x-ingrediscope-pilot-token'


class PilotAnalytics:
    def __init__(self, token, publisher):
        if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{64}', token):
            raise ValueError('Invalid pilot configuration')
        self._token = token
        self.publisher = publisher

    def permits(self, headers):
        opt = headers.getlist(OPT_IN)
        tokens = headers.getlist(TOKEN)
        return (opt == ['opt-in'] and len(tokens) == 1 and
                re.fullmatch('[0-9a-f]{64}', tokens[0]) is not None and
                hmac.compare_digest(tokens[0], self._token))

    def close(self):
        self.publisher.close()


def start_pilot(environ=None, factory=MobileEventPublisher):
    env = os.environ if environ is None else environ
    if env.get('FOOD_MOBILE_ANALYTICS_ENABLED') != '1':
        return None
    publisher = None
    try:
        token = env.get('FOOD_MOBILE_PILOT_TOKEN')
        if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{64}', token):
            log.warning('Mobile analytics disabled: invalid pilot configuration')
            return None
        publisher = factory()
        pilot = PilotAnalytics(token, publisher)
        publisher.start()
        return pilot
    except Exception as exc:
        log.warning('Mobile analytics disabled: %s', type(exc).__name__)
        if publisher is not None:
            try: publisher.close()
            except Exception: pass
        return None


def stop_pilot(pilot):
    if pilot is not None:
        try: pilot.close()
        except Exception as exc:
            log.warning('Mobile analytics shutdown issue: %s', type(exc).__name__)


def lookup_event(result):
    status = result.get('status')
    if status not in LOOKUP:
        return None
    if status != 'found':
        return make_mobile_event('barcode_scan', status)
    product = result.get('product')
    if (not isinstance(product, dict) or type(result.get('matching_rows')) is not int or
            result['matching_rows'] != 1 or 'recorded_nova' not in product or
            result.get('gtin14') != product.get('gtin14')):
        return None
    return make_mobile_event('barcode_scan', status, gtin14=product['gtin14'],
                             recorded_nova=product['recorded_nova'])


def prediction_event(result, source):
    status = result.get('status')
    if status not in PREDICT:
        return None
    if status == 'predicted':
        if (result.get('input_source') != source or result.get('prediction_mode') != 'original'
                or result.get('model') != 'distilbert_food_nova'):
            return None
        return make_mobile_event('nova_prediction', status, input_source=source,
                                 predicted_nova=result.get('predicted_nova'))
    return make_mobile_event('nova_prediction', status, input_source=source)


def observe(request, kind, result, source=None):
    """Best effort; never change serving results or log payloads/headers."""
    try:
        pilot = getattr(request.app.state, 'mobile_analytics', None)
        if pilot is None or not pilot.permits(request.headers):
            return
        # Only the prediction error path passes an internally generated JSONResponse.
        if kind == 'prediction' and not isinstance(result, dict):
            import json
            if result.status_code not in (400, 503):
                return
            http_status = result.status_code
            result = json.loads(result.body)
            expected = {'needs_review': 400, 'invalid_ingredients': 400, 'model_unavailable': 503}
            if expected.get(result.get('status')) != http_status:
                return
        if not isinstance(result, dict):
            return
        if kind == 'lookup': event = lookup_event(result)
        elif kind == 'prediction': event = prediction_event(result, source)
        else: return
        if event is not None:
            pilot.publisher.submit(event)
    except Exception as exc:
        log.warning('Mobile analytics event skipped: %s', type(exc).__name__)
