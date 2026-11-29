"""I10.2b: generate synthetic Kafka events from actual local API responses.
No API modification, no database writes, no actual user activity.
"""
import argparse
from collections import Counter
from importlib.metadata import version
import json
from pathlib import Path
import time
from uuid import uuid4

from .scan_event_schema import make_event, validate_event
from src.integration.benchmark_i8_8_backend import FIXTURES, call, check, digest, health, require
from src.integration.catalogue_lookup import normalize_barcode

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'data/backend/streaming/i10_2b_api_events_report.json'
BOOTSTRAP = '127.0.0.1:9092'
# 7 existing barcode fixtures + alias and repeated absent = 9 scans;
# 4 existing model fixtures + OCR review and invalid OCR = 6 predictions.
ORDER = ['known','missing_nova','ambiguous','absent','checked_link','missing_english',
         'bad_barcode','known_alias','absent_repeat','milk','oil','cheese','biscuits',
         'ocr_review','ocr_invalid']
EXPECTED = Counter(found=5, not_found=2, ambiguous=1, invalid_barcode=1,
                   predicted=4, needs_review=1, invalid_ingredients=1)


def specification(name):
    if name == 'known_alias':
        return 'known', FIXTURES['known'] | {'path':'/products/000105000011'}
    if name == 'absent_repeat':
        return 'absent', FIXTURES['absent']
    if name == 'ocr_invalid':
        return None, {'path':'/predict','payload':{'ingredient_text':'=', 'source':'ocr','reviewed':True}}
    return name, FIXTURES[name]


def to_event(path, payload, code, body):
    """Construct only explicitly allowed analytics fields, never copy the full body."""
    status = body['status']
    if path.startswith('/products/'):
        codes = {'found':200,'not_found':404,'ambiguous':409,'invalid_barcode':400}
        require(status in codes and code == codes[status], 'Unexpected barcode response')
        key = normalize_barcode(path.rsplit('/',1)[-1])
        require(body.get('gtin14') == key, 'API/request GTIN mismatch')
        require((key is None) == (status == 'invalid_barcode'), 'Invalid barcode mismatch')
        nova = body['product']['recorded_nova'] if status == 'found' else None
        if status == 'found':
            require(body['product']['gtin14'] == key, 'Product GTIN mismatch')
        return make_event('barcode_scan', status, gtin14=key, recorded_nova=nova)
    require(path == '/predict' and isinstance(payload,dict), 'Unexpected API request')
    codes = {'predicted':200,'needs_review':400,'invalid_ingredients':400}
    require(status in codes and code == codes[status], 'Unexpected prediction response')
    source = payload.get('source','manual')
    if status == 'predicted':
        require(body.get('input_source') == source, 'Prediction source mismatch')
        nova = body['predicted_nova']
    else:
        require(not {'predicted_nova','confidence','class_probabilities'} & body.keys(), 'Withheld text returned prediction')
        nova = None
    return make_event('nova_prediction', status, predicted_nova=nova, input_source=source)


def self_test():
    key='00000105000011'
    e=to_event('/products/000105000011',None,200,{'status':'found','gtin14':key,'product':{'gtin14':key,'recorded_nova':1,'ingredients_raw':'not copied'}})
    assert e['gtin14']==key and e['recorded_nova']==1 and 'ingredients_raw' not in e
    e=to_event('/products/abc123',None,400,{'status':'invalid_barcode','gtin14':None})
    assert e['gtin14'] is None
    e=to_event('/predict',{'ingredient_text':'Milk'},200,{'status':'predicted','input_source':'manual','predicted_nova':1})
    assert e['predicted_nova']==1 and e['recorded_nova'] is None and 'ingredient_text' not in e
    e=to_event('/predict',{'source':'ocr'},400,{'status':'needs_review'})
    assert e['input_source']=='ocr' and e['predicted_nova'] is None
    for args in [('/products/'+key,None,200,{'status':'found','gtin14':'bad'}),
                 ('/predict',{},400,{'status':'needs_review','predicted_nova':1}),
                 ('/predict',{},200,{'status':'predicted','input_source':'ocr','predicted_nova':1}),
                 ('/products/'+key,None,503,{'status':'database_unavailable'})]:
        try:
            to_event(*args)
        except RuntimeError:
            continue
        raise AssertionError('Unexpected response accepted')
    assert len(ORDER)==15 and sum(EXPECTED.values())==15
    print('PASS: event mapping self-tests (four positive, four negative)',flush=True)


def collect():
    health()
    code,spec,_=call('/openapi.json')
    require(code==200 and spec['info']['version']=='0.3.0','Expected API version 0.3.0')
    rows=[]
    hashes={}
    for name in ORDER:
        baseline, f=specification(name)
        payload=f.get('payload')
        code,body,ms=call(f['path'],payload)
        if baseline is None:
            require(code==400 and body.get('status')=='invalid_ingredients','Unexpected OCR rejection')
        else:
            check(baseline,code,body,hashes.get(baseline))
        if name in ('known','absent'):
            hashes[name]=digest(body)
        event=to_event(f['path'],payload,code,body)
        rows.append({'case':name,'http':code,'http_ms':ms,'event':event})
        print(f"PASS: {name}: HTTP {code}, {event['status']}",flush=True)
    events=[r['event'] for r in rows]
    require(Counter(e['status'] for e in events)==EXPECTED,'Unexpected outcome distribution')
    require(Counter(e['event_type'] for e in events)==Counter(barcode_scan=9,nova_prediction=6),'Unexpected event types')
    require(len({e['event_id'] for e in events})==15,'Duplicate event IDs')
    health()
    print('PASS: 15 live API responses mapped to synthetic events; health unchanged',flush=True)
    return rows


