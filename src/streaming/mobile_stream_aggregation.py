"""Fixture-only UTC five-minute aggregation from a verified history revision."""
from collections import Counter
from datetime import datetime, timedelta
import json
import re
from .mobile_stream_history import TOPIC_PATTERN, verify_manifest, read_revision, schema, digest
from .mobile_stream_dedup import MAX_ROWS

WINDOW_MINUTES = 5


def window_start(text):
    t = datetime.fromisoformat(text.replace('Z', '+00:00'))
    return t.replace(minute=t.minute // WINDOW_MINUTES * WINDOW_MINUTES, second=0, microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def checked_events(meta, ids):
    topic = meta['topic']
    if not re.fullmatch(TOPIC_PATTERN, topic):
        raise RuntimeError('Real-topic aggregation disabled')
    verify_manifest(meta, topic, meta['revision'], ids)
    return [json.loads(ids[k]) for k in sorted(ids)]


def reference(meta, ids):
    counts = Counter()
    for e in checked_events(meta, ids):
        start = window_start(e['event_time'])
        metrics = [('requests', 'all'), ('event_type', e['event_type'])]
        if e['event_type'] == 'barcode_scan':
            metrics += [('lookup_status', e['status'])]
            if e['status'] == 'found':
                metrics += [('recorded_nova', str(e['recorded_nova']) if e['recorded_nova'] is not None else 'unknown')]
        else:
            metrics += [('prediction_status', e['status']), ('input_source', e['input_source'])]
            if e['status'] == 'predicted':
                metrics += [('predicted_nova', str(e['predicted_nova']))]
        for metric, category in metrics:
            counts[(start, metric, category)] += 1
    return [dict(window_start_utc=w, metric=m, category=c, count=n) for (w,m,c),n in sorted(counts.items())]


def totals(rows):
    counts = Counter()
    for r in rows:
        counts[(r['metric'], r['category'])] += r['count']
    return dict(requests=counts['requests','all'],
                lookups=counts['event_type','barcode_scan'],
                found=counts['lookup_status','found'],
                predictions=counts['event_type','nova_prediction'],
                predicted=counts['prediction_status','predicted'],
                manual=counts['input_source','manual'], ocr=counts['input_source','ocr'])


def aggregate(spark, meta, ids):
    from pyspark.sql import functions as F
    if spark.conf.get('spark.sql.session.timeZone') != 'UTC':
        raise RuntimeError('Spark session must use UTC')
    events = checked_events(meta, ids)
    frame = spark.createDataFrame(events, schema())
    def metric(name, category, condition=None):
        item = F.struct(F.lit(name).alias('metric'), category.alias('category'))
        return item if condition is None else F.when(condition, item)
    lookup = F.col('event_type') == 'barcode_scan'
    prediction = F.col('event_type') == 'nova_prediction'
    entries = F.array(
        metric('requests', F.lit('all')),
        metric('event_type', F.col('event_type')),
        metric('lookup_status', F.col('status'), lookup),
        metric('prediction_status', F.col('status'), prediction),
        metric('input_source', F.col('input_source'), prediction),
        metric('recorded_nova', F.coalesce(F.col('recorded_nova').cast('string'), F.lit('unknown')), lookup & (F.col('status') == 'found')),
        metric('predicted_nova', F.col('predicted_nova').cast('string'), prediction & (F.col('status') == 'predicted')))
    grouped = (frame.select(F.to_timestamp('event_time').alias('ts'), F.explode(entries).alias('entry'))
        .where(F.col('entry').isNotNull())
        .groupBy(F.window('ts', '5 minutes').alias('w'), F.col('entry.metric').alias('metric'), F.col('entry.category').alias('category'))
        .count().select(F.date_format('w.start', "yyyy-MM-dd'T'HH:mm:ss'Z'").alias('window_start_utc'), 'metric', 'category', 'count')
        .orderBy('window_start_utc','metric','category'))
    rows = [r.asDict() for r in grouped.limit(5*MAX_ROWS+1).collect()]
    if rows != reference(meta, ids):
        raise RuntimeError('Spark aggregation differs from independent reference')
    summary = totals(rows)
    if summary['requests'] != meta['metrics']['unique'] or summary['lookups']+summary['predictions'] != summary['requests']:
        raise RuntimeError('Aggregation reconciliation failed')
    return dict(version=1, topic=meta['topic'], history_revision=meta['revision'], history_sha256=meta['history_sha256'],
                window_minutes=WINDOW_MINUTES, rows=rows, totals=summary, aggregate_sha256=digest(rows))


def aggregate_revision(spark, path, topic, revision):
    if not re.fullmatch(TOPIC_PATTERN, topic):
        raise RuntimeError('Real-topic aggregation disabled')
    meta, ids = read_revision(spark, path, topic, revision)
    return aggregate(spark, meta, ids)
