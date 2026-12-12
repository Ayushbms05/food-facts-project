"""P2.5c.2: verified browse shortcuts over staged source categories.
No database or network writes. Counts are snapshot memberships, not live results.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = '912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5'
BRANCH = 'feature/phase2-extended-product-info'
SOURCE = ROOT / 'data/backend/p25c1_category_index'
OUT = ROOT / 'data/backend/p25c2_browse_catalogue'
WORK = OUT.with_name(OUT.name + '.inprogress')
C1_HASH = '2506bd7241ec59b34298f03b31f43675c8b975f7f50e5cdb332ab2ac5ab46492'
NAMESPACE = 'off_food_group'
# Presentation aliases only, not an inferred taxonomy or a ranking.
SHORTCUTS = (
    ('en:milk-and-dairy-products', 'Milk and dairy', 180732),
    ('en:cereals-and-potatoes', 'Cereals and potatoes', 197256),
    ('en:beverages', 'Beverages', 152547),
    ('en:fruits-and-vegetables', 'Fruits and vegetables', 105477),
    ('en:fish-meat-eggs', 'Fish, meat and eggs', 194598),
    ('en:sugary-snacks', 'Sugary snacks', 303727),
    ('en:fats-and-sauces', 'Fats and sauces', 129079),
    ('en:composite-foods', 'Composite foods', 94684),
)
EXPECTED = {
    'off_food_group': {'memberships':3001557,'products':1478653,'distinct_values':56},
    'off_category': {'memberships':10419769,'products':1886630,'distinct_values':122405},
    'usda_branded_category': {'memberships':314195,'products':314195,'distinct_values':292},
}


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def build_shortcuts(rows, specs=SHORTCUTS):
    """Validate exact namespace/key/count and create deterministic aliases."""
    keys = [(NAMESPACE, k) for k, _, _ in specs]
    require(len(set(keys)) == len(keys), 'Duplicate shortcut specification')
    found = {}
    for row in rows:
        key = (row['namespace'], row['category_value'])
        require(key in keys and key not in found, 'Unexpected or duplicate category row')
        n = row['product_count']
        require(type(n) is int and n > 0, 'Invalid category count')
        found[key] = n
    require(set(found) == set(keys), 'Missing shortcut category')
    result = []
    for i, (key, label, expected) in enumerate(specs):
        require(found[(NAMESPACE,key)] == expected, 'Unexpected snapshot count for ' + key)
        result.append({'order':i+1,'namespace':NAMESPACE,'category_value':key,
                       'display_name':label,'snapshot_product_count':expected})
    return result


def self_test():
    rows = [{'namespace':NAMESPACE,'category_value':k,'product_count':n} for k, _, n in SHORTCUTS]
    result = build_shortcuts(list(reversed(rows)))
    require(len(result)==8 and result[0]['category_value']==SHORTCUTS[0][0], 'Order fixture failed')
    wrong_ns = [dict(rows[0],namespace='off_category'),*rows[1:]]
    wrong_count = [dict(rows[0],product_count=1),*rows[1:]]
    for bad in (rows[:-1], rows+[rows[0]], wrong_ns, wrong_count,
                [dict(rows[0],product_count=True),*rows[1:]]):
        try:
            build_shortcuts(bad)
        except RuntimeError:
            pass
        else:
            raise RuntimeError('Negative fixture accepted')
    require(json.loads(json.dumps(result))==result,'JSON fixture failed')
    print('PASS: exact namespace, deterministic order, missing/duplicate/wrong-count rejection and JSON fixtures',flush=True)


def guard():
    require(Path.cwd().resolve()==ROOT,'Run from repository root')
    require(git('rev-parse','HEAD')==BASE and git('branch','--show-current')==BRANCH,'Unexpected baseline or branch')
    p=ROOT/'src/integration/prepare_p25c1_category_index.py'
    require(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==C1_HASH,'Prior category source mismatch')
    for p in (SOURCE,SOURCE/'categories',SOURCE/'memberships',SOURCE/'report.json'):
        require(p.exists() and not p.is_symlink(),'Missing or symlink input: '+str(p))
    for child in ('categories','memberships'):
        require((SOURCE/child/'_SUCCESS').is_file(),'Incomplete category output')
    r=json.loads((SOURCE/'report.json').read_text())
    require(r.get('experiment')=='P2.5c.1' and r.get('readback_digest_mismatches')==0,'Invalid upstream report')
    require(r.get('metrics')=={'by_namespace':EXPECTED,'products_with_any_category':1904853,'membership_rows':13735521,'nul_memberships':0},'Unexpected category metrics')
    for p in (OUT,WORK):
        require(not p.exists() and not p.is_symlink(),'Output already exists; inspect manually: '+str(p))
        require(subprocess.run(['git','check-ignore','-q',str(p.relative_to(ROOT))],cwd=ROOT).returncode==0,'Output must be ignored')
    print('PASS: baseline, exact C1 source, upstream report and isolated output guards',flush=True)
    return r


def live(r):
    from pyspark.sql import SparkSession, functions as F
    from pyspark import StorageLevel
    spark=(SparkSession.builder.appName('P2.5c2 browse catalogue').master('local[2]')
           .config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64')
           .config('spark.sql.files.maxPartitionBytes','32m').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    start=time.perf_counter()
    actual=None
    try:
        d=spark.read.parquet(str(SOURCE/'categories')).select('namespace','category_value','product_count')
        m=spark.read.parquet(str(SOURCE/'memberships')).select('record_id','namespace','category_value')
        print('STAGE 1: reconcile full category dictionary with distinct memberships',flush=True)
        require(m.filter(F.col('record_id').isNull()|(F.col('record_id')<=0)|F.col('namespace').isNull()|~F.col('namespace').isin(*EXPECTED)|F.col('category_value').isNull()|(F.length(F.trim('category_value'))==0)|(F.instr('category_value','\x00')>0)).count()==0,'Invalid membership')
        grouped=m.groupBy('namespace','category_value').agg(F.count('*').alias('product_count'),F.countDistinct('record_id').alias('distinct_records')).persist(StorageLevel.DISK_ONLY)
        actual=grouped
        require(grouped.filter(F.col('product_count')!=F.col('distinct_records')).count()==0,'Duplicate membership')
        calc=grouped.select('namespace','category_value','product_count')
        require(calc.exceptAll(d).count()==0 and d.exceptAll(calc).count()==0,'Dictionary does not reconcile')
        counts={x.namespace:(x.n,x.total) for x in calc.groupBy('namespace').agg(F.count('*').alias('n'),F.sum('product_count').alias('total')).collect()}
        require(counts=={k:(v['distinct_values'],v['memberships']) for k,v in EXPECTED.items()},'Unexpected namespace counts')
        print('STAGE 2: validate eight exact source shortcuts',flush=True)
        subset=d.filter((F.col('namespace')==NAMESPACE)&F.col('category_value').isin(*[s[0] for s in SHORTCUTS]))
        shortcuts=build_shortcuts([x.asDict() for x in subset.collect()])
        union=m.filter((F.col('namespace')==NAMESPACE)&F.col('category_value').isin(*[s[0] for s in SHORTCUTS])).select('record_id').distinct().count()
        require(max(s[2] for s in SHORTCUTS)<=union<=EXPECTED[NAMESPACE]['products'],'Unexpected shortcut union')
        print('STAGE 3: publish and verify compact JSON catalogue',flush=True)
        payload={'schema_version':1,'data_source':'staged_catalogue_snapshot','shortcuts':shortcuts}
        WORK.mkdir(exist_ok=False)
        blob=(json.dumps(payload,indent=2,ensure_ascii=True)+'\n').encode()
        (WORK/'browse_catalogue.json').write_bytes(blob)
        require((WORK/'browse_catalogue.json').read_bytes()==blob and json.loads(blob)==payload,'JSON read-back mismatch')
        report={'experiment':'P2.5c.2','spark_version':spark.version,'shortcut_count':len(shortcuts),'shortcut_union_records':union,'dictionary_mismatches':0,'duplicate_memberships':0,'catalogue_sha256':hashlib.sha256(blob).hexdigest(),'elapsed_seconds':round(time.perf_counter()-start,2),'limitations':['Aliases are manually selected labels, not inferred hierarchy or translation.','Snapshot membership counts overlap and include any obsolete records in staged inputs; live filtering is separate.','No DB writes, network requests, Android changes or real research telemetry.']}
        (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        require(not OUT.exists() and not OUT.is_symlink(),'Output appeared during execution')
        WORK.rename(OUT)
        print(json.dumps(report,indent=2),flush=True)
        print('SUCCESS: P2.5c.2 verified browse catalogue published; no database changes',flush=True)
    finally:
        if actual is not None: actual.unpersist()
        spark.stop()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    modes=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): modes.add_argument(flag,action='store_true')
    args=ap.parse_args()
    if args.self_test: self_test(); return
    r=guard()
    if args.live: self_test(); live(r)


if __name__=='__main__': main()
