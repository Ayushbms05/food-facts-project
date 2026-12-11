"""Offline V2 validation and an isolated bounded Spark/Kafka fixture test."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

from .mobile_event_schema import make_mobile_event
from .mobile_stream_validation import decision, canonical, validated_frame, MAX_BYTES

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4'
BOOTSTRAP = '127.0.0.1:9092'


def fixtures():
    # Fixed semantic cases; timestamps and UUIDs generated only for isolated tests.
    a = make_mobile_event('barcode_scan', 'found', gtin14='00000105000011', recorded_nova=1)
    b = make_mobile_event('barcode_scan', 'not_found')
    c = make_mobile_event('nova_prediction', 'predicted', input_source='manual', predicted_nova=1)
    def valid(e):
        return e['event_id'].encode(), canonical(e).encode(), ('valid', canonical(e), e['event_id'], e['event_time'])
    def invalid(key, value, reason):
        return key, value, (reason, None, None, None)
    key, value, _ = valid(a)
    return [valid(a), valid(b), valid(c), valid(a),
            invalid(key, b'{broken', 'invalid_json'),
            invalid(key, b'\xff', 'invalid_json'),
            invalid(key, canonical(a | {'user_id': 'fixture-only'}).encode(), 'invalid_schema'),
            invalid(b'wrong-key', value, 'key_mismatch'),
            invalid(key, b'x' * (MAX_BYTES + 1), 'invalid_payload_size'),
            invalid(key, b'{"origin":"synthetic",' + value[1:], 'invalid_json'),
            invalid(key, canonical(a | {'schema_version': 1, 'origin': 'synthetic'}).encode(), 'invalid_schema'),
            invalid(key, None, 'invalid_payload_size')]


class Tests(unittest.TestCase):
    def test_fixture_decisions(self):
        for key, value, expected in fixtures():
            with self.subTest(reason=expected[0]):
                self.assertEqual(decision(key, value), expected)
    def test_no_raw_rejected_data(self):
        for key, value, expected in fixtures():
            if expected[0] != 'valid':
                self.assertEqual(decision(key, value)[1:], (None, None, None))
    def test_json_edge_cases(self):
        for value in (b'NaN', b'Infinity', b'-Infinity', b'{"a":1,"a":2}', b'\xff'):
            self.assertEqual(decision(b'k', value)[0], 'invalid_json')
        for value in (b'[]', b'null', b'1', b'{}'):
            self.assertEqual(decision(b'k', value)[0], 'invalid_schema')
    def test_null_empty_and_wrong_key(self):
        for value in (None, b'', b'x' * (MAX_BYTES+1)):
            self.assertEqual(decision(b'k', value)[0], 'invalid_payload_size')
        _, value, _ = fixtures()[0]
        self.assertEqual(decision(None, value)[0], 'key_mismatch')
    def test_no_dedup_at_validation(self):
        rows = fixtures()
        self.assertEqual(rows[0], rows[3])
        self.assertEqual(sum(decision(k, v)[0]=='valid' for k,v,_ in rows), 4)


def seed():
    from confluent_kafka import Producer
    from confluent_kafka.admin import AdminClient, NewTopic
    topic = 'food-mobile-test-p22a-' + uuid4().hex[:12]
    admin = AdminClient({'bootstrap.servers': BOOTSTRAP})
    admin.create_topics([NewTopic(topic, num_partitions=3, replication_factor=1,
                                  config={'retention.ms': '3600000'})])[topic].result(timeout=20)
    # Record the expected coordinates from actual broker acknowledgements.
    producer = Producer({'bootstrap.servers': BOOTSTRAP, 'acks': 'all',
                         'enable.idempotence': True, 'allow.auto.create.topics': False,
                         'message.timeout.ms': 5000})
    rows = []
    for i, (key, value, expected) in enumerate(fixtures()):
        results = []
        def ack(error, msg):
            results.append(None if error else (msg.partition(), msg.offset()))
        producer.produce(topic, partition=i % 3, key=key, value=value, on_delivery=ack)
        if producer.flush(7) or len(results)!=1 or results[0] is None:
            raise RuntimeError('Fixture delivery not confirmed; do not retry into same topic')
        partition, offset = results[0]
        if (partition, offset) != (i % 3, i // 3):
            raise RuntimeError('Unexpected fixture coordinates')
        rows.append(dict(topic=topic, partition=partition, offset=offset,
                         **dict(zip(('reason','event_json','event_id','event_time_text'), expected))))
    print(json.dumps({'topic':topic, 'expected':rows}))


def live():
    import pyspark
    from pyspark.sql import SparkSession
    if pyspark.__version__ != '4.1.4':
        raise RuntimeError('Use existing PySpark 4.1.4 environment')
    # Never accept an arbitrary or real topic from the command line.
    native = ROOT / '.venv-integration/bin/python'
    plan = json.loads(subprocess.check_output([str(native), '-m',
        'src.streaming.test_p2_2a_mobile_spark', '--seed'], cwd=ROOT, text=True, timeout=150))
    topic = plan['topic']; expected = plan['expected']
    if not topic.startswith('food-mobile-test-p22a-') or len(expected)!=12:
        raise RuntimeError('Unexpected test plan')
    print('Fixture topic:', topic, flush=True)
    # Ephemeral fixture-only Parquet and checkpoints; no production data retained.
    with tempfile.TemporaryDirectory(prefix='food-p22a-') as tmp:
        run = Path(tmp)
        spark = (SparkSession.builder.appName('IngrediScope-P2.2a-test')
                 .master('local[2]').config('spark.driver.memory','2g')
                 .config('spark.sql.shuffle.partitions','3')
                 .config('spark.sql.session.timeZone','UTC')
                 .config('spark.sql.adaptive.enabled','false')
                 .config('spark.jars.packages',PACKAGE).getOrCreate())
        query = None
        try:
            if spark.version != '4.1.4': raise RuntimeError('Unexpected JVM Spark version')
            spark.sparkContext.setLogLevel('WARN')
            source = (spark.readStream.format('kafka')
                      .option('kafka.bootstrap.servers',BOOTSTRAP).option('subscribe',topic)
                      .option('startingOffsets','earliest').option('failOnDataLoss','true')
                      .option('maxOffsetsPerTrigger','12').load())
            validated = validated_frame(source)
            def drain():
                nonlocal query
                query = (validated.writeStream.format('parquet').outputMode('append')
                         .option('path',str(run/'validated'))
                         .option('checkpointLocation',str(run/'checkpoint'))
                         .trigger(availableNow=True).start())
                if not query.awaitTermination(180): raise RuntimeError('Spark query timed out')
                return str(query.id), str(query.runId), sum(int(p['numInputRows']) for p in query.recentProgress)
            def readback():
                records = [r.asDict() for r in spark.read.parquet(str(run/'validated')).limit(13).collect()]
                sort = lambda r:(r['partition'],r['offset'])
                if sorted(records,key=sort)!=sorted(expected,key=sort):
                    raise RuntimeError('Exact Spark decision readback mismatch')
                return records
            q1, r1, n1 = drain(); rows = readback()
            if n1!=12: raise RuntimeError('Unexpected first input count')
            q2, r2, n2 = drain(); readback()
            if q1!=q2 or r1==r2 or n2!=0: raise RuntimeError('Checkpoint replay mismatch')
            counts = dict(sorted(Counter(r['reason'] for r in rows).items()))
            print('Decision counts:', json.dumps(counts,sort_keys=True), flush=True)
            print('PASS: 12 Kafka coordinates and exact validation decisions', flush=True)
            print('PASS: rejected rows retain no event JSON, ID or event time', flush=True)
            print('PASS: checkpoint reused; second drain consumed zero records', flush=True)
            print('SUCCESS: isolated V2 Spark validation passed; no live activity consumed', flush=True)
        finally:
            if query is not None and query.isActive: query.stop()
            spark.stop()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--seed', action='store_true'); group.add_argument('--live', action='store_true')
    a = p.parse_args()
    if a.seed: seed()
    elif a.live: live()
    else: unittest.main(argv=[sys.argv[0]], verbosity=2)
