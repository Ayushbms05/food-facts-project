"""P2.5c.1: source-separated category memberships and frequency index.
Uses verified staged inputs. No DB or network operations. No inferred taxonomy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
from pyspark import StorageLevel
from pyspark.sql import SparkSession, functions as F
from src.integration import prepare_p25b1_off_enrichment as b1
from src.integration import prepare_p25b2_record_mapping as b2
from src.integration import prepare_p25b3_usda_enrichment as b3
from src.integration import load_i8_3_catalogue_full_v2 as loader

ROOT=b1.ROOT
OUT=ROOT/'data/backend/p25c1_category_index'
WORK=OUT.with_name(OUT.name+'.inprogress')
KEYS=['record_id',*b2.KEYS]
COLS=['record_id','namespace','category_value']
NAMES=['off_category','off_food_group','usda_branded_category']
EXPECTED_USDA={'rows':314305,'ids':314305,'keys':314305,'fdc_ids':314305,'branded_food_category':314195,'food_category_id':0,'either_category':314195}
EXPECTED_COVERAGE=dict(zip(NAMES,[1886630,1478653,314195]))
B3_HASH='685d520c81b826d0b1fc8ee5867ba302bcee963e5aab49ac4c656ab3040cdc05'

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def report(path, experiment):
    data=json.loads((path/'report.json').read_text())
    require(data.get('experiment')==experiment and data.get('readback_digest_mismatches')==0,'Invalid upstream report: '+experiment)
    return data

def guard():
    require(Path.cwd().resolve()==ROOT,'Run from repository root')
    require(b1.git('rev-parse','HEAD')==b1.BASE and b1.git('branch','--show-current')==b1.BRANCH,'Unexpected branch or baseline')
    require(not b1.git('status','--porcelain','--','src/integration/prepare_i8_3_catalogue_full.py','src/integration/prepare_i8_3_catalogue_pilot.py','src/integration/load_i8_3_catalogue_full_v2.py','src/bda/prepare_usda_latest.py','src/bda/integrate_food_sources.py'),'Original ETL changed')
    for m,h in [(b1,b2.B1_SHA256),(b2,b3.B2_SHA256),(b3,B3_HASH)]:
        require(hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()==h,'Upstream source changed: '+m.__name__)
    for path,child in [(b1.OUT,'products'),(b2.OUT,'mapping'),(b3.OUT,'products')]:
        require((path/child/'_SUCCESS').is_file(),'Missing upstream output: '+str(path))
    require(report(b1.OUT,'P2.5b.1').get('metrics')==b2.METRICS,'OFF report changed')
    r=report(b2.OUT,'P2.5b.2')
    require(r.get('mapping')==b3.EXPECTED_MAPPING and r.get('singleton_digest_mismatches')==0,'Mapping report changed')
    r=report(b3.OUT,'P2.5b.3')
    require(r.get('metrics')==EXPECTED_USDA and r.get('raw_reconciliation')=={'verified':314305},'USDA report changed')
    for path in (OUT,WORK):
        require(not path.exists() and not path.is_symlink(),'Output or incomplete output exists; inspect manually')
        require(subprocess.run(['git','check-ignore','-q',str(path.relative_to(ROOT))]).returncode==0,'Output must be Git ignored')
    require(shutil.disk_usage(ROOT).free>=40*1024**3,'At least 40 GiB free required')
    print('PASS: branch, upstream hashes, reports, ignored paths and storage guards',flush=True)

def mapped_inputs(off,mapping,usda,n,nu):
    b2.validate_mapping(mapping,n)
    # Left join preserves every source row. Mapping cardinality is checked again.
    joined=off.select(*b2.KEYS,'categories_tags','food_groups_tags').join(mapping.select(*KEYS),b2.KEYS,'left')
    b2.validate_mapping(joined,n)
    require(b3.metrics(usda)['rows']==nu,'USDA identity count mismatch')
    require(usda.select(*KEYS).join(mapping.select(*KEYS),KEYS,'left_anti').count()==0,'USDA identity missing in mapping')
    return joined.select('record_id','categories_tags','food_groups_tags')

def memberships(off,usda):
    def explode(col,namespace):
        return off.select('record_id',F.lit(namespace).alias('namespace'),F.explode(b1.tags(F.col(col))).alias('category_value'))
    u=usda.select('record_id',F.lit(NAMES[2]).alias('namespace'),F.trim('branded_food_category').alias('category_value')).filter(b1.nonblank(F.col('category_value')))
    return explode('categories_tags',NAMES[0]).unionByName(explode('food_groups_tags',NAMES[1])).unionByName(u).select(*COLS).dropDuplicates(COLS)

def dictionary(m):
    return m.groupBy('namespace','category_value').agg(F.count('*').alias('product_count'))

def stats(m,d,mapping,expected):
    require(m.filter(F.col('record_id').isNull()|(F.col('record_id')<=0)|F.col('namespace').isNull()|~F.col('namespace').isin(*NAMES)|~b1.nonblank(F.col('category_value'))).count()==0,'Invalid membership')
    require(m.select('record_id').distinct().join(mapping.select('record_id'),'record_id','left_anti').count()==0,'Orphan membership')
    per={r.namespace:{'memberships':r.n,'products':r.products} for r in m.groupBy('namespace').agg(F.count('*').alias('n'),F.countDistinct('record_id').alias('products')).collect()}
    require({k:v['products'] for k,v in per.items()}==expected,'Category coverage differs from verified inputs')
    for r in d.groupBy('namespace').agg(F.count('*').alias('values'),F.sum('product_count').alias('total')).collect():
        require(r.total==per[r.namespace]['memberships'],'Frequency total mismatch')
        per[r.namespace]['distinct_values']=r.values
    unique=m.select('record_id').distinct().count()
    require(0<unique<=mapping.count(),'Unexpected union coverage')
    # NUL-bearing strings cannot be loaded as PostgreSQL text. Report without changing source values.
    nul=m.filter(F.instr('category_value','\x00')>0).count()
    return {'by_namespace':per,'products_with_any_category':unique,'membership_rows':sum(x['memberships'] for x in per.values()),'nul_memberships':nul}

def self_test(spark):
    mp=spark.createDataFrame([(i,str(i).zfill(14),str(i),'a'*64) for i in range(1,4)],'record_id long, gtin14 string, off_code string, serving_projection_sha256 string')
    raw=spark.createDataFrame([(1,[' en:tea ','en:tea',None,''],['en:drinks']),(2,None,[]),(3,['en:tea'],['en:drinks'])],'record_id long, categories_tags array<string>, food_groups_tags array<string>')
    off=raw.join(mp,'record_id').drop('record_id')
    u=mp.filter('record_id <= 2').withColumn('fdc_id',F.col('record_id').cast('string')).withColumn('branded_food_category',F.when(F.col('record_id')==1,' en:tea ')).withColumn('food_category_id',F.lit(None).cast('string'))
    joined=mapped_inputs(off,mp,u,3,2)
    m=memberships(joined,u); d=dictionary(m)
    got={(r.namespace,r.category_value):r.product_count for r in d.collect()}
    require(got=={('off_category','en:tea'):2,('off_food_group','en:drinks'):2,('usda_branded_category','en:tea'):1},'Namespace or frequency fixture failed')
    s=stats(m,d,mp,dict(zip(NAMES,[2,2,1])))
    require(s['products_with_any_category']==2 and s['membership_rows']==5,'Union coverage fixture failed')
    require(loader.compare(m,m.orderBy('record_id'))==(0,0),'Digest fixture failed')
    for wrong_off,wrong_u in [(off.withColumn('serving_projection_sha256',F.lit('b'*64)),u),(off,u.withColumn('off_code',F.lit('bad')))]:
        try: mapped_inputs(wrong_off,mp,wrong_u,3,2)
        except RuntimeError: pass
        else: raise RuntimeError('Mismatched identity accepted')
    print('PASS: distinct memberships, source separation, missing categories, exact identity, coverage and digest fixtures',flush=True)

def live(spark):
    start=time.perf_counter()
    print('STAGE 1: validate staged inputs and exact identity joins',flush=True)
    off=spark.read.parquet(str(b1.OUT/'products'))
    mp=spark.read.parquet(str(b2.OUT/'mapping')).select(*KEYS)
    u=spark.read.parquet(str(b3.OUT/'products'))
    require(b1.verify_output(off,b1.EXPECTED)==b2.METRICS,'OFF metrics changed')
    require(b3.metrics(u)==EXPECTED_USDA,'USDA metrics changed')
    joined=mapped_inputs(off,mp,u,b1.EXPECTED,EXPECTED_USDA['rows'])
    print('STAGE 2: build source-separated membership and frequency index',flush=True)
    m=memberships(joined,u).persist(StorageLevel.DISK_ONLY)
    d=None
    try:
        d=dictionary(m).persist(StorageLevel.DISK_ONLY)
        s=stats(m,d,mp,EXPECTED_COVERAGE)
        top={ns:[r.asDict() for r in d.filter(F.col('namespace')==ns).select('category_value','product_count').orderBy(F.desc('product_count'),'category_value').limit(12).collect()] for ns in NAMES}
        print('STAGE 3: write isolated Parquet and verify read-back',flush=True)
        WORK.mkdir(exist_ok=False)
        m.write.mode('errorifexists').parquet(str(WORK/'memberships'))
        d.write.mode('errorifexists').parquet(str(WORK/'categories'))
        bm=spark.read.parquet(str(WORK/'memberships')); bd=spark.read.parquet(str(WORK/'categories'))
        require(loader.compare(m,bm)==(0,0) and loader.compare(d,bd)==(0,0),'Read-back digest mismatch')
        r={'experiment':'P2.5c.1','spark_version':spark.version,'metrics':s,'top_categories':top,'readback_digest_mismatches':0,'elapsed_seconds':round(time.perf_counter()-start,2),'limitations':['Counts represent verified staged singleton record memberships, not current live filter results.','OFF tags, OFF food groups and USDA branded categories remain separate; no inferred hierarchy or translated names.','No live DB revalidation or DB writes; repeat identity and checked-link validation before load.']}
        (WORK/'report.json').write_text(json.dumps(r,indent=2,ensure_ascii=True)+'\n')
        require(not OUT.exists() and not OUT.is_symlink(),'Output appeared during execution')
        WORK.rename(OUT)
        print(json.dumps(r,indent=2,ensure_ascii=True),flush=True)
        print('SUCCESS: P2.5c.1 category index staged; no database changes',flush=True)
    finally:
        if d is not None: d.unpersist()
        m.unpersist()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): mode.add_argument(flag,action='store_true')
    args=ap.parse_args()
    if not args.self_test: guard()
    if args.check: return
    spark=(SparkSession.builder.appName('P2.5c1 category index').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        self_test(spark)
        if args.live: live(spark)
    finally: spark.stop()

if __name__=='__main__': main()
