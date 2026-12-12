"""P2.5d.1: offline, conservative OFF front-image candidate index.
No HTTP requests, image downloads, DB writes or user telemetry.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data/backend/p25d1_image_candidates'
WORK = OUT.with_name(OUT.name + '.inprogress')
B1 = ROOT / 'data/backend/p25b1_off_enrichment'
B2 = ROOT / 'data/backend/p25b2_record_mapping'
C2 = ROOT / 'data/backend/p25c2_browse_catalogue'
EXPECTED = 4693004
FRONT = 3487547
KEYS = ['gtin14','off_code','serving_projection_sha256']
HOST = 'https://images.openfoodfacts.org/images/products/'
# Only the documented, unambiguous 13-digit layout in this increment.
# Do not infer paths from padded GTIN14 or lowercase unknown source keys.
CODE = r'^[0-9]{13}$'
KEY = r'^front_[a-z]{2}$'
HASHES = {'src/integration/prepare_p25b1_off_enrichment.py': '45ec63bbd46de517baa437e38cf13cbfa5e1dc2d3011826848cea3d9ff7b8431', 'src/integration/prepare_p25b2_record_mapping.py': '1fe776753575f002bb92b60c1fb38e32a68ddf66d72bb62854818da7dbd914a4', 'src/integration/prepare_p25b3_usda_enrichment.py': '685d520c81b826d0b1fc8ee5867ba302bcee963e5aab49ac4c656ab3040cdc05', 'src/integration/prepare_p25c1_category_index.py': '2506bd7241ec59b34298f03b31f43675c8b975f7f50e5cdb332ab2ac5ab46492', 'src/integration/prepare_p25c2_browse_catalogue.py': '922f31bda1fd651436be4dc9f18bed33c742f57dd2e99af1803e2c6dfa61eff8'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def url(code, key, rev):
    if not isinstance(code,str) or not re.fullmatch(CODE,code):
        return None
    if not isinstance(key,str) or not re.fullmatch(KEY,key):
        return None
    if type(rev) is not int or rev <= 0:
        return None
    return HOST + '/'.join([code[:3],code[3:6],code[6:9],code[9:]]) + f'/{key}.{rev}.400.jpg'


def self_test():
    expected = HOST+'316/893/001/0883/front_fr.4.400.jpg'
    require(url('3168930010883','front_fr',4)==expected,'Documented URL example failed')
    require(url('0031689301088','front_en',1)==HOST+'003/168/930/1088/front_en.1.400.jpg','Leading-zero fixture failed')
    for code,key,rev in [('12345678','front_en',1),('03168930010883','front_en',1),('3168930010883','../front_en',4),('3168930010883','front_EN',4),('3168930010883','front_en',0),('3168930010883','front_en',True),('3168930010883\n','front_en',4),('3168930010883','ingredients_en',4)]:
        require(url(code,key,rev) is None,'Invalid URL input accepted')
    print('PASS: documented path, leading zeros, strict source keys and rejection fixtures',flush=True)


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def guard():
    require(Path.cwd().resolve()==ROOT,'Run from repository root')
    require(git('rev-parse','HEAD')=='912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5' and git('branch','--show-current')=='feature/phase2-extended-product-info','Unexpected baseline or branch')
    for name,h in HASHES.items():
        p=ROOT/name
        require(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==h,'Upstream source changed: '+name)
    for base,child in [(B1,'products'),(B2,'mapping')]:
        require(base.is_dir() and not base.is_symlink() and (base/child/'_SUCCESS').is_file() and not (base/child).is_symlink(),'Incomplete input: '+str(base))
    a=json.loads((B1/'report.json').read_text()); b=json.loads((B2/'report.json').read_text()); c=json.loads((C2/'report.json').read_text())
    require(a.get('experiment')=='P2.5b.1' and a.get('readback_digest_mismatches')==0 and a['metrics']['rows']==EXPECTED and a['metrics']['front_image_refs']==FRONT,'OFF report mismatch')
    require(b.get('experiment')=='P2.5b.2' and b.get('mapping')=={'rows':EXPECTED,'keys':EXPECTED,'ids':EXPECTED,'invalid':0} and b.get('singleton_digest_mismatches')==b.get('readback_digest_mismatches')==0,'Mapping report mismatch')
    require(c.get('experiment')=='P2.5c.2' and c.get('shortcut_count')==8 and c.get('shortcut_union_records')==1358100 and c.get('dictionary_mismatches')==c.get('duplicate_memberships')==0,'Browse report mismatch')
    require(hashlib.sha256((C2/'browse_catalogue.json').read_bytes()).hexdigest()==c.get('catalogue_sha256')=='e363484a6de4c7aeb10deaf6d5294232ac1a42f8eb0c460ffb49e646af50ba81','Browse catalogue digest mismatch')
    for p in (OUT,WORK):
        require(not p.exists() and not p.is_symlink(),'Output exists; inspect manually: '+str(p))
        require(subprocess.run(['git','check-ignore','-q',str(p.relative_to(ROOT))],cwd=ROOT).returncode==0,'Output must be ignored')
    require(shutil.disk_usage(ROOT).free>=20*1024**3,'At least 20 GiB free required')
    print('PASS: baseline, upstream hashes and reports, isolated ignored output and storage guards',flush=True)


def select_candidates(df):
    from pyspark.sql import functions as F
    # Exact matching source code; never invent a URL for an unsupported code.
    has=F.coalesce(F.size('front_image_refs')>0,F.lit(False))
    code_ok=F.coalesce(F.col('off_code').rlike(r'^[0-9]{13}\z') & (F.concat(F.lit('0'),F.col('off_code'))==F.col('gtin14')),F.lit(False))
    valid=F.filter('front_image_refs',lambda x: x['key'].rlike(r'^front_[a-z]{2}\z') & (x['imgid']>0) & (x['rev']>0) & x['height_400'].between(1,400) & x['width_400'].between(1,400))
    ranked=F.array_sort(F.transform(valid,lambda x: F.struct(F.when(x['key']=='front_en',0).otherwise(1).alias('priority'),x['key'].alias('key'),(-x['rev'].cast('long')).alias('negative_rev'),x['imgid'].alias('imgid'),x['height_400'].alias('height_400'),x['width_400'].alias('width_400'))))
    df=df.withColumn('selected',F.try_element_at(ranked,F.lit(1)))
    return df.withColumn('status',F.when(~has,'no_front_reference').when(~code_ok,'unsupported_source_code').when(F.col('selected').isNull(),'unsupported_front_reference').otherwise('candidate'))


def project(df):
    from pyspark.sql import functions as F
    c=F.col('off_code')
    return df.filter(F.col('status')=='candidate').select('record_id',*KEYS,F.col('selected.key').alias('image_key'),F.col('selected.imgid').alias('image_id'),(-F.col('selected.negative_rev')).alias('revision'),F.col('selected.height_400').alias('height_400'),F.col('selected.width_400').alias('width_400')).withColumn('candidate_url',F.concat(F.lit(HOST),F.substring(c,1,3),F.lit('/'),F.substring(c,4,3),F.lit('/'),F.substring(c,7,3),F.lit('/'),F.substring(c,10,4),F.lit('/'),F.col('image_key'),F.lit('.'),F.col('revision').cast('string'),F.lit('.400.jpg')))


def spark_fixture(spark):
    schema='record_id long, gtin14 string, off_code string, serving_projection_sha256 string, front_image_refs array<struct<key:string,imgid:long,rev:long,height_400:long,width_400:long>>'
    code='3168930010883'; sha='a'*64
    a=spark.createDataFrame([(1,'0'+code,code,sha,[('front_fr',1,4,400,283),('front_en',2,2,300,300),('front_en',3,5,400,300)]),(2,'00000012345678','12345678',sha,[('front_en',1,4,400,200)]),(3,'0'+code,code,sha,[('front_en',1,4,401,200)]),(4,'0'+code,code,sha,None)],schema)
    got=select_candidates(a)
    require({r.record_id:r.status for r in got.select('record_id','status').collect()}=={1:'candidate',2:'unsupported_source_code',3:'unsupported_front_reference',4:'no_front_reference'},'Status fixture failed')
    r=project(got).collect(); require(len(r)==1 and r[0].revision==5 and r[0].candidate_url==url(code,'front_en',5),'Selection or URL fixture failed')
    print('PASS: Spark deterministic language/revision selection, unsupported and null reference fixtures',flush=True)


def live():
    from pyspark.sql import SparkSession,functions as F
    from pyspark import StorageLevel
    from src.integration import prepare_p25b2_record_mapping as mapping
    from src.integration import load_i8_3_catalogue_full_v2 as loader
    start=time.perf_counter()
    spark=(SparkSession.builder.appName('P2.5d1 image candidate index').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    joined=None; candidates=None
    try:
        spark_fixture(spark)
        print('STAGE 1: verify exact mapping identities',flush=True)
        off=spark.read.parquet(str(B1/'products')).select(*KEYS,'front_image_refs')
        mp=spark.read.parquet(str(B2/'mapping')).select('record_id',*KEYS)
        mapping.validate_mapping(mp,EXPECTED)
        joined=select_candidates(off.join(mp,KEYS,'left')).persist(StorageLevel.DISK_ONLY)
        mapping.validate_mapping(joined,EXPECTED)
        print('STAGE 2: measure documented URL candidate coverage',flush=True)
        stats={r.status:r['count'] for r in joined.groupBy('status').count().collect()}
        require(sum(stats.values())==EXPECTED and stats.get('no_front_reference',0)==EXPECTED-FRONT,'Front reference coverage mismatch')
        candidates=project(joined).persist(StorageLevel.DISK_ONLY)
        n=stats.get('candidate',0)
        require(n>0,'No candidate rows')
        mapping.validate_mapping(candidates,n)
        require(candidates.filter(F.col('candidate_url').isNull() | ~F.col('candidate_url').rlike(r'^https://images\.openfoodfacts\.org/images/products/[0-9]{3}/[0-9]{3}/[0-9]{3}/[0-9]{4}/front_[a-z]{2}\.[1-9][0-9]*\.400\.jpg\z')).count()==0,'Invalid candidate URL')
        print('STAGE 3: publish isolated candidate index and validate read-back',flush=True)
        WORK.mkdir(exist_ok=False)
        candidates.write.mode('errorifexists').parquet(str(WORK/'candidates'))
        back=spark.read.parquet(str(WORK/'candidates'))
        require(loader.compare(candidates,back)==(0,0),'Read-back digest mismatch')
        report={'experiment':'P2.5d.1','spark_version':spark.version,'mapped_records':EXPECTED,'front_reference_records':FRONT,'status_counts':stats,'candidate_records':n,'readback_digest_mismatches':0,'elapsed_seconds':round(time.perf_counter()-start,2),'limitations':['Candidates are computed URLs, not verified downloads.','Only exact 13-digit OFF source codes with standard front language keys and valid 400px dimensions are supported in this increment.','No HTTP requests, contributor identifiers, database writes or research telemetry.','Revalidate live identity, obsolete status and image licensing/attribution before serving.']}
        (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        require(not OUT.exists() and not OUT.is_symlink(),'Output appeared during execution')
        WORK.rename(OUT)
        print(json.dumps(report,indent=2),flush=True)
        print('SUCCESS: P2.5d.1 offline image candidate index published; no network or database writes',flush=True)
    finally:
        if candidates is not None: candidates.unpersist()
        if joined is not None: joined.unpersist()
        spark.stop()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    modes=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): modes.add_argument(flag,action='store_true')
    args=ap.parse_args()
    if args.self_test: self_test(); return
    guard()
    if args.live: self_test(); live()


if __name__=='__main__': main()
