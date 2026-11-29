"""Version 1 synthetic event contract for the local streaming pilot.
No personal data, ingredient text, images or user identifiers.
"""
from datetime import datetime, timezone
from uuid import UUID, uuid4

FIELDS = frozenset(('schema_version','event_id','event_time','origin','event_type',
                    'gtin14','status','recorded_nova','predicted_nova','input_source'))
LOOKUP = {'found','not_found','ambiguous','invalid_barcode','database_unavailable'}
PREDICT = {'predicted','needs_review','invalid_ingredients','model_unavailable'}


def valid_gtin14(value):
    return (isinstance(value, str) and len(value) == 14 and value.isascii()
            and value.isdigit() and any(c != '0' for c in value)
            and sum(int(c) * (1 if i % 2 == 0 else 3)
                    for i, c in enumerate(reversed(value))) % 10 == 0)


def validate_event(event):
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(isinstance(event, dict) and set(event) == FIELDS, 'Unexpected event fields')
    require(type(event['schema_version']) is int and event['schema_version'] == 1, 'Unsupported version')
    require(event['origin'] == 'synthetic', 'Only synthetic events permitted in pilot')
    eid = event['event_id']
    require(isinstance(eid, str), 'Invalid event ID')
    try:
        uid = UUID(eid)
        require(str(uid) == eid and uid.version == 4, 'Expected canonical UUID4')
    except (ValueError, AttributeError) as exc:
        raise ValueError('Invalid event ID') from exc
    ts = event['event_time']
    require(isinstance(ts, str) and ts.endswith('Z'), 'Expected UTC event time')
    try:
        parsed = datetime.fromisoformat(ts[:-1] + '+00:00')
        require(parsed.isoformat(timespec='milliseconds').replace('+00:00','Z') == ts, 'Expected canonical UTC milliseconds')
    except ValueError as exc:
        raise ValueError('Invalid UTC event time') from exc
    for field in ('recorded_nova','predicted_nova'):
        value = event[field]
        require(value is None or (type(value) is int and 1 <= value <= 4), 'Invalid NOVA group')
    kind, status = event['event_type'], event['status']
    require(isinstance(status, str), 'Invalid status')
    if kind == 'barcode_scan':
        require(status in LOOKUP, 'Unknown lookup status')
        require(event['predicted_nova'] is None and event['input_source'] is None, 'Unexpected prediction metadata')
        require(event['recorded_nova'] is None or status == 'found', 'Recorded label requires found product')
        require(event['gtin14'] is None if status == 'invalid_barcode' else valid_gtin14(event['gtin14']), 'Invalid GTIN for status')
    elif kind == 'nova_prediction':
        require(status in PREDICT, 'Unknown prediction status')
        require(event['gtin14'] is None and event['recorded_nova'] is None, 'Unexpected lookup metadata')
        require(event['input_source'] in ('manual','ocr'), 'Unknown input source')
        require((event['predicted_nova'] is not None) == (status == 'predicted'), 'Prediction label/status mismatch')
    else:
        raise ValueError('Unknown event type')
    return event


def make_event(kind, status, *, gtin14=None, recorded_nova=None, predicted_nova=None, input_source=None):
    return validate_event(dict(schema_version=1, event_id=str(uuid4()),
        event_time=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'),
        origin='synthetic', event_type=kind, gtin14=gtin14, status=status,
        recorded_nova=recorded_nova, predicted_nova=predicted_nova, input_source=input_source))


def fixtures():
    # Based on previously verified API cases, not live API requests.
    def scan(status, code=None, nova=None):
        return make_event('barcode_scan', status, gtin14=code, recorded_nova=nova)
    def pred(status, source, nova=None):
        return make_event('nova_prediction', status, input_source=source, predicted_nova=nova)
    return [scan('found','00000105000011',1), scan('found','00000105000059'),
            scan('ambiguous','00059527070430'), scan('not_found','99999999990017'),
            scan('invalid_barcode'), scan('database_unavailable','00000105000011'),
            scan('found','00000105000011',1), scan('not_found','99999999990017'),
            pred('predicted','manual',1), pred('predicted','manual',4),
            pred('needs_review','ocr'), pred('invalid_ingredients','ocr')]


def self_test():
    events = fixtures()
    assert len(events) == 12 and len({e['event_id'] for e in events}) == 12
    sample = events[0]
    changes = [dict(origin='mobile'), dict(schema_version=True), dict(event_id='bad'),
               dict(event_time='2026-01-01'), dict(gtin14='00000105000012'),
               dict(recorded_nova=True), dict(recorded_nova=5), dict(status='not_found'),
               dict(predicted_nova=1), dict(user_id='secret'), dict(ingredient_text='milk'),
               dict(input_source='ocr')]
    for change in changes:
        try:
            validate_event(sample | change)
        except ValueError:
            continue
        raise AssertionError(f'Invalid change accepted: {change}')
    for event in (events[8] | {'predicted_nova':None}, events[10] | {'predicted_nova':1}):
        try:
            validate_event(event)
        except ValueError:
            continue
        raise AssertionError('Prediction status mismatch accepted')
    print('PASS: 12 synthetic events and 14 invalid schema cases')

if __name__ == '__main__':
    self_test()
