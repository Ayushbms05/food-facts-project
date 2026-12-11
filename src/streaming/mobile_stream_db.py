"""Fixture-only PostgreSQL aggregate snapshots; no Kafka or raw event writes."""
from collections import Counter
from datetime import datetime
import re
from .mobile_event_schema import LOOKUP, PREDICT
from .mobile_stream_history import TOPIC_PATTERN, digest
from .mobile_stream_dedup import MAX_ROWS
from .mobile_stream_aggregation import totals

SCHEMA = 'analytics_v2_fixture'
MARKER = 'IngrediScope P2.2e fixture-only aggregate storage v1'
CATEGORIES = {'requests': {'all'}, 'event_type': {'barcode_scan','nova_prediction'},
              'lookup_status': LOOKUP, 'prediction_status': PREDICT,
              'input_source': {'manual','ocr'}, 'recorded_nova': {'1','2','3','4','unknown'},
              'predicted_nova': {'1','2','3','4'}}
KEYS = {'version','topic','history_revision','history_sha256','window_minutes','rows','totals','aggregate_sha256'}
ROW_KEYS = {'window_start_utc','metric','category','count'}


def require(ok, message):
    if not ok: raise RuntimeError(message)


def validate(s):
    require(isinstance(s,dict) and set(s)==KEYS, 'Unexpected snapshot fields')
    require(type(s['version']) is int and s['version']==1 and type(s['window_minutes']) is int and s['window_minutes']==5, 'Unsupported version/window')
    require(isinstance(s['topic'],str) and re.fullmatch(TOPIC_PATTERN,s['topic']), 'Fixture topic required')
    require(type(s['history_revision']) is int and 1<=s['history_revision']<=MAX_ROWS, 'Invalid revision')
    require(isinstance(s['history_sha256'],str) and re.fullmatch(r'[0-9a-f]{64}',s['history_sha256']), 'Bad source hash')
    rows=s['rows']; require(isinstance(rows,list) and len(rows)<=5*MAX_ROWS,'Aggregate row cap exceeded')
    keys=[]; windows={}
    for r in rows:
        require(isinstance(r,dict) and set(r)==ROW_KEYS,'Unexpected aggregate row fields')
        w,m,c,n=(r[k] for k in ('window_start_utc','metric','category','count'))
        require(isinstance(w,str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:00Z',w),'Bad window timestamp')
        try: dt=datetime.fromisoformat(w[:-1]+'+00:00')
        except ValueError as exc: raise RuntimeError('Bad window timestamp') from exc
        require(dt.minute%5==0,'Unaligned window')
        require(isinstance(m,str) and m in CATEGORIES and isinstance(c,str) and c in CATEGORIES[m], 'Invalid metric/category')
        require(type(n) is int and 0<n<=MAX_ROWS,'Invalid count')
        keys.append((w,m,c)); windows.setdefault(w,Counter())[m,c]=n
    require(keys==sorted(set(keys)), 'Duplicate or unsorted aggregate keys')
    for ctr in windows.values():
        count=lambda m: sum(n for (metric,_),n in ctr.items() if metric==m)
        a,b=ctr['event_type','barcode_scan'],ctr['event_type','nova_prediction']
        require(ctr['requests','all']>0 and ctr['requests','all']==a+b and count('lookup_status')==a and count('prediction_status')==b and count('input_source')==b and count('recorded_nova')==ctr['lookup_status','found'] and count('predicted_nova')==ctr['prediction_status','predicted'],'Window reconciliation failed')
    t=s['totals']; expected=totals(rows)
    require(isinstance(t,dict) and set(t)==set(expected) and all(type(n) is int for n in t.values()) and t==expected and t['requests']<=MAX_ROWS,'Snapshot reconciliation failed')
    require(s['aggregate_sha256']==digest(rows),'Aggregate hash mismatch')
    return digest(s)


def metadata(s):
    return {k:v for k,v in s.items() if k!='rows'}


def provision(conn):
    # This reserved schema is deliberately not the V1 analytics schema.
    conn.execute('SELECT pg_advisory_xact_lock(20260225)')
    old=conn.execute("SELECT pg_get_userbyid(nspowner), obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname=%s",(SCHEMA,)).fetchone()
    if old is None:
        conn.execute('CREATE SCHEMA analytics_v2_fixture')
        conn.execute("COMMENT ON SCHEMA analytics_v2_fixture IS 'IngrediScope P2.2e fixture-only aggregate storage v1'")
        conn.execute('''CREATE TABLE analytics_v2_fixture.snapshots (
            topic text NOT NULL CHECK(topic ~ '^food-mobile-test-p22a-[0-9a-f]{12}$'),
            revision integer NOT NULL CHECK(revision BETWEEN 1 AND 10000),
            snapshot_sha256 text NOT NULL CHECK(snapshot_sha256 ~ '^[0-9a-f]{64}$'),
            metadata jsonb NOT NULL CHECK(jsonb_typeof(metadata)='object'),
            PRIMARY KEY(topic,revision))''')
        conn.execute('''CREATE TABLE analytics_v2_fixture.window_counts (
            topic text NOT NULL, revision integer NOT NULL,
            window_start_utc text NOT NULL, metric text NOT NULL, category text NOT NULL,
            event_count integer NOT NULL CHECK(event_count BETWEEN 1 AND 10000),
            PRIMARY KEY(topic,revision,window_start_utc,metric,category),
            FOREIGN KEY(topic,revision) REFERENCES analytics_v2_fixture.snapshots(topic,revision))''')
    else:
        require(old==('food_admin',MARKER),'Existing schema not owned by this fixture increment; stop')
    actual=conn.execute("SELECT relname, relkind, pg_get_userbyid(relowner) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND relkind IN ('r','p','v','m','f','S') ORDER BY relname",(SCHEMA,)).fetchall()
    require(actual==[('snapshots','r','food_admin'),('window_counts','r','food_admin')],'Unexpected fixture relations')


def read(conn, topic, revision):
    require(isinstance(topic,str) and re.fullmatch(TOPIC_PATTERN,topic) and type(revision) is int and revision>0,'Fixture identity required')
    row=conn.execute('SELECT metadata,snapshot_sha256 FROM analytics_v2_fixture.snapshots WHERE topic=%s AND revision=%s',(topic,revision)).fetchone()
    require(row is not None,'Snapshot absent')
    meta,sha=row
    records=conn.execute('SELECT window_start_utc,metric,category,event_count FROM analytics_v2_fixture.window_counts WHERE topic=%s AND revision=%s ORDER BY window_start_utc COLLATE "C",metric COLLATE "C",category COLLATE "C" LIMIT %s',(topic,revision,5*MAX_ROWS+1)).fetchall()
    require(isinstance(meta,dict) and set(meta)==KEYS-{'rows'},'Stored metadata invalid')
    s=dict(meta,rows=[dict(zip(('window_start_utc','metric','category','count'),r)) for r in records])
    require(s['topic']==topic and s['history_revision']==revision and validate(s)==sha,'Stored snapshot mismatch')
    return s


def publish(conn,s):
    """Caller owns transaction. Insert only, exact readback, repeat no-op."""
    sha=validate(s); topic,rev=s['topic'],s['history_revision']
    conn.execute('SELECT pg_advisory_xact_lock(20260225)')
    old=conn.execute('SELECT snapshot_sha256 FROM analytics_v2_fixture.snapshots WHERE topic=%s AND revision=%s',(topic,rev)).fetchone()
    if old is None:
        from psycopg.types.json import Jsonb
        conn.execute('INSERT INTO analytics_v2_fixture.snapshots(topic,revision,snapshot_sha256,metadata) VALUES (%s,%s,%s,%s)',(topic,rev,sha,Jsonb(metadata(s))))
        if s['rows']:
            with conn.cursor() as cur:
                cur.executemany('INSERT INTO analytics_v2_fixture.window_counts(topic,revision,window_start_utc,metric,category,event_count) VALUES (%s,%s,%s,%s,%s,%s)',[(topic,rev,r['window_start_utc'],r['metric'],r['category'],r['count']) for r in s['rows']])
    else: require(old[0]==sha,'Conflicting snapshot; no overwrite')
    require(read(conn,topic,rev)==s,'Exact readback mismatch')
    return old is None
