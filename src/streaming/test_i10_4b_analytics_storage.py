"""I10.4b: verify a bounded I10.4a Parquet snapshot and publish it atomically.
Run --export with .venv (Spark); --publish with .venv-integration (Psycopg).
No writes to catalogue or Kafka; synthetic pilot only.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import time

from .scan_event_schema import FIELDS, validate_event

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'data/backend/streaming'
SOURCE = BASE / 'i10_4a_historical_pipeline_report.json'
EXPORT = BASE / 'i10_4b_analytics_snapshot.json'
REPORT = BASE / 'i10_4b_analytics_storage_report.json'
META = ('run_id','topic','source_sha256','received','rejected','duplicates','history_count','finalized_events','pending_events')
TABLES = {
    'status_counts': ('origin','event_type','status','event_count'),
    'nova_counts': ('origin','label_source','nova_group','event_count'),
    'product_counts': ('origin','gtin14','event_count'),
    'minute_counts': ('window_start_epoch','window_end_epoch','origin','event_type','status','event_count'),
}


def require(ok, msg):
    if not ok: raise RuntimeError(msg)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',',':'), allow_nan=False).encode()).hexdigest()


def save(path, obj):
    data=json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n'
    if path.exists():
        require(json.loads(path.read_text())==obj, f'Existing file differs; preserve {path}')
        return
    with path.open('x') as f: f.write(data)


def count_rows(counter):
    return [list(k)+[v] for k,v in sorted(counter.items())]


def valid_snapshot_identity(run_id, topic):
    old=re.fullmatch(r'i10_4a_history_([0-9a-f]{12})',run_id)
    new=re.fullmatch(r'i10_6_stream_([0-9a-f]{12})_r([0-9]{6})',run_id)
    match=old or new
    return bool(match and (not new or int(new.group(2))>0) and topic=='food-scan-live-'+match.group(1))


def build_snapshot(events, windows, meta):
    require(set(meta)==set(META),'Unexpected metadata')
    require(valid_snapshot_identity(meta['run_id'],meta['topic']), 'Invalid snapshot identity')
    require(re.fullmatch(r'[0-9a-f]{64}',meta['source_sha256']), 'Invalid source digest')
    require(all(type(meta[k]) is int and meta[k]>=0 for k in META[3:]), 'Invalid totals')
    require(meta['received']==meta['rejected']+meta['duplicates']+meta['history_count'], 'Delivery reconciliation failed')
    require(meta['history_count']==meta['finalized_events']+meta['pending_events']==len(events), 'History reconciliation failed')
    status=Counter(); nova=Counter(); product=Counter(); all_windows=Counter(); ids=set()
    for e in events:
        validate_event(e)
        require(e['event_id'] not in ids,'Duplicate history ID'); ids.add(e['event_id'])
        origin,kind,s=e['origin'],e['event_type'],e['status']
        status[origin,kind,s]+=1
        if s=='found':
            nova[origin,'recorded',e['recorded_nova'] or 0]+=1
            product[origin,e['gtin14']]+=1
        elif s=='predicted': nova[origin,'predicted',e['predicted_nova']]+=1
        start=int(datetime.fromisoformat(e['event_time'].replace('Z','+00:00')).timestamp())//60*60
        all_windows[start,start+60,origin,kind,s]+=1
    seen={}
    for r in windows:
        key=tuple(r[k] for k in TABLES['minute_counts'][:-1]); n=r['event_count']
        require(key not in seen and type(n) is int and n>0 and all_windows.get(key)==n,'Invalid finalized group')
        seen[key]=n
    require(sum(seen.values())==meta['finalized_events'],'Finalized count mismatch')
    snapshot={'metadata':meta,'tables':{'status_counts':count_rows(status),'nova_counts':count_rows(nova),
        'product_counts':count_rows(product),'minute_counts':count_rows(seen)}}
    validate_snapshot(snapshot)
    return snapshot


def validate_snapshot(s):
    m=s['metadata']; t=s['tables']
    require(set(s)=={'metadata','tables'} and set(m)==set(META) and set(t)==set(TABLES),'Snapshot shape mismatch')
    require(valid_snapshot_identity(m['run_id'],m['topic']) and re.fullmatch(r'[0-9a-f]{64}',m['source_sha256']), 'Snapshot provenance mismatch')
    require(all(type(m[k]) is int and m[k]>=0 for k in META[3:]),'Bad metadata counts')
    require(m['received']==m['rejected']+m['duplicates']+m['history_count'] and m['history_count']==m['finalized_events']+m['pending_events'],'Snapshot totals mismatch')
    for name,cols in TABLES.items():
        rows=t[name]
        require(all(len(r)==len(cols) and type(r[-1]) is int and r[-1]>0 for r in rows),'Invalid table rows: '+name)
        require(len({tuple(r[:-1]) for r in rows})==len(rows),'Duplicate aggregate key: '+name)
        require(rows==sorted(rows),'Unsorted snapshot rows')
    from .scan_event_schema import LOOKUP, PREDICT, valid_gtin14
    def valid_status(origin,kind,status):
        return origin=='synthetic' and ((kind=='barcode_scan' and status in LOOKUP) or (kind=='nova_prediction' and status in PREDICT))
    require(all(valid_status(*r[:3]) for r in t['status_counts']),'Invalid status group')
    require(all(r[0]=='synthetic' and r[1] in ('recorded','predicted') and type(r[2]) is int and (0 if r[1]=='recorded' else 1)<=r[2]<=4 for r in t['nova_counts']),'Invalid NOVA group')
    require(all(r[0]=='synthetic' and valid_gtin14(r[1]) for r in t['product_counts']),'Invalid product group')
    require(all(type(r[0]) is int and type(r[1]) is int and r[0]%60==0 and r[1]==r[0]+60 and valid_status(*r[2:5]) for r in t['minute_counts']),'Invalid minute group')
    status={tuple(r[:3]):r[-1] for r in t['status_counts']}
    found=status.get(('synthetic','barcode_scan','found'),0); pred=status.get(('synthetic','nova_prediction','predicted'),0)
    require(sum(status.values())==m['history_count'],'Status total mismatch')
    require(sum(r[-1] for r in t['product_counts'])==found,'Product total mismatch')
    for source,n in [('recorded',found),('predicted',pred)]:
        require(sum(r[-1] for r in t['nova_counts'] if r[1]==source)==n,'NOVA total mismatch')
    minute=Counter()
    for r in t['minute_counts']: minute[tuple(r[2:5])]+=r[-1]
    require(sum(minute.values())==m['finalized_events'] and all(n<=status.get(k,0) for k,n in minute.items()),'Minute total mismatch')


def source_reference():
    raw=SOURCE.read_bytes(); r=json.loads(raw)
    require(r['experiment']=='I10.4a' and r['passed'] is True and r['no_input_rerun_unchanged'] is True,'Need successful I10.4a report')
    run=(ROOT/r['pilot_output']).resolve()
    require(run.parent==BASE.resolve() and re.fullmatch(r'i10_4a_history_[0-9a-f]{12}',run.name),'Unexpected pilot directory')
    m=dict(run_id=run.name,topic=r['topic'],source_sha256=hashlib.sha256(raw).hexdigest(),received=r['records_received'],
        rejected=sum(n for k,n in r['validation_counts'].items() if k!='valid'),duplicates=r['duplicate_deliveries_removed'],
        history_count=r['history_count'],finalized_events=r['finalized_events'],pending_events=r['pending_events'])
    require(tuple(m[k] for k in META[3:])==(28,6,3,19,10,9),'Not the verified 28-record pilot')
    return r,run,m


def export():
    from pyspark.sql import SparkSession,functions as F
    from .test_i10_4a_historical_pipeline import verify_history,verify_windows,expected_windows
    from .test_i10_3c1_validate_dedup import verify_validation
    r,run,m=source_reference(); records=sum([json.loads((run/f'wave_{i}.json').read_text()) for i in (1,2,3)],[])
    require(len(records)==28,'Missing fixture records')
    spark=(SparkSession.builder.appName('FoodFacts-I10.4b-export').master('local[2]')
           .config('spark.driver.memory','2g').config('spark.sql.session.timeZone','UTC').getOrCreate())
    try:
        require(spark.version=='4.1.4','Unexpected Spark version')
        decisions=spark.read.parquet(str(run/'validated')).limit(29).collect()
        require(verify_validation(decisions,records,r['topic'])==r['validation_counts'],'Validation mismatch')
        history=(spark.read.parquet(str(run/'history')).withColumn('timestamp_check',F.date_format('event_ts',"yyyy-MM-dd'T'HH:mm:ss.SSS'Z'")).limit(20).collect())
        events=verify_history(history,records,r['topic'])
        windows=[x.asDict() for x in spark.read.parquet(str(run/'finalized')).limit(7).collect()]
        anchor=datetime.fromisoformat(r['anchor_utc'].replace('Z','+00:00'))
        require(verify_windows(windows,expected_windows(events,anchor,True))==10,'Window mismatch')
        require(Counter(e['event_type'] for e in events.values())==r['counts_by_type'],'Type mismatch')
        require(Counter(e['status'] for e in events.values())==r['counts_by_status'],'Status mismatch')
        snapshot=build_snapshot(list(events.values()),windows,m)
        save(EXPORT,{'snapshot':snapshot,'sha256':digest(snapshot)})
        print('PASS: 28 decisions, 19 historical events and six finalized groups reverified')
        print('PASS: snapshot exported:',EXPORT.relative_to(ROOT))
        print(json.dumps(snapshot,indent=2))
    finally: spark.stop()

DDL = [
    'CREATE SCHEMA IF NOT EXISTS analytics',
    '''CREATE TABLE IF NOT EXISTS analytics.pipeline_runs (
        run_id text PRIMARY KEY, topic text NOT NULL, source_sha256 text NOT NULL, snapshot_sha256 text NOT NULL,
        received bigint NOT NULL CHECK(received>=0), rejected bigint NOT NULL CHECK(rejected>=0), duplicates bigint NOT NULL CHECK(duplicates>=0),
        history_count bigint NOT NULL CHECK(history_count>=0), finalized_events bigint NOT NULL CHECK(finalized_events>=0), pending_events bigint NOT NULL CHECK(pending_events>=0),
        CHECK(received=rejected+duplicates+history_count), CHECK(history_count=finalized_events+pending_events))''',
    '''CREATE TABLE IF NOT EXISTS analytics.status_counts (
        run_id text REFERENCES analytics.pipeline_runs(run_id), origin text, event_type text, status text,
        event_count bigint NOT NULL CHECK(event_count>0), PRIMARY KEY(run_id,origin,event_type,status))''',
    '''CREATE TABLE IF NOT EXISTS analytics.nova_counts (
        run_id text REFERENCES analytics.pipeline_runs(run_id), origin text, label_source text CHECK(label_source IN ('recorded','predicted')),
        nova_group integer CHECK(nova_group BETWEEN 0 AND 4 AND (label_source='recorded' OR nova_group>0)),
        event_count bigint NOT NULL CHECK(event_count>0), PRIMARY KEY(run_id,origin,label_source,nova_group))''',
    '''CREATE TABLE IF NOT EXISTS analytics.product_counts (
        run_id text REFERENCES analytics.pipeline_runs(run_id), origin text, gtin14 text CHECK(gtin14 ~ '^[0-9]{14}$'),
        event_count bigint NOT NULL CHECK(event_count>0), PRIMARY KEY(run_id,origin,gtin14))''',
    '''CREATE TABLE IF NOT EXISTS analytics.minute_counts (
        run_id text REFERENCES analytics.pipeline_runs(run_id), window_start_epoch bigint, window_end_epoch bigint,
        origin text, event_type text, status text, event_count bigint NOT NULL CHECK(event_count>0),
        CHECK(window_start_epoch%60=0 AND window_end_epoch=window_start_epoch+60),
        PRIMARY KEY(run_id,window_start_epoch,window_end_epoch,origin,event_type,status))''',
]


def readback(conn,s,sha):
    m=s['metadata']; rid=m['run_id']; meta_cols=','.join(META)+',snapshot_sha256'
    actual=conn.execute(f'SELECT {meta_cols} FROM analytics.pipeline_runs WHERE run_id=%s',(rid,)).fetchall()
    require(actual==[tuple(m[k] for k in META)+(sha,)],'Run metadata conflict')
    for name,cols in TABLES.items():
        actual=conn.execute(f"SELECT {','.join(cols)} FROM analytics.{name} WHERE run_id=%s",(rid,)).fetchall()
        require(sorted(actual)==[tuple(r) for r in s['tables'][name]], 'Database row mismatch: '+name)


def publish_once(conn,s,sha):
    m=s['metadata']; rid=m['run_id']
    # Transaction-scoped lock prevents competing pilot publishers from interleaving.
    conn.execute('SELECT pg_advisory_xact_lock(10402)')
    for ddl in DDL: conn.execute(ddl)
    old=conn.execute('SELECT snapshot_sha256 FROM analytics.pipeline_runs WHERE run_id=%s',(rid,)).fetchone()
    if old is None:
        conn.execute(f"INSERT INTO analytics.pipeline_runs ({','.join(META)},snapshot_sha256) VALUES ({','.join(['%s']*(len(META)+1))})",tuple(m[k] for k in META)+(sha,))
        for name,cols in TABLES.items():
            with conn.cursor() as cur:
                cur.executemany(f"INSERT INTO analytics.{name} (run_id,{','.join(cols)}) VALUES ({','.join(['%s']*(len(cols)+1))})",[(rid,*row) for row in s['tables'][name]])
    else: require(old[0]==sha,'Conflicting existing run; no overwrite')
    readback(conn,s,sha)
    return old is None


def publish():
    import psycopg
    require(not REPORT.exists(),'Preserve completed report; no need to publish again')
    wrapper=json.loads(EXPORT.read_text()); s=wrapper['snapshot']; sha=wrapper['sha256']; validate_snapshot(s)
    require(digest(s)==sha,'Snapshot SHA mismatch')
    r,run,m=source_reference(); require(m==s['metadata'],'Snapshot source mismatch')
    require({x[2]:x[-1] for x in s['tables']['status_counts']}==r['counts_by_status'],'Status reference mismatch')
    require(len(s['tables']['minute_counts'])==r['finalized_groups'],'Window group reference mismatch')
    # Existing local admin is used only for pilot provisioning/publication.
    from src.integration.api_db_access import read_password
    kw=dict(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',password=read_password(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,options='-c statement_timeout=10000 -c lock_timeout=5000')
    def catalogue_probe(conn):
        rows=conn.execute("SELECT record_id,gtin14,product_name,recorded_nova FROM catalogue.off_products WHERE gtin14 IN (%s,%s) ORDER BY record_id",('00000105000011','00059527070430')).fetchall()
        require(Counter(x[1] for x in rows)=={'00000105000011':1,'00059527070430':2},'Catalogue fixture mismatch')
        return rows
    with psycopg.connect(**kw) as conn: before=catalogue_probe(conn)
    start=time.monotonic()
    with psycopg.connect(**kw) as conn: inserted=publish_once(conn,s,sha)
    first=time.monotonic()-start
    print('PASS: committed snapshot; all stored rows matched',flush=True)
    start=time.monotonic()
    with psycopg.connect(**kw) as conn: require(not publish_once(conn,s,sha),'Repeat inserted a second run')
    second=time.monotonic()-start
    with psycopg.connect(**kw) as conn:
        readback(conn,s,sha); require(catalogue_probe(conn)==before,'Catalogue fixtures changed')
    result=dict(experiment='I10.4b',metadata=m,snapshot_sha256=sha,first_publication_inserted=inserted,
                row_counts={'pipeline_runs':1,**{k:len(v) for k,v in s['tables'].items()}},
                first_transaction_seconds=first,repeat_transaction_seconds=second,repeat_unchanged=True,
                catalogue_fixtures_unchanged=True,passed=True,
                limitations=['Immutable bounded synthetic snapshot; not a streaming JDBC sink or continuously refreshed database.',
                'Existing local administrator used for provisioning and publication; dashboard reader role pending.',
                'Exact scoped readback and repeat verification, not concurrent writer or crash testing.'])
    save(REPORT,result); print(json.dumps(result,indent=2)); print('SUCCESS: analytics snapshot published, exact readback and idempotent repeat verified; catalogue fixtures unchanged.')


def self_test():
    from .test_i10_4a_historical_pipeline import plan,expected_history,expected_windows
    anchor,waves=plan(); events=expected_history(sum(waves,[])); counts=expected_windows(events,anchor,True)
    rows=[dict(zip(TABLES['minute_counts'],(*k,n))) for k,n in counts.items()]
    m=dict(zip(META,('i10_4a_history_123456abcdef','food-scan-live-123456abcdef','a'*64,28,6,3,19,10,9)))
    s=build_snapshot(list(events.values()),rows,m)
    require(len(s['tables']['minute_counts'])==6,'Expected six windows')
    require(sum(x[-1] for x in s['tables']['nova_counts'] if x[1]=='predicted')==3,'Expected three predicted labels')
    require(sum(x[-1] for x in s['tables']['product_counts'])==6,'Expected six found scans')
    require(digest(json.loads(json.dumps(s)))==digest(s),'Digest roundtrip mismatch')
    for mutation in ('history','window','duplicate','status'):
        try:
            if mutation=='history': build_snapshot(list(events.values())[:-1],rows,m)
            elif mutation=='window': build_snapshot(list(events.values()),rows[:-1],m)
            elif mutation=='duplicate': build_snapshot(list(events.values())+[next(iter(events.values()))],rows,m)
            else:
                bad=json.loads(json.dumps(s)); bad['tables']['status_counts'][0][-1]+=1; validate_snapshot(bad)
        except RuntimeError: pass
        else: raise RuntimeError('Negative test failed: '+mutation)
    print('PASS: snapshot reconciliation, aggregate keys, digest and four negative checks')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); group=parser.add_mutually_exclusive_group(required=True)
    for mode in ('self-test','export','publish'): group.add_argument('--'+mode,action='store_true')
    args=parser.parse_args()
    if args.self_test: self_test()
    elif args.export: export()
    else: publish()
