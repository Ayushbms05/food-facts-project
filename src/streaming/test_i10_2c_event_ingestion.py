"""Verify local HTTP ingestion, replay, and an explicitly authorized Kafka outage."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4
from .scan_event_schema import fixtures, validate_event, make_event
from .scan_event_ingestion import BOOTSTRAP, TOPIC
from .test_i10_2b_api_events import collect
from src.integration.benchmark_i8_8_backend import call, check, health, require, FIXTURES, digest

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT/'data/backend/streaming/i10_2c_event_ingestion_report.json'
COMPOSE = ['docker','compose','-f',str(ROOT/'infra/compose.kafka.yaml')]


class PartitionNotReady(RuntimeError):
    """Temporary topic/partition metadata state."""


def retry_partition_read(operation, kafka_exception, timeout=30.0,
                         clock=time.monotonic, pause=time.sleep):
    """Retry only temporary read errors; never retry publication."""
    deadline = clock() + timeout
    attempts = 0
    while True:
        attempts += 1
        try:
            return operation(deadline)
        except PartitionNotReady as exc:
            last = exc
        except kafka_exception as exc:
            # Kafka protocol codes: unknown topic/partition, leader unavailable,
            # not leader, request timeout; librdkafka local timeout (-185).
            if not exc.args or exc.args[0].code() not in (3, 5, 6, 7, -185):
                raise
            last = exc
        remaining = deadline - clock()
        if remaining <= 0:
            raise RuntimeError(f'Kafka partitions not ready after {attempts} attempts; inspect topic and broker logs') from last
        print(f'WAIT: partition readiness ({last}); retrying read only', flush=True)
        pause(min(1.0, remaining))


def main():
    from confluent_kafka import Consumer, TopicPartition, KafkaException
    from confluent_kafka.admin import AdminClient, NewTopic
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-local-outage', action='store_true')
    args = parser.parse_args()
    require(args.confirm_local_outage, 'Requires explicit permission to stop local Kafka briefly')
    require(not REPORT.exists(), 'Preserve existing report before rerunning')
    health()
    code, spec, _ = call('/openapi.json')
    require(code == 200 and '/scan-events' in spec['paths'], 'Start src.streaming.event_api:app first')
    admin = AdminClient({'bootstrap.servers':BOOTSTRAP,'socket.timeout.ms':5000})
    topics = admin.list_topics(timeout=10).topics
    if TOPIC not in topics:
        admin.create_topics([NewTopic(TOPIC,num_partitions=3,replication_factor=1,
            config={'retention.ms':'86400000','min.insync.replicas':'1'})],
            operation_timeout=10,request_timeout=15)[TOPIC].result(timeout=20)
    def consumer():
        return Consumer({'bootstrap.servers':BOOTSTRAP,'group.id':'ingest-'+uuid4().hex,
            'enable.auto.commit':False,'enable.auto.offset.store':False,
            'allow.auto.create.topics':False,'auto.offset.reset':'error'})
    def watermarks():
        def read(deadline):
            def remaining():
                left = deadline - time.monotonic()
                if left <= 0:
                    raise PartitionNotReady('Readiness deadline reached')
                return min(5.0, left)
            c = consumer()
            try:
                meta = c.list_topics(topic=TOPIC, timeout=remaining()).topics.get(TOPIC)
                if meta is None:
                    raise PartitionNotReady('Topic metadata not available')
                if meta.error is not None:
                    raise KafkaException(meta.error)
                if not meta.partitions:
                    raise PartitionNotReady('Partition metadata not available')
                require(set(meta.partitions)=={0,1,2}, 'Unexpected partition count')
                for part in meta.partitions.values():
                    if part.error is not None:
                        raise KafkaException(part.error)
                    require(len(part.replicas)==1, 'Unexpected replication factor')
                    if part.leader < 0 or part.leader not in part.replicas or part.leader not in part.isrs:
                        raise PartitionNotReady(f'Partition {part.id} has no ready leader')
                return {p:c.get_watermark_offsets(TopicPartition(TOPIC,p),timeout=remaining(),cached=False) for p in range(3)}
            finally:
                c.close()
        return retry_partition_read(read, KafkaException)
    initial = watermarks()
    require(initial=={p:(0,0) for p in range(3)}, 'Topic not empty; preserve it and select a fresh FOOD_SCAN_TOPIC for both terminals')
    print('PASS: all three partition leaders ready; initial watermarks zero',flush=True)
    rows = collect()
    expected = {}
    acknowledgements = []
    def send(event):
        code, body, ms = call('/scan-events',event)
        require(code==202 and body.get('status')=='accepted' and body.get('event_id')==event['event_id'] and body.get('topic')==TOPIC,'Delivery not acknowledged')
        p,o = body['partition'],body['offset']
        require(type(p) is int and p in (0,1,2) and type(o) is int and o>=0 and (p,o) not in expected,'Unexpected coordinate')
        expected[p,o]=event
        acknowledgements.append({'event_id':event['event_id'],'partition':p,'offset':o,'http_ms':ms})
    for row in rows: send(row['event'])
    print('PASS: 15 API-derived events acknowledged through POST /scan-events',flush=True)
    sample = fixtures()[0]
    invalid = [sample|{'origin':'mobile'},sample|{'schema_version':2},sample|{'event_id':'bad'},
        sample|{'event_time':'bad'},sample|{'gtin14':'00000105000012'},sample|{'recorded_nova':True},
        sample|{'ingredient_text':'not permitted'},sample|{'predicted_nova':4}]
    for event in invalid:
        code,body,_=call('/scan-events',event)
        require(code==400 and body=={'status':'invalid_event'},'Invalid event not rejected')
    require(sum(hi-lo for lo,hi in watermarks().values())==15,'Unexpected writes from invalid events')
    print('PASS: eight invalid events rejected; no additional records',flush=True)
    def serving():
        health(); hashes={}
        for name in ('known','milk','ocr_review'):
            f=FIXTURES[name]; code,body,_=call(f['path'],f.get('payload'))
            check(name,code,body); hashes[name]=digest(body)
        return hashes
    before=serving()
    cid=subprocess.check_output(COMPOSE+['ps','-q','kafka'],text=True).strip()
    require(cid and '\n' not in cid,'Expected one running Kafka container')
    require(subprocess.check_output(['docker','inspect','--format','{{.State.Health.Status}}',cid],text=True).strip()=='healthy','Kafka not healthy')
    failed_event=make_event('barcode_scan','found',gtin14='00000105000011',recorded_nova=1)
    try:
        subprocess.run(COMPOSE+['stop','-t','30','kafka'],check=True,timeout=60)
        require(subprocess.check_output(['docker','inspect','--format','{{.State.Running}}',cid],text=True).strip()=='false','Kafka still running')
        code,body,ms=call('/scan-events',failed_event)
        require(code==503 and body=={'status':'event_delivery_unconfirmed'},'Expected unconfirmed delivery')
        require(serving()==before,'Serving changed during Kafka outage')
        print('PASS: Kafka unavailable -> event HTTP 503; product, prediction and validation unchanged',flush=True)
    finally:
        subprocess.run(COMPOSE+['start','--wait','--wait-timeout','180','kafka'],check=True,timeout=210)
    require(subprocess.check_output(COMPOSE+['ps','-q','kafka'],text=True).strip()==cid,'Kafka container changed')
    # Check read-side readiness before attempting one new event; never resend
    # the unconfirmed outage event. Preserve the original count assertions.
    watermarks()
    # Allow the existing producer's connection to reconnect.
    time.sleep(3)
    send(make_event('barcode_scan','found',gtin14='00000105000011',recorded_nova=1))
    require(serving()==before,'Serving changed after Kafka recovery')
    def replay():
        offsets = watermarks()
        for p in range(3):
            n=sum(q==p for q,o in expected)
            require(offsets[p]==(0,n),'Unexpected Kafka record count')
        c=consumer(); observed={}
        try:
            c.assign([TopicPartition(TOPIC,p,0) for p in range(3)])
            deadline=time.monotonic()+30
            while len(observed)<len(expected) and time.monotonic()<deadline:
                msg=c.poll(1)
                if msg is None: continue
                require(not msg.error(),'Consumer error')
                coord=(msg.partition(),msg.offset()); e=validate_event(json.loads(msg.value()))
                require(coord not in observed and coord in expected and e==expected[coord] and msg.key().decode()==e['event_id'],'Replay mismatch')
                observed[coord]=e
            require(observed==expected,'Incomplete replay')
            return [{'partition':p,'offset':o,'event':e} for (p,o),e in sorted(observed.items())]
        finally: c.close()
    first=replay(); require(first==replay(),'Second replay mismatch')
    report=dict(experiment='I10.2c',topic=TOPIC,client_version=version('confluent-kafka'),
        acknowledged=len(expected),invalid_rejected=len(invalid),outage_http=503,outage_ms=ms,
        serving_unchanged=True,container_id=cid,verified_replay=True,
        partition_counts=dict(Counter(p for p,o in expected)),counts_by_type=dict(Counter(e['event_type'] for e in expected.values())),
        counts_by_status=dict(Counter(e['status'] for e in expected.values())),acknowledgements=acknowledgements,records=first,
        limitations=['Synthetic client-supplied event metadata, not trusted telemetry or automatic capture.',
        'One local controlled broker outage; HTTP 503 means delivery unconfirmed, not universal proof of absence.',
        'No automatic HTTP retries, consumer commits, authentication, durable outbox or end-to-end exactly-once guarantee.'])
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    with REPORT.open('x') as f: json.dump(report,f,indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('records','acknowledgements')},indent=2))
    print('SUCCESS: 16 acknowledged events, eight rejections, Kafka outage isolation and replay verified.')

if __name__=='__main__': main()
