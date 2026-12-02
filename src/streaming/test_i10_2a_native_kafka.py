"""Native macOS Python Kafka pilot: fresh topic, explicit partition assignment, replay."""
import json
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4
from .scan_event_schema import fixtures, self_test, validate_event

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'data/backend/streaming/i10_2a_native_kafka_report.json'
BOOTSTRAP = '127.0.0.1:9092'


def main():
    from confluent_kafka import Producer, Consumer, TopicPartition, version, libversion
    from confluent_kafka.admin import AdminClient, NewTopic
    self_test()
    if REPORT.exists():
        raise FileExistsError(f'Preserve existing report before any new run: {REPORT}')
    start = time.perf_counter()
    admin = AdminClient({'bootstrap.servers': BOOTSTRAP, 'socket.timeout.ms': 5000})
    metadata = admin.list_topics(timeout=10)
    assert len(metadata.brokers) == 1
    broker = next(iter(metadata.brokers.values()))
    assert (broker.host, broker.port) == ('127.0.0.1', 9092), (broker.host, broker.port)
    print('PASS: host Kafka protocol and advertised listener')
    topic = f'food-scan-pilot-{uuid4().hex[:12]}'
    admin.create_topics([NewTopic(topic, num_partitions=3, replication_factor=1,
        config={'retention.ms':'86400000','min.insync.replicas':'1'})], operation_timeout=10, request_timeout=15)[topic].result(timeout=20)
    print('Topic:', topic, flush=True)
    metadata = admin.list_topics(topic=topic, timeout=10).topics[topic]
    assert metadata.error is None and set(metadata.partitions) == {0,1,2}
    assert all(p.error is None and len(p.replicas) == 1 for p in metadata.partitions.values())
    events = fixtures()
    delivered, errors = {}, []
    def callback(error, message):
        if error is not None:
            errors.append(str(error))
        else:
            delivered[message.key().decode('utf-8')] = (message.partition(), message.offset())
    producer = Producer({'bootstrap.servers': BOOTSTRAP, 'enable.idempotence': True,
                         'acks': 'all', 'message.timeout.ms': 15000})
    for i, event in enumerate(events):
        producer.produce(topic, partition=i % 3, key=event['event_id'].encode(),
            value=json.dumps(event, sort_keys=True, separators=(',',':')).encode(), on_delivery=callback)
    assert producer.flush(20) == 0 and not errors, errors
    expected = {(i % 3, i // 3): event for i, event in enumerate(events)}
    assert delivered == {e['event_id']: coord for coord,e in expected.items()}
    print('PASS: 12 acknowledged events, four per partition')

    def read_all():
        consumer = Consumer({'bootstrap.servers':BOOTSTRAP, 'group.id':f'pilot-{uuid4().hex}',
            'enable.auto.commit':False, 'enable.auto.offset.store':False,
            'auto.offset.reset':'error', 'allow.auto.create.topics':False})
        observed = {}
        try:
            for p in range(3):
                assert consumer.get_watermark_offsets(TopicPartition(topic,p),timeout=10) == (0,4)
            consumer.assign([TopicPartition(topic,p,0) for p in range(3)])
            deadline = time.monotonic()+30
            while len(observed)<len(expected) and time.monotonic()<deadline:
                msg=consumer.poll(1)
                if msg is None:
                    continue
                if msg.error():
                    raise RuntimeError(str(msg.error()))
                coord=(msg.partition(),msg.offset())
                event=validate_event(json.loads(msg.value()))
                assert coord not in observed and coord in expected
                assert msg.key().decode() == event['event_id'] and event == expected[coord]
                observed[coord]=event
            assert observed == expected, 'Missing or different events'
            return [{'partition':p,'offset':o,'event':e} for (p,o),e in sorted(observed.items())]
        finally:
            consumer.close()
    first=read_all()
    print('PASS: native consumer read all 12 events and verified keys, offsets and payloads')
    second=read_all()
    assert first == second
    print('PASS: replay matched all 12 events across three partitions')
    report={'experiment':'I10.2a','topic':topic,'bootstrap':BOOTSTRAP,'partitions':3,
            'replication_factor':1,'retention_ms':86400000,'client_version':version()[0],
            'librdkafka_version':libversion()[0],'event_count':len(events),
            'counts_by_type':dict(Counter(e['event_type'] for e in events)),
            'counts_by_status':dict(Counter(e['status'] for e in events)),
            'partition_counts':dict(Counter(p for p,o in expected)),
            'verified_replay':True,'records':first,'elapsed_seconds':time.perf_counter()-start,
            'limitations':['Synthetic fixtures based on earlier tests, no live API calls or real users.',
                           'Explicit round-robin partitions for pilot, no global ordering guarantee.',
                           'No committed consumer offsets, restart, throughput or end-to-end delivery guarantee.']}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open('x') as out:
        json.dump(report,out,indent=2); out.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2))
    print('Report:', REPORT.relative_to(ROOT))
    print('SUCCESS: native Python Kafka producer, consumer and replay verified.')

if __name__=='__main__':
    main()
