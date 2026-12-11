"""V2 Kafka payload validation. No user collection or Kafka writes here."""
import json
from .mobile_event_schema import validate_mobile_event

MAX_BYTES = 2048


def canonical(event):
    return json.dumps(event, sort_keys=True, separators=(',', ':'), allow_nan=False)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON property')
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError('Nonfinite JSON constant')


def decision(key, value):
    """Return reason and allowlisted canonical data; never retain rejected bytes."""
    def reject(reason):
        return (reason, None, None, None)
    if value is None or not isinstance(value, (bytes, bytearray)) or not 0 < len(value) <= MAX_BYTES:
        return reject('invalid_payload_size')
    try:
        obj = json.loads(value.decode('utf-8', errors='strict'),
                         object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        return reject('invalid_json')
    try:
        event = validate_mobile_event(obj)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return reject('invalid_schema')
    if key != event['event_id'].encode('ascii'):
        return reject('key_mismatch')
    return ('valid', canonical(event), event['event_id'], event['event_time'])


def validated_frame(raw):
    """Input is a Spark Kafka source with binary key/value. Output omits both."""
    from pyspark.sql import functions as F, types as T
    dtype = T.StructType([T.StructField(name, T.StringType(), name != 'reason')
                          for name in ('reason', 'event_json', 'event_id', 'event_time_text')])
    validate = F.udf(decision, dtype)
    return (raw.select('topic', 'partition', 'offset',
                       validate('key', 'value').alias('decision'))
               .select('topic', 'partition', 'offset', 'decision.*'))
