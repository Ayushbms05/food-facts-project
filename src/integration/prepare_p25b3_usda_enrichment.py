"""P2.5b.3: stage USDA categories for previously checked OFF-USDA links.
No DB access or source writes. Revalidate staged links and mapping before loading.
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
from src.integration import load_i8_3_catalogue_full_v2 as loader

ROOT = b1.ROOT
OUT = ROOT / 'data/backend/p25b3_usda_enrichment'
WORK = OUT.with_name(OUT.name + '.inprogress')
LATEST = ROOT / 'data/integration/usda_latest.parquet'
BRANDED = ROOT / 'data/usda/branded_food.csv'
FOOD = ROOT / 'data/usda/food.csv'
LINKS = loader.DATA / 'curated_links'
RAW_B = ['fdc_id','gtin_upc','brand_name','ingredients','market_country','modified_date','branded_food_category']
RAW_F = ['fdc_id','description','publication_date','food_category_id']
ORIGINAL = ['fdc_id','gtin_upc','brand_name','ingredients','market_country','modified_date','description','publication_date']
LINK_FIELDS = {'usda_description':'description','usda_ingredients':'ingredients','usda_brand':'brand_name','usda_date':'publication_date'}
KEYS = ['record_id', *b2.KEYS, 'fdc_id']
CATS = ['branded_food_category','food_category_id']
B2_SHA256 = '1fe776753575f002bb92b60c1fb38e32a68ddf66d72bb62854818da7dbd914a4'
EXPECTED_MAPPING = {'rows':4693004,'keys':4693004,'ids':4693004,'invalid':0}


def require(ok, msg):
    if not ok: raise RuntimeError(msg)


def guard():
    require(Path.cwd().resolve() == ROOT, 'Run from repository root')
    require(b1.git('rev-parse','HEAD') == b1.BASE and b1.git('branch','--show-current') == b1.BRANCH, 'Unexpected branch or baseline')
    require(not b1.git('status','--porcelain','--','src/integration/prepare_i8_3_catalogue_full.py','src/integration/prepare_i8_3_catalogue_pilot.py','src/integration/load_i8_3_catalogue_full_v2.py','src/bda/prepare_usda_latest.py','src/bda/integrate_food_sources.py'), 'Original ETL changed')
    require(hashlib.sha256(Path(b1.__file__).read_bytes()).hexdigest() == b2.B1_SHA256, 'P2.5b.1 source changed')
    require(hashlib.sha256(Path(b2.__file__).read_bytes()).hexdigest() == B2_SHA256, 'P2.5b.2 source changed')
    require((b2.OUT/'mapping'/'_SUCCESS').is_file(), 'Missing verified mapping')
    r = json.loads((b2.OUT/'report.json').read_text())
    require(r.get('experiment')=='P2.5b.2' and r.get('mapping')==EXPECTED_MAPPING and r.get('singleton_digest_mismatches')==r.get('readback_digest_mismatches')==0, 'Unexpected mapping report')
    for p in (LATEST, BRANDED, FOOD, LINKS): require(p.exists(), 'Missing input: '+str(p.relative_to(ROOT)))
    for p in (OUT, WORK):
        require(not p.exists() and not p.is_symlink(), 'Output or incomplete output exists; inspect manually')
        require(subprocess.run(['git','check-ignore','-q',str(p.relative_to(ROOT))]).returncode==0, 'Output must be Git ignored')
    require(shutil.disk_usage(ROOT).free >= 40*1024**3, 'At least 40 GiB free required')
    print('PASS: branch, original ETL, prior source hashes, mapping report, input and output guards',flush=True)


def unique(df, key):
    s=df.agg(F.count('*').alias('rows'),F.countDistinct(key).alias('keys')).first()
    require(s.rows==s.keys,'Duplicate or null identity: '+key)
    return s.rows


def link_latest(links, mapping, latest):
    unique(links,'gtin14')
    unique(latest,'gtin14')
    selected=links.filter((F.col('link_status')=='consistent_checked_fields') & (F.col('record_count')==1))
    selected_count=selected.count()
    require(selected_count>0,'No eligible checked links')
    mapped=selected.alias('l').join(mapping.alias('m'), F.col('l.gtin14')==F.col('m.gtin14'), 'left')
    require(mapped.filter(F.col('m.record_id').isNull() | ~F.trim(F.col('l.off_code')).eqNullSafe(F.trim(F.col('m.off_code')))).count()==0,'Checked link does not reconcile with mapping')
    candidates=mapped.select(*[F.col('m.'+c).alias(c) for c in ['record_id',*b2.KEYS]],'usda_fdc_id',*LINK_FIELDS)
    joined=candidates.alias('l').join(latest.alias('u'), (F.col('l.gtin14')==F.col('u.gtin14')) & (F.col('l.usda_fdc_id')==F.col('u.fdc_id')), 'left')
    same=F.col('u.fdc_id').rlike('^[0-9]+$') & (F.col('u.source')=='USDA')
    for lc,uc in LINK_FIELDS.items(): same=same & F.col('l.'+lc).eqNullSafe(F.col('u.'+uc))
    require(joined.filter(~F.coalesce(same,F.lit(False))).count()==0,'Checked link does not reconcile with USDA latest snapshot')
    result=joined.select(*[F.col('l.'+c).alias(c) for c in ['record_id',*b2.KEYS]],*[F.col('u.'+c).alias(c) for c in ORIGINAL])
    require(unique(result,'fdc_id')==selected_count and unique(result,'record_id')==selected_count,'Candidate cardinality mismatch')
    return result


def raw_unique(df, candidates, columns, prefix):
    subset=df.select(*columns).join(candidates.select('fdc_id'),'fdc_id','left_semi')
    counts=subset.groupBy('fdc_id').count().withColumnRenamed('count',prefix+'_count')
    single=subset.join(counts.filter(F.col(prefix+'_count')==1).select('fdc_id'),'fdc_id','left_semi')
    return counts, single.select('fdc_id',*[F.col(c).alias('raw_'+c) for c in columns if c!='fdc_id'])


def reconcile(candidates, branded, food):
    bc,b=raw_unique(branded,candidates,RAW_B,'branded')
    fc,f=raw_unique(food,candidates,RAW_F,'food')
    joined=candidates.join(bc,'fdc_id','left').join(fc,'fdc_id','left').join(b,'fdc_id','left').join(f,'fdc_id','left')
    same=F.lit(True)
    for c in ORIGINAL[1:]: same=same & F.col(c).eqNullSafe(F.col('raw_'+c))
    status=(F.when(F.col('branded_count').isNull(),'missing_branded')
        .when(F.col('branded_count')!=1,'ambiguous_branded')
        .when(F.col('food_count').isNull(),'missing_food')
        .when(F.col('food_count')!=1,'ambiguous_food')
        .when(~same,'source_projection_mismatch').otherwise('verified'))
    return joined.select(*KEYS,status.alias('status'),*[F.when(F.length(F.trim('raw_'+c))>0,F.trim('raw_'+c)).alias(c) for c in CATS])


def output(checked):
    return checked.filter(F.col('status')=='verified').select(*KEYS,*CATS)


def metrics(df):
    s=df.agg(F.count('*').alias('rows'),F.countDistinct('record_id').alias('ids'),F.countDistinct('gtin14').alias('keys'),F.countDistinct('fdc_id').alias('fdc_ids'),*[F.count(c).alias(c) for c in CATS],F.count(F.when(F.col(CATS[0]).isNotNull()|F.col(CATS[1]).isNotNull(),1)).alias('either_category')).first().asDict()
    require(s['rows']==s['ids']==s['keys']==s['fdc_ids'],'Output cardinality mismatch')
    return s


def self_test(spark):
    schema='record_id long, gtin14 string, off_code string, serving_projection_sha256 string, '+', '.join(c+' string' for c in ORIGINAL)
    candidates=spark.createDataFrame([(i,str(i).zfill(14),str(i),'a'*64,str(i),'123','brand','ingredients','US','date','description','published') for i in range(1,6)],schema)
    br=spark.createDataFrame([(str(i),'123','brand','ingredients' if i!=4 else 'changed','US','date','  Category  ' if i!=5 else ' ') for i in [1,2,2,3,4,5]],', '.join(c+' string' for c in RAW_B))
    fo=spark.createDataFrame([(str(i),'description','published','001' if i!=5 else None) for i in [1,2,4,5]],', '.join(c+' string' for c in RAW_F))
    checked=reconcile(candidates,br,fo)
    got={r.record_id:r.status for r in checked.select('record_id','status').collect()}
    require(got=={1:'verified',2:'ambiguous_branded',3:'missing_food',4:'source_projection_mismatch',5:'verified'},'Reconciliation fixture failed')
    rows=output(checked).orderBy('record_id').collect()
    require(len(rows)==2 and rows[0].branded_food_category=='Category' and rows[0].food_category_id=='001' and rows[1].branded_food_category is None and rows[1].food_category_id is None,'Category preservation fixture failed')
    latest=candidates.select('gtin14',*ORIGINAL).withColumn('source',F.lit('USDA'))
    links=candidates.select('gtin14','off_code',F.col('fdc_id').alias('usda_fdc_id'),*[F.col(v).alias(k) for k,v in LINK_FIELDS.items()]).withColumn('link_status',F.lit('consistent_checked_fields')).withColumn('record_count',F.lit(1))
    mapping=candidates.select('record_id',*b2.KEYS)
    require(link_latest(links,mapping,latest).count()==5,'Link fixture failed')
    try: link_latest(links.withColumn('usda_fdc_id',F.lit('wrong')),mapping,latest)
    except RuntimeError: pass
    else: raise RuntimeError('Wrong FDC link accepted')
    require(loader.compare(output(checked),output(checked).orderBy('record_id'))==(0,0),'Digest fixture failed')
    print('PASS: checked links, exact FDC IDs, duplicate/missing/mismatched raw rows, category nulls and digest fixtures',flush=True)


def live(spark):
    start=time.perf_counter()
    print('STAGE 1: verify staged mapping and checked USDA links',flush=True)
    mapping=spark.read.parquet(str(b2.OUT/'mapping'))
    require(b2.validate_mapping(mapping,4693004)==EXPECTED_MAPPING,'Mapping changed')
    links=spark.read.parquet(str(LINKS))
    statuses={str(r.link_status):r['count'] for r in links.groupBy('link_status').count().collect()}
    latest=spark.read.parquet(str(LATEST))
    candidates=link_latest(links,mapping,latest).persist(StorageLevel.DISK_ONLY)
    checked=None
    try:
        n=candidates.count()
        print('STAGE 2: recover categories by exact FDC ID; verify original fields',flush=True)
        def read_csv(path, cols):
            df=spark.read.option('header','true').option('quote','"').option('escape','"').csv(str(path))
            require(set(cols)<=set(df.columns),'Missing expected USDA CSV columns')
            return df.select(*cols)
        checked=reconcile(candidates,read_csv(BRANDED,RAW_B),read_csv(FOOD,RAW_F)).persist(StorageLevel.DISK_ONLY)
        outcomes={r.status:r['count'] for r in checked.groupBy('status').count().collect()}
        require(sum(outcomes.values())==n and unique(checked,'record_id')==n,'Raw outcomes do not reconcile')
        result=output(checked)
        stats=metrics(result)
        require(stats['rows']==outcomes.get('verified',0) and stats['rows']>0,'Verified output count mismatch')
        print('STAGE 3: write isolated Parquet and verify read-back',flush=True)
        WORK.mkdir(exist_ok=False)
        result.write.mode('errorifexists').parquet(str(WORK/'products'))
        back=spark.read.parquet(str(WORK/'products'))
        require(metrics(back)==stats and loader.compare(result,back)==(0,0),'Read-back mismatch')
        report={'experiment':'P2.5b.3','spark_version':spark.version,'staged_link_statuses':statuses,'checked_candidates':n,'raw_reconciliation':outcomes,'metrics':stats,'readback_digest_mismatches':0,'elapsed_seconds':round(time.perf_counter()-start,2),'limitations':['Staged links and mapping only; revalidate both against live DB before loading.','Checked links do not prove identical real-world formulations.','USDA category ID retained as source string, not taxonomy name.','Raw mismatches excluded; no DB writes.']}
        (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        require(not OUT.exists(),'Output appeared during execution')
        WORK.rename(OUT)
        print(json.dumps(report,indent=2),flush=True)
        print('SUCCESS: P2.5b.3 USDA categories staged; no database changes',flush=True)
    finally:
        if checked is not None: checked.unpersist()
        candidates.unpersist()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): mode.add_argument(flag,action='store_true')
    args=ap.parse_args()
    if not args.self_test: guard()
    if args.check: return
    spark=(SparkSession.builder.appName('P2.5b3 USDA enrichment').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        self_test(spark)
        if args.live: live(spark)
    finally: spark.stop()

if __name__=='__main__': main()
