"""Bounded Structured Streaming connector pilot using verified I10.2c events."""
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4
from .scan_event_schema import validate_event

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'data/backend/streaming'
SOURCE = BASE / 'i10_2c_event_ingestion_report.json'
REPORT = BASE / 'i10_3a_spark_kafka_report.json'
PACKAGE = 'org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4'
TOPIC = 'food-scan-ingest-v1'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def expected_records(report):
    require(report['experiment'] == 'I10.2c' and report['topic'] == TOPIC
            and report['acknowledged'] == 16 and report['verified_replay'] is True,
            'Need the successful I10.2c report for the default topic')
    expected = {}
    for record in report['records']:
        p, o = record['partition'], record['offset']
        require(type(p) is int and p in (0, 1, 2) and type(o) is int and o >= 0
                and (p, o) not in expected, 'Invalid reference coordinate')
        expected[p, o] = validate_event(record['event'])
    require(len(expected) == 16 and len({e['event_id'] for e in expected.values()}) == 16,
            'Invalid reference event count or duplicate ID')
    for p, n in enumerate((7, 6, 3)):
        require({o for q, o in expected if q == p} == set(range(n)), 'Reference offsets mismatch')
    require(dict(Counter(e['event_type'] for e in expected.values())) == {'barcode_scan':10,'nova_prediction':6}, 'Reference type count mismatch')
    require(dict(Counter(e['status'] for e in expected.values())) == {'found':6,'ambiguous':1,'not_found':2,'invalid_barcode':1,'predicted':4,'needs_review':1,'invalid_ingredients':1}, 'Reference status count mismatch')
    return expected


def verify_rows(rows, expected):
    observed = {}
    for row in rows:
        coord = (row['partition'], row['offset'])
        event = validate_event(json.loads(row['value']))
        require(row['topic'] == TOPIC and coord not in observed and coord in expected,
                'Unexpected Kafka coordinate; preserve evidence and inspect topic')
        require(row['key'] == event['event_id'] and event == expected[coord], 'Kafka payload/key mismatch')
        observed[coord] = event
    require(observed == expected, 'Missing records: topic may have expired or changed; do not disable data-loss checks')
    return observed


def main():
    import pyspark
    from pyspark.sql import SparkSession, functions as F
    require(pyspark.__version__ == '4.1.4', f'Expected existing Spark 4.1.4, got {pyspark.__version__}')
    require(not REPORT.exists(), f'Preserve completed report: {REPORT}')
    raw = SOURCE.read_bytes()
    expected = expected_records(json.loads(raw))
    print('PASS: reference report contains 16 verified events and expected offsets', flush=True)
    run = BASE / f'i10_3a_connector_{uuid4().hex[:12]}'
    run.mkdir(parents=True, exist_ok=False)
    print('Pilot output directory:', run.relative_to(ROOT), flush=True)
    spark = None
    query = None
    start = time.perf_counter()
    try:
        spark = (SparkSession.builder.appName('FoodFacts-I10.3a')
                 .master('local[2]').config('spark.driver.memory','2g')
                 .config('spark.sql.shuffle.partitions','3')
                 .config('spark.sql.session.timeZone','UTC')
                 .config('spark.jars.packages',PACKAGE).getOrCreate())
        require(spark.version == '4.1.4', f'Unexpected JVM Spark version: {spark.version}')
        spark.sparkContext.setLogLevel('WARN')
        startup = time.perf_counter() - start
        stream = (spark.readStream.format('kafka')
                  .option('kafka.bootstrap.servers','127.0.0.1:9092')
                  .option('subscribe',TOPIC)
                  .option('startingOffsets',json.dumps({TOPIC:{'0':0,'1':0,'2':0}}))
                  .option('failOnDataLoss','true')
                  .option('maxOffsetsPerTrigger',6)
                  .load().selectExpr('topic','partition','offset','CAST(key AS STRING) AS key',
                                     'CAST(value AS STRING) AS value','timestamp AS kafka_timestamp'))
        require(stream.isStreaming, 'Expected a streaming DataFrame')
        print('PASS: Spark Kafka streaming source initialized', flush=True)
        stream_start = time.perf_counter()
        query = (stream.writeStream.format('parquet').outputMode('append')
                 .option('checkpointLocation',str(run/'checkpoint'))
                 .option('path',str(run/'raw_events'))
                 .trigger(availableNow=True).start())
        require(query.awaitTermination(120), 'Streaming query did not finish within 120 seconds')
        stream_seconds = time.perf_counter() - stream_start
        progress = query.recentProgress
        require(sum(int(p['numInputRows']) for p in progress) == 16, 'Unexpected streaming input count')
        data = spark.read.parquet(str(run/'raw_events'))
        observed = verify_rows(data.select('topic','partition','offset','key','value').limit(17).collect(), expected)
        print('PASS: all 16 Kafka keys, offsets and JSON payloads match I10.2c', flush=True)
        # These are batch summaries of the saved streaming output, not stateful streaming aggregates.
        parsed = data.select(F.get_json_object('value','$.event_type').alias('event_type'),
                             F.get_json_object('value','$.status').alias('status'))
        by_type = {r['event_type']:r['count'] for r in parsed.groupBy('event_type').count().collect()}
        by_status = {r['status']:r['count'] for r in parsed.groupBy('status').count().collect()}
        by_partition = {str(r['partition']):r['count'] for r in data.groupBy('partition').count().collect()}
        require(by_type == dict(Counter(e['event_type'] for e in observed.values())), 'Spark type aggregate mismatch')
        require(by_status == dict(Counter(e['status'] for e in observed.values())), 'Spark status aggregate mismatch')
        require(by_partition == {'0':7,'1':6,'2':3}, 'Spark partition aggregate mismatch')
        print('PASS: Spark summaries match the verified reference counts', flush=True)
        report = dict(experiment='I10.3a', spark_version=spark.version, connector=PACKAGE,
                      topic=TOPIC, source_sha256=hashlib.sha256(raw).hexdigest(),
                      records_verified=len(observed), counts_by_type=by_type,
                      counts_by_status=by_status, partition_counts=by_partition,
                      spark_startup_seconds=startup, stream_seconds=stream_seconds,
                      batches=[{'batch_id':p['batchId'],'input_rows':p['numInputRows'],
                                'duration_ms':dict(p['durationMs'])} for p in progress],
                      pilot_output=str(run.relative_to(ROOT)), passed=True,
                      limitations=['Bounded AvailableNow read of existing synthetic records; no live producer or streaming aggregation.',
                                   'Local single-machine test; no checkpoint restart, late event, deduplication or throughput claim.',
                                   'Isolated raw Parquet pilot, not the final historical storage contract.'])
        with REPORT.open('x') as f:
            json.dump(report,f,indent=2); f.write('\n')
        print(json.dumps(report,indent=2))
        print('SUCCESS: Spark Structured Streaming read and verified all 16 Kafka events.')
    finally:
        if query is not None and query.isActive:
            query.stop()
        if spark is not None:
            spark.stop()


if __name__ == '__main__':
    main()
