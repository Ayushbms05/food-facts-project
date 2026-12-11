"""V2 minimal, server-generated event contract for the opted-in mobile pilot.

This module does not collect events, authenticate clients, infer consent, or
publish messages. The serving integration must enforce those boundaries.
V1 synthetic events remain a separate contract.
"""
from datetime import datetime, timezone
from uuid import UUID, uuid4

SCHEMA_VERSION = 2
ORIGIN = 'mobile_serving'
FIELDS = frozenset(('schema_version', 'event_id', 'event_time', 'origin',
                    'event_type', 'gtin14', 'status', 'recorded_nova',
                    'predicted_nova', 'input_source'))
LOOKUP = frozenset(('found', 'not_found', 'ambiguous', 'invalid_barcode',
                    'database_unavailable'))
PREDICT = frozenset(('predicted', 'needs_review', 'invalid_ingredients',
                     'model_unavailable'))


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_gtin14(value):
    return (isinstance(value, str) and len(value) == 14 and value.isascii()
            and value.isdigit() and any(c != '0' for c in value)
            and sum(int(c) * (1 if i % 2 == 0 else 3)
                    for i, c in enumerate(reversed(value))) % 10 == 0)


def validate_mobile_event(event):
    """Reject unknown fields and invalid combinations; do not mutate input."""
    _require(isinstance(event, dict) and set(event) == FIELDS,
             'Unexpected event fields')
    _require(type(event['schema_version']) is int and
             event['schema_version'] == SCHEMA_VERSION, 'Unsupported version')
    _require(event['origin'] == ORIGIN, 'Unexpected origin')
    eid = event['event_id']
    _require(isinstance(eid, str), 'Invalid event ID')
    try:
        uid = UUID(eid)
        _require(str(uid) == eid and uid.version == 4, 'Expected canonical UUID4')
    except (ValueError, AttributeError) as exc:
        raise ValueError('Invalid event ID') from exc
    ts = event['event_time']
    _require(isinstance(ts, str) and ts.endswith('Z'), 'Expected UTC event time')
    try:
        parsed = datetime.fromisoformat(ts[:-1] + '+00:00')
        _require(parsed.isoformat(timespec='milliseconds').replace('+00:00', 'Z') == ts,
                 'Expected canonical UTC milliseconds')
    except ValueError as exc:
        raise ValueError('Invalid UTC event time') from exc
    for field in ('recorded_nova', 'predicted_nova'):
        value = event[field]
        _require(value is None or (type(value) is int and 1 <= value <= 4),
                 'Invalid NOVA group')
    kind, status = event['event_type'], event['status']
    _require(isinstance(kind, str) and isinstance(status, str), 'Invalid kind or status')
    if kind == 'barcode_scan':
        _require(status in LOOKUP, 'Unknown lookup status')
        _require(event['predicted_nova'] is None and event['input_source'] is None,
                 'Unexpected prediction metadata')
        if status == 'found':
            _require(valid_gtin14(event['gtin14']), 'Expected catalogue GTIN')
        else:
            _require(event['gtin14'] is None and event['recorded_nova'] is None,
                     'Failed lookups must not retain barcode or label')
    elif kind == 'nova_prediction':
        _require(status in PREDICT, 'Unknown prediction status')
        _require(event['gtin14'] is None and event['recorded_nova'] is None,
                 'Unexpected lookup metadata')
        _require(event['input_source'] in ('manual', 'ocr'), 'Unknown input source')
        _require((event['predicted_nova'] is not None) == (status == 'predicted'),
                 'Prediction label/status mismatch')
    else:
        raise ValueError('Unknown event type')
    return event


def make_mobile_event(kind, status, *, gtin14=None, recorded_nova=None,
                      predicted_nova=None, input_source=None):
    """Construct from a server-observed result, not a client event payload.

    Only use after explicit analytics opt-in and pilot access checks. For found
    lookups, supply the GTIN from the confirmed catalogue record, not raw input.
    Never supply a barcode for an unsuccessful lookup.
    """
    return validate_mobile_event(dict(
        schema_version=SCHEMA_VERSION, event_id=str(uuid4()),
        event_time=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
        origin=ORIGIN, event_type=kind, gtin14=gtin14, status=status,
        recorded_nova=recorded_nova, predicted_nova=predicted_nova,
        input_source=input_source))
