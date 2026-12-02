"""I11.2: fixed local API requests -> explicitly synthetic analytics; no mobile telemetry."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
import sys
from . import local_demo as local
from src.streaming.scan_event_schema import make_event, validate_event
from src.streaming.streaming_worker import atomic_json, initialize, decisions, snapshot_for, latest
from src.streaming.test_i10_3c1_validate_dedup import canonical, classify
from src.streaming.benchmark_i10_6c1_burst import publish, run_worker, watermarks
from src.streaming.analytics_db_access import reader_connection, load_snapshot

require = local.require
KNOWN = '00000105000011'
MISSING_NOVA = '00000105000059'
# name, barcode, HTTP, status, normalized barcode, recorded NOVA
LOOKUPS = [('known', KNOWN, 200, 'found', KNOWN, 1),
           ('alias', '000105000011', 200, 'found', KNOWN, 1),
           ('missing_nova', MISSING_NOVA, 200, 'found', MISSING_NOVA, None),
           ('absent', '99999999990017', 404, 'not_found', '99999999990017', None),
           ('ambiguous', '00059527070430', 409, 'ambiguous', '00059527070430', None),
           ('invalid_barcode', 'abc123', 400, 'invalid_barcode', None, None)]
# name, source, reviewed, text, HTTP, status
PREDICTIONS = [('manual_milk','manual',False,'Milk',200,'predicted'),
               ('reviewed_ocr','ocr',True,'Milk',200,'predicted'),
               ('unreviewed_ocr','ocr',False,'Milk',400,'invalid_ingredients'),
               ('ocr_needs_review','ocr',True,'aoa',400,'needs_review')]
EXPECTED_STATUS = sorted([['synthetic','barcode_scan',s,n] for s,n in [('found',3),('not_found',1),('ambiguous',1),('invalid_barcode',1)]] +
                         [['synthetic','nova_prediction',s,n] for s,n in [('predicted',2),('invalid_ingredients',1),('needs_review',1)]])
EXPECTED_NOVA = [['synthetic','predicted',1,2],['synthetic','recorded',0,1],['synthetic','recorded',1,2]]
EXPECTED_PRODUCTS = [['synthetic',KNOWN,2],['synthetic',MISSING_NOVA,1]]


def contract(get):
    code, spec = get('/openapi.json',None)
    require(code==200 and spec['info']['version']=='0.3.0','Expected API 0.3.0')
    code, health = get('/health',None)
    require(code==200 and health.get('status')=='ok','Database health failed')


def collect(get=local.fetch, verbose=True):
    contract(get)
    rows=[]; known=None
    for name, barcode, http, status, gtin, nova in LOOKUPS:
        code,b=get('/products/'+barcode,None)
        require(code==http and b.get('status')==status and 'gtin14' in b and b['gtin14']==gtin,name+': unexpected lookup contract')
        if status=='found':
            p=b.get('product',{})
            require(p.get('gtin14')==gtin and 'recorded_nova' in p and p['recorded_nova']==nova and b.get('matching_rows')==1,name+': product mismatch')
            require('predicted_nova' not in b and 'predicted_nova' not in p,name+': unexpected automatic prediction')
            if name=='known': known=p
            if name=='alias': require(p==known,'Alias product differs')
        else:
            require('product' not in b,name+': unexpected product')
            if name=='ambiguous': require(b.get('matching_rows')==2,'Ambiguous count mismatch')
        event=make_event('barcode_scan',status,gtin14=gtin,recorded_nova=nova)
        rows.append({'case':name,'http':code,'event':event})
    for name,source,reviewed,text,http,status in PREDICTIONS:
        code,b=get('/predict',{'ingredient_text':text,'source':source,'reviewed':reviewed})
        require(code==http and b.get('status')==status,name+': prediction status mismatch')
        if status=='predicted':
            require(b.get('predicted_nova')==1 and b.get('prediction_mode')=='original' and b.get('input_source')==source and 'recorded_nova' not in b,name+': model contract mismatch')
            probs=b.get('class_probabilities',{})
            require(set(probs)=={f'NOVA {i}' for i in range(1,5)} and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=100 for v in probs.values()) and abs(sum(probs.values())-100)<=.05 and probs['NOVA 1']==max(probs.values()),name+': class scores invalid')
            require(type(b.get('confidence')) in (int,float) and abs(b['confidence']-probs['NOVA 1'])<=.02,name+': confidence mismatch')
        else:
            require(not {'predicted_nova','class_probabilities','confidence'} & b.keys(),name+': withheld prediction leaked')
        rows.append({'case':name,'http':code,'event':make_event('nova_prediction',status,predicted_nova=1 if status=='predicted' else None,input_source=source)})
    # Fixed common synthetic timestamp; not a measure of individual API event times.
    ts=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
    for r in rows:
        r['event']['event_time']=ts
        validate_event(r['event'])
        if verbose: print('API:',r['case'],r['http'],r['event']['status'],flush=True)
    require(len({r['event']['event_id'] for r in rows})==10,'Event IDs not unique')
    return rows,known


def fixture(rows):
    require(len(rows)==10,'Expected ten API cases')
    events=[validate_event(r['event']) for r in rows]
    require(len({e['event_id'] for e in events})==10,'Unexpected duplicate before injection')
    records=[]
    for i,e in enumerate(events+[events[0],None]):
        key=e['event_id'].encode() if e else b'bad'
        val=canonical(e).encode() if e else b'{broken'
        records.append(dict(partition=i%3,offset=i//3,reason='valid' if e else 'invalid_json',event=e,key_hex=key.hex(),value_hex=val.hex()))
    return records


def oracle(records,topic):
    rows=[]
    for r in records:
        reason,payload,eid,ts=classify(bytes.fromhex(r['key_hex']),bytes.fromhex(r['value_hex']))
        require(reason==r['reason'] and (json.loads(payload) if payload else None)==r['event'],'Fixture classification mismatch')
        rows.append(dict(topic=topic,partition=r['partition'],offset=r['offset'],reason=reason,event_json=payload,event_id=eid,event_time_text=ts))
    parsed,offsets,events=decisions(rows,topic)
    obj,changed=snapshot_for(topic,1,parsed,offsets,events,[])
    m=obj['snapshot']['metadata']; t=obj['snapshot']['tables']
    require(changed and offsets==[4,4,4] and tuple(m[k] for k in ('received','rejected','duplicates','history_count','finalized_events','pending_events'))==(12,1,1,10,0,10),'Unexpected snapshot totals')
    require(t==dict(status_counts=EXPECTED_STATUS,nova_counts=EXPECTED_NOVA,product_counts=EXPECTED_PRODUCTS,minute_counts=[]),'Unexpected independent aggregate oracle')
    return obj


def run():
    env=local.spark_env()
    # Existing benchmark worker helper inherits the environment, including Java 17.
    os.environ.update({k:env[k] for k in ('JAVA_HOME','PATH','SPARK_LOCAL_IP','PYSPARK_PYTHON')})
    rows,known=collect()
    directory,topic=initialize(False)
    records=fixture(rows); expected=oracle(records,topic)
    atomic_json(directory/'integrated_api_cases.json',rows)
    atomic_json(directory/'integrated_fixture.json',records)
    atomic_json(directory/'integrated_expected.json',expected)
    ack,_,end=publish(directory,topic,records,expected)
    print('ACK:',json.dumps(ack),flush=True)
    timing=run_worker(directory,topic,end)
    count,obj=latest(directory,topic)
    require(count==1 and obj==expected,'Exact local snapshot mismatch')
    cycles=[json.loads(p.read_text()) for p in sorted(directory.glob('cycle_*.json'))]
    require(len(cycles)==2 and [c['cycle'] for c in cycles]==[1,2],'Unexpected cycle count')
    c1,c2=cycles
    require(c1['changed'] is True and c1['publication']['inserted'] is True and c1['validation']['input_rows']==12 and c2['changed'] is False and c2['publication']['inserted'] is False and all(c2[k]['input_rows']==0 for k in ('validation','history','windows')),'Expected one publication and idle cycle')
    require(all(c['metadata']==expected['snapshot']['metadata'] and c['publication']['reader_exact_match'] is True and c['publication']['sha256']==expected['sha256'] and all(c[k]['late_drops']==0 for k in ('validation','history','windows')) for c in cycles),'Cycle reconciliation mismatch')
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        rid=expected['snapshot']['metadata']['run_id']
        require(conn.execute('SELECT run_id FROM analytics.pipeline_runs WHERE topic=%s ORDER BY run_id',(topic,)).fetchall()==[(rid,)],'Unexpected database revisions')
        require(load_snapshot(conn,rid)==expected['snapshot'],'Exact database snapshot mismatch')
    require(watermarks(topic)==[[0,4]]*3,'Unexpected final Kafka offsets')
    # Confirm serving still works after analytics; do not map these probes to events.
    local.smoke()
    code,b=local.fetch('/products/'+KNOWN,None)
    require(code==200 and b.get('product')==known,'Lookup changed after analytics')
    summary=dict(experiment='I11.2',topic=topic,api_cases=10,origin='synthetic',acknowledged=ack['acknowledged'],metadata=obj['snapshot']['metadata'],tables=obj['snapshot']['tables'],snapshot_sha256=obj['sha256'],publication_backlog_after=[0,0,0],exact_db_match=True,one_revision=True,serving_smoke_after=True,lookup_unchanged=True,worker_timing=timing)
    atomic_json(directory/'integrated_demo_summary.json',summary)
    print('RESULT:',json.dumps(summary),flush=True)
    print('SUCCESS: API-derived synthetic analytics and post-stream serving verified; report:',directory/'integrated_demo_summary.json',flush=True)


def mock(path,body):
    if path=='/openapi.json': return 200,{'info':{'version':'0.3.0'}}
    if path=='/health': return 200,{'status':'ok'}
    if path.startswith('/products/'):
        _,_,http,status,gtin,nova=next(x for x in LOOKUPS if x[1]==path.rsplit('/',1)[1])
        b=dict(status=status,gtin14=gtin,matching_rows=1 if status=='found' else 2 if status=='ambiguous' else 0)
        if status=='found': b['product']=dict(gtin14=gtin,recorded_nova=nova,ingredients_raw='not copied')
        return http,b
    _,source,_,_,http,status=next(x for x in PREDICTIONS if (x[1],x[2],x[3])==(body['source'],body['reviewed'],body['ingredient_text']))
    b={'status':status}
    if status=='predicted': b.update(predicted_nova=1,prediction_mode='original',input_source=source,confidence=96.84,class_probabilities={'NOVA 1':96.84,'NOVA 2':1.71,'NOVA 3':1.22,'NOVA 4':.23})
    return http,b


def self_test():
    rows,_=collect(mock,False); records=fixture(rows)
    oracle(records,'food-scan-live-123456abcdef')
    require('ingredients_raw' not in json.dumps(rows) and 'ingredient_text' not in json.dumps(rows),'Raw payload copied')
    for target,change in [('/products/'+KNOWN,{'product':{}}),('/products/'+MISSING_NOVA,{'gtin14':'wrong'}),('/predict',{'predicted_nova':4})]:
        def broken(path,body):
            c,b=mock(path,body)
            return c,b|change if path==target else b
        try:collect(broken,False)
        except RuntimeError:pass
        else:raise RuntimeError('Negative contract accepted')
    records[-1]['reason']='valid'
    try:oracle(records,'food-scan-live-123456abcdef')
    except RuntimeError:pass
    else:raise RuntimeError('Malformed delivery accepted')
    print('PASS: ten mocked API cases, minimal synthetic mapping, exact 12-delivery oracle and four negative checks; no live services contacted.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--run',action='store_true');a=p.parse_args()
    try: self_test() if a.self_test else run()
    except Exception as e:
        # Avoid logging raw HTTP bodies or credentials; existing worker log remains local.
        print('FAILED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