def publish_and_verify(events):
    from confluent_kafka import Producer, Consumer, TopicPartition, libversion
    from confluent_kafka.admin import AdminClient, NewTopic
    admin=AdminClient({'bootstrap.servers':BOOTSTRAP,'socket.timeout.ms':5000})
    brokers=admin.list_topics(timeout=10).brokers
    require(len(brokers)==1 and [(b.host,b.port) for b in brokers.values()]==[('127.0.0.1',9092)],'Unexpected broker metadata')
    topic='food-scan-api-'+uuid4().hex[:12]
    admin.create_topics([NewTopic(topic,num_partitions=3,replication_factor=1,
        config={'retention.ms':'86400000','min.insync.replicas':'1'})],operation_timeout=10,request_timeout=15)[topic].result(timeout=20)
    print('Topic:',topic,flush=True)
    meta=admin.list_topics(topic=topic,timeout=10).topics[topic]
    require(meta.error is None and set(meta.partitions)=={0,1,2} and all(p.error is None and len(p.replicas)==1 for p in meta.partitions.values()),'Unexpected topic metadata')
    expected={(i%3,i//3):e for i,e in enumerate(events)}
    delivered={}; errors=[]
    def ack(err,msg):
        if err is not None:
            errors.append(str(err))
        else:
            key=msg.key().decode()
            if key in delivered:
                errors.append('Duplicate acknowledgement key')
            delivered[key]=(msg.partition(),msg.offset())
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':15000})
    for (p,o),e in expected.items():
        validate_event(e)
        producer.produce(topic,partition=p,key=e['event_id'].encode(),value=json.dumps(e,sort_keys=True,separators=(',',':')).encode(),on_delivery=ack)
    require(producer.flush(20)==0 and not errors,f'Producer delivery failure: {errors}')
    require(delivered=={e['event_id']:coord for coord,e in expected.items()},'Delivery coordinate mismatch')
    print('PASS: 15 acknowledged events, five per partition',flush=True)

    def read():
        consumer=Consumer({'bootstrap.servers':BOOTSTRAP,'group.id':'api-pilot-'+uuid4().hex,
            'enable.auto.commit':False,'enable.auto.offset.store':False,'auto.offset.reset':'error','allow.auto.create.topics':False})
        observed={}
        try:
            for p in range(3):
                require(consumer.get_watermark_offsets(TopicPartition(topic,p),timeout=10)==(0,5),'Unexpected offsets')
            consumer.assign([TopicPartition(topic,p,0) for p in range(3)])
            deadline=time.monotonic()+30
            while len(observed)<len(expected) and time.monotonic()<deadline:
                msg=consumer.poll(1)
                if msg is None: continue
                require(not msg.error(),f'Consumer error: {msg.error()}')
                coord=(msg.partition(),msg.offset())
                event=validate_event(json.loads(msg.value()))
                require(coord in expected and coord not in observed and event==expected[coord] and msg.key().decode()==event['event_id'],'Message mismatch')
                observed[coord]=event
            require(observed==expected,'Incomplete consumer read')
        finally:
            consumer.close()
        return [{'partition':p,'offset':o,'event':e} for (p,o),e in sorted(observed.items())]
    first=read(); second=read()
    require(first==second,'Replay mismatch')
    print('PASS: native consumer and replay verified all 15 API-derived events',flush=True)
    lv=libversion()
    return {'topic':topic,'client_version':version('confluent-kafka'),'librdkafka_version':lv[0] if isinstance(lv,tuple) else lv,
            'partition_counts':dict(Counter(r['partition'] for r in first)), 'records':first,'verified_replay':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    self_test()
    if args.self_test: return
    require(not REPORT.exists(),'Report exists; preserve before running again')
    start=time.perf_counter()
    rows=collect()
    kafka=publish_and_verify([r['event'] for r in rows])
    health()
    report={'experiment':'I10.2b','api_version':'0.3.0','event_count':len(rows),'origin':'synthetic',
            'counts_by_type':dict(Counter(r['event']['event_type'] for r in rows)),
            'counts_by_status':dict(Counter(r['event']['status'] for r in rows)),
            'api_cases':rows,**kafka,'elapsed_seconds':time.perf_counter()-start,
            'limitations':['Controlled local requests; no actual users or Android.',
                           'Publisher is the simulator, not FastAPI. No automatic event capture.',
                           'Healthy dependencies only; no outage, durability or throughput claim.',
                           'Explicit round-robin partitioning, replay from offset zero, no consumer offset commits.',
                           'Version 1 events do not correlate scans and predictions.']}
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    with REPORT.open('x') as f:
        json.dump(report,f,indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('records','api_cases')},indent=2))
    print('Report:',REPORT.relative_to(ROOT))
    print('SUCCESS: 15 actual API responses published as synthetic Kafka events and replay verified.')

if __name__=='__main__':
    main()
