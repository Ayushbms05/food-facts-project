"""Bounded V2 deduplication over checkpointed validation Parquet, not a live sink."""
from collections import Counter
import json
from .mobile_stream_validation import canonical
from .mobile_event_schema import validate_mobile_event

MAX_ROWS = 10000
REASONS = {'valid','invalid_json','invalid_schema','invalid_payload_size','key_mismatch'}

class ConflictingEvent(RuntimeError):
    pass


def reconcile(rows, topic):
    """Independent bounded reference oracle; reject coordinate gaps and conflicts."""
    if len(rows) > MAX_ROWS: raise RuntimeError('Bounded pilot cap exceeded')
    offsets = [0,0,0]; ids = {}; counts = Counter()
    for r in sorted(rows, key=lambda x:(x['partition'],x['offset'])):
        p,o = r['partition'],r['offset']
        if r['topic'] != topic or type(p) is not int or p not in range(3) or type(o) is not int or o != offsets[p]:
            raise RuntimeError('Unexpected Kafka coordinate')
        offsets[p] += 1
        reason = r['reason']
        if reason not in REASONS: raise RuntimeError('Unexpected decision')
        counts[reason] += 1
        if reason != 'valid':
            if any(r[k] is not None for k in ('event_json','event_id','event_time_text')): raise RuntimeError('Rejected data retained')
            continue
        e = validate_mobile_event(json.loads(r['event_json']))
        if canonical(e) != r['event_json'] or e['event_id'] != r['event_id'] or e['event_time'] != r['event_time_text']:
            raise RuntimeError('Invalid canonical event')
        if ids.setdefault(e['event_id'], r['event_json']) != r['event_json']:
            raise ConflictingEvent('Conflicting event identity; no downstream output')
    return ids, dict(received=len(rows), rejected=len(rows)-counts['valid'], valid=counts['valid'], unique=len(ids), duplicates=counts['valid']-len(ids))


def deduplicate(frame, topic):
    """Spark batch aggregation of the bounded cumulative validation output.

    Verify against an independent reference before returning any unique events.
    No writes; future history sink must publish only after successful validation.
    """
    from pyspark.sql import functions as F
    rows = [r.asDict() for r in frame.limit(MAX_ROWS+1).collect()]
    # Spark independently checks identity conflicts, including across microbatches.
    if len(rows) > MAX_ROWS: raise RuntimeError('Bounded pilot cap exceeded')
    groups = (frame.where(F.col('reason') == 'valid').groupBy('event_id')
              .agg(F.countDistinct('event_json').alias('variants'),
                   F.min('event_json').alias('event_json'), F.count('*').alias('deliveries')))
    if groups.where(F.col('variants') != 1).limit(1).count():
        raise ConflictingEvent('Conflicting event identity; no downstream output')
    expected, metrics = reconcile(rows, topic)
    actual = {r['event_id']:r['event_json'] for r in groups.collect()}
    if actual != expected: raise RuntimeError('Spark deduplication readback mismatch')
    return actual, metrics
