"""P2.5e.2: prepare six SQL-shaped Parquet payloads, without DB/network writes.
These are staged load inputs, not permission to load. Run from repo root.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = '912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5'
BRANCH = 'feature/phase2-extended-product-info'
DATA = ROOT / 'data/backend'
OUT = DATA / 'p25e2_load_payloads'
WORK = OUT.with_name(OUT.name + '.inprogress')
HASHES = {'src/integration/prepare_p25b1_off_enrichment.py': '45ec63bbd46de517baa437e38cf13cbfa5e1dc2d3011826848cea3d9ff7b8431', 'src/integration/prepare_p25b2_record_mapping.py': '1fe776753575f002bb92b60c1fb38e32a68ddf66d72bb62854818da7dbd914a4', 'src/integration/prepare_p25b3_usda_enrichment.py': '685d520c81b826d0b1fc8ee5867ba302bcee963e5aab49ac4c656ab3040cdc05', 'src/integration/prepare_p25c1_category_index.py': '2506bd7241ec59b34298f03b31f43675c8b975f7f50e5cdb332ab2ac5ab46492', 'src/integration/prepare_p25c2_browse_catalogue.py': '922f31bda1fd651436be4dc9f18bed33c742f57dd2e99af1803e2c6dfa61eff8', 'src/integration/prepare_p25d1_image_candidates.py': 'f6c1b82d3a859299b4e85cdcf9b24bee5216f16d8e337e43df0452b077632d14', 'src/integration/prepare_p25d2_image_probe.py': '401b6bef2edc1b205615d725da3d6b7373227118502719b3fadd076df3aac432', 'src/integration/product_image_cache.py': 'd1b435a211b42dc567f4db5dd12f329766d62865b7095fbb1ed4b551842a309b', 'src/integration/test_p25d3_image_cache.py': 'cf367b55baef872a5acbca5c4e2b2a80252424fb5f7aa95beb2e478addcaf65d', 'infra/migrations/p2_5e1_enrichment_schema_dry_run.sql': '04a0d0d7e3965e72bf4e06fe6ec2226e724123629dc2bf395fa776b61d485f51'}
ORIGINAL = ['src/integration/prepare_i8_3_catalogue_full.py', 'src/integration/prepare_i8_3_catalogue_pilot.py', 'src/integration/load_i8_3_catalogue_full_v2.py', 'src/bda/prepare_usda_latest.py', 'src/bda/integrate_food_sources.py']
N = 4693004
NU = 314305
NI = 3329583
KEYS = ['gtin14', 'off_code', 'serving_projection_sha256']
IDENTITY = ['record_id', *KEYS]
COUNTS = {'product_metadata':N, 'usda_metadata':NU, 'categories':122753,
          'category_memberships':13735521, 'browse_shortcuts':8, 'image_candidates':NI}
NAMES = ('off_category','off_food_group','usda_branded_category')
META = ['categories_tags','food_groups_tags','ingredients_tags','labels_tags',
        'packaging_tags','data_quality_errors_tags','categories','compared_to_category',
        'product_quantity','product_quantity_unit','origins','manufacturing_places',
        'ingredients_n','known_ingredients_n','created_t','last_modified_t','packagings']
PACK = ['material','number_of_units','quantity_per_unit','quantity_per_unit_unit',
        'quantity_per_unit_value','recycling','shape','weight_measured']
SPECS = {'product_metadata':IDENTITY+['off_metadata'],
         'usda_metadata':['record_id','fdc_id','branded_food_category','food_category_id'],
         'categories':['namespace','category_sha256','category_value','snapshot_product_count'],
         'category_memberships':['namespace','category_sha256','record_id'],
         'browse_shortcuts':['display_order','namespace','category_sha256','display_name'],
         'image_candidates':['record_id','image_key','image_id','revision','height_400','width_400']}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def report(name, experiment, children=()):
    p=DATA/name
    require(p.is_dir() and not p.is_symlink(), 'Missing input: '+name)
    for c in children:
        d=p/c
        require(d.is_dir() and not d.is_symlink() and (d/'_SUCCESS').is_file(), 'Incomplete input: '+str(d))
    r=json.loads((p/'report.json').read_text())
    require(r.get('experiment')==experiment,'Unexpected report: '+name)
    return r


def guard():
    require(Path.cwd().resolve()==ROOT,'Run from repository root')
    require(git('rev-parse','HEAD')==BASE and git('branch','--show-current')==BRANCH,'Unexpected baseline/branch')
    require(not git('status','--porcelain','--',*ORIGINAL),'Original ETL changed')
    for name,h in HASHES.items():
        p=ROOT/name
        require(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==h,'Upstream source mismatch: '+name)
    for p in (OUT,WORK):
        require(not p.exists() and not p.is_symlink(),'Output already exists; inspect manually: '+str(p))
        require(subprocess.run(['git','check-ignore','-q',str(p.relative_to(ROOT))],cwd=ROOT).returncode==0,'Output must be ignored')
    require(shutil.disk_usage(ROOT).free>=40*1024**3,'At least 40 GiB host free space required; Docker capacity is separate')
    a=report('p25b1_off_enrichment','P2.5b.1',('products',))
    b=report('p25b2_record_mapping','P2.5b.2',('mapping',))
    u=report('p25b3_usda_enrichment','P2.5b.3',('products',))
    c=report('p25c1_category_index','P2.5c.1',('memberships','categories'))
    s=report('p25c2_browse_catalogue','P2.5c.2')
    i=report('p25d1_image_candidates','P2.5d.1',('candidates',))
    require(all(x.get('readback_digest_mismatches')==0 for x in (a,b,u,c,i)), 'Unverified upstream digest')
    require(a['metrics']['rows']==N and a['metrics']['keys']==N and a['metrics']['invalid_identity']==0,'OFF report mismatch')
    require(b['mapping']=={'rows':N,'keys':N,'ids':N,'invalid':0} and b['singleton_digest_mismatches']==0,'Mapping report mismatch')
    require(u['metrics']['rows']==NU and u['raw_reconciliation']=={'verified':NU},'USDA report mismatch')
    require(c['metrics']['membership_rows']==COUNTS['category_memberships'] and c['metrics']['nul_memberships']==0,'Category report mismatch')
    require(s['shortcut_count']==8 and s['dictionary_mismatches']==0 and s['duplicate_memberships']==0,'Browse report mismatch')
    blob=(DATA/'p25c2_browse_catalogue/browse_catalogue.json').read_bytes()
    require(hashlib.sha256(blob).hexdigest()==s['catalogue_sha256'],'Browse catalogue digest mismatch')
    require(i['candidate_records']==NI,'Image report mismatch')
    print('PASS: baseline, exact upstream sources and schema, reports, isolated ignored paths and host space',flush=True)
    return json.loads(blob), c['metrics']


def text_nul(col, dtype):
    """Inspect real strings, not JSON escape sequences (literal backslashes are valid)."""
    from pyspark.sql import functions as F, types as T
    if isinstance(dtype,T.StringType):
        return F.coalesce(F.instr(col,'\x00')>0,F.lit(False))
    if isinstance(dtype,T.ArrayType):
        return F.coalesce(F.exists(col,lambda x:text_nul(x,dtype.elementType)),F.lit(False))
    if isinstance(dtype,T.StructType):
        result=F.lit(False)
        for f in dtype.fields:
            result=result | text_nul(col.getField(f.name),f.dataType)
        return result
    if isinstance(dtype,(T.LongType,T.IntegerType,T.ShortType,T.ByteType,T.FloatType,T.DoubleType,T.DecimalType,T.BooleanType)):
        return F.lit(False)
    raise RuntimeError('Unexpected metadata type: '+dtype.simpleString())


def no_nul(df, columns):
    from pyspark.sql import functions as F
    pred=F.lit(False)
    for c in columns:
        pred=pred | text_nul(F.col(c),df.schema[c].dataType)
    require(df.filter(pred).count()==0,'NUL-bearing value in SQL payload; inspect locally, do not silently alter')


def validate_keys(df, cols, expected):
    from pyspark.sql import functions as F
    r=df.agg(F.count('*').alias('n'),F.countDistinct(*cols).alias('k'),
             F.count(F.when(F.lit(False) | null_key(cols),1)).alias('bad')).first()
    require(r.n==r.k==expected and r.bad==0,'Invalid or duplicate payload keys: '+','.join(cols))


def null_key(cols):
    from pyspark.sql import functions as F
    p=F.lit(False)
    for c in cols: p=p | F.col(c).isNull()
    return p


def same(a,b,label):
    from src.integration import load_i8_3_catalogue_full_v2 as loader
    require(loader.compare(a,b)==(0,0),'Digest mismatch: '+label)


def json_metadata(df):
    from pyspark.sql import functions as F
    require(df.schema['packagings'].dataType.elementType.fieldNames()==PACK,'Unexpected packaging fields/order')
    no_nul(df,['off_code',*META])
    return df.select(*IDENTITY,F.to_json(F.struct(*[F.col(c) for c in META]),{'ignoreNullFields':'false'}).alias('off_metadata'))


def category_keys(df):
    from pyspark.sql import functions as F
    require(df.filter(F.col('category_value').isNull() | (F.length(F.trim('category_value'))==0) | F.col('namespace').isNull() | ~F.col('namespace').isin(*NAMES)).count()==0,'Invalid category values')
    no_nul(df,['category_value'])
    return df.withColumn('category_sha256',F.unhex(F.sha2('category_value',256)))


def write_payload(df,name,keys,expected,manifest):
    from pyspark.sql import functions as F
    from pyspark import StorageLevel
    df=df.select(*SPECS[name]).persist(StorageLevel.DISK_ONLY)
    try:
        validate_keys(df,keys,expected)
        dest=WORK/name
        # A JSON transport-size proxy, not a PostgreSQL heap/index/WAL size estimate.
        logical=df.agg(F.sum(F.octet_length(F.to_json(F.struct(*df.columns),{'ignoreNullFields':'false'}))).alias('n')).first().n
        df.write.mode('errorifexists').parquet(str(dest))
        back=df.sparkSession.read.parquet(str(dest))
        same(df,back,name+' readback')
        files=list(dest.glob('*.parquet'))
        require(bool(files) and (dest/'_SUCCESS').is_file(),'Incomplete payload output: '+name)
        manifest[name]={'rows':expected,'columns':df.columns,'schema':df.schema.simpleString(),
                        'parquet_bytes':sum(f.stat().st_size for f in files),
                        'json_transport_bytes':int(logical),'readback_digest_mismatches':0}
        print('PASS:',name,expected,'rows; read-back verified',flush=True)
    finally:
        df.unpersist()


def self_test(spark):
    from pyspark.sql import functions as F, types as T
    rows=spark.createDataFrame([(1,'a', ['ok','\\u0000']), (2,'b',['bad\x00']), (3,'c',None)], 'record_id long, category_value string, tags array<string>')
    found=rows.filter(text_nul(F.col('tags'),rows.schema['tags'].dataType)).select('record_id').collect()
    require([r.record_id for r in found]==[2],'NUL detection fixture failed')
    nested=spark.createDataFrame([([('ok',)],),([('x\x00',)],),(None,)],'pack array<struct<material:string>>')
    require(nested.filter(text_nul(F.col('pack'),nested.schema['pack'].dataType)).count()==1,'Nested NUL fixture failed')
    c=category_keys(spark.createDataFrame([('off_category','en:test'),('off_food_group','en:test')],'namespace string, category_value string'))
    validate_keys(c,['namespace','category_sha256'],2)
    require(bytes(c.first().category_sha256)==hashlib.sha256(b'en:test').digest(),'Category SHA fixture failed')
    for bad in (lambda:validate_keys(c.unionByName(c),['namespace','category_sha256'],4), lambda:no_nul(rows,['tags']), lambda:category_keys(spark.createDataFrame([('wrong','x')],'namespace string, category_value string'))):
        try: bad()
        except RuntimeError: pass
        else: raise RuntimeError('Negative fixture accepted')
    print('PASS: real/nested NUL, literal escape, category SHA, namespace and duplicate-key fixtures',flush=True)


def live(spark,browse,category_report):
    from pyspark.sql import functions as F
    from pyspark import StorageLevel
    from src.integration import prepare_p25b1_off_enrichment as b1, prepare_p25b2_record_mapping as b2
    from src.integration import prepare_p25b3_usda_enrichment as b3, prepare_p25c1_category_index as c1
    from src.integration import prepare_p25c2_browse_catalogue as c2, prepare_p25d1_image_candidates as d1
    start=time.perf_counter(); manifest={}; held=[]
    def read(path): return spark.read.parquet(str(DATA/path))
    def hold(df):
        df=df.persist(StorageLevel.DISK_ONLY); held.append(df); return df
    try:
        print('STAGE 1: exact staged identity and product payload',flush=True)
        off=read('p25b1_off_enrichment/products')
        mp=read('p25b2_record_mapping/mapping').select(*IDENTITY)
        b2.validate_mapping(mp,N)
        require(b1.verify_output(off,N)==b2.METRICS,'OFF coverage mismatch')
        joined=hold(off.join(mp,KEYS,'left'))
        b2.validate_mapping(joined,N)
        same(joined.select(*IDENTITY),mp,'OFF identity')
        WORK.mkdir(exist_ok=False)
        write_payload(json_metadata(joined),'product_metadata',['record_id'],N,manifest)
        print('STAGE 2: verify USDA staged identities and category fields',flush=True)
        usda=read('p25b3_usda_enrichment/products')
        require(b3.metrics(usda)==c1.EXPECTED_USDA,'USDA coverage mismatch')
        require(usda.select(*IDENTITY).join(mp,IDENTITY,'left_anti').count()==0,'USDA identity mismatch')
        for c in ('fdc_id','branded_food_category','food_category_id'):
            require(usda.filter(F.col(c).isNotNull() & (F.length(F.trim(c))==0)).count()==0,'Blank USDA field: '+c)
        no_nul(usda,['fdc_id','branded_food_category','food_category_id'])
        write_payload(usda,'usda_metadata',['record_id'],NU,manifest)
        print('STAGE 3: rederive exact memberships and reconcile category dictionary',flush=True)
        members=hold(read('p25c1_category_index/memberships').select(*c1.COLS))
        same(c1.memberships(joined.select('record_id','categories_tags','food_groups_tags'),usda),members,'category source memberships')
        cats=hold(read('p25c1_category_index/categories').select('namespace','category_value','product_count'))
        same(c1.dictionary(members),cats,'category dictionary')
        require(c1.stats(members,cats,mp,c1.EXPECTED_COVERAGE)==category_report,'Category metrics mismatch')
        # Binary SHA-256 matches SQL bytea; unique composite key rejects collisions.
        hashed=category_keys(cats).withColumnRenamed('product_count','snapshot_product_count')
        write_payload(hashed,'categories',['namespace','category_sha256'],COUNTS['categories'],manifest)
        m=members.withColumn('category_sha256',F.unhex(F.sha2('category_value',256)))
        write_payload(m,'category_memberships',['namespace','category_sha256','record_id'],COUNTS['category_memberships'],manifest)
        selected=cats.filter((F.col('namespace')==c2.NAMESPACE)&F.col('category_value').isin(*[s[0] for s in c2.SHORTCUTS]))
        shortcuts=c2.build_shortcuts([r.asDict() for r in selected.collect()])
        require(browse=={'schema_version':1,'data_source':'staged_catalogue_snapshot','shortcuts':shortcuts},'Browse aliases or source counts changed')
        s=spark.createDataFrame([(r['order'],r['namespace'],r['category_value'],r['display_name']) for r in shortcuts],'display_order int, namespace string, category_value string, display_name string')
        write_payload(category_keys(s),'browse_shortcuts',['display_order'],8,manifest)
        print('STAGE 4: rederive image selections and validate image payload',flush=True)
        images=read('p25d1_image_candidates/candidates')
        same(d1.project(d1.select_candidates(joined.select(*IDENTITY,'front_image_refs'))),images,'image selection')
        b2.validate_mapping(images,NI)
        require(images.filter(null_key(SPECS['image_candidates']) | ~F.col('image_key').rlike(r'^front_[a-z]{2}\z') | (F.col('image_id')<=0) | (F.col('revision')<=0) | ~F.col('height_400').between(1,400) | ~F.col('width_400').between(1,400)).count()==0,'Invalid image reference')
        images=images.withColumn('image_id',F.col('image_id').cast('long')).withColumn('revision',F.col('revision').cast('long')).withColumn('height_400',F.col('height_400').cast('int')).withColumn('width_400',F.col('width_400').cast('int'))
        write_payload(images,'image_candidates',['record_id'],NI,manifest)
        require(set(manifest)==set(COUNTS) and all(manifest[t]['rows']==n for t,n in COUNTS.items()),'Incomplete manifest')
        result={'experiment':'P2.5e.2','spark_version':spark.version,'tables':manifest,'total_rows':sum(COUNTS.values()),'total_parquet_bytes':sum(t['parquet_bytes'] for t in manifest.values()),'total_json_transport_bytes':sum(t['json_transport_bytes'] for t in manifest.values()),'host_free_bytes_after':shutil.disk_usage(ROOT).free,'elapsed_seconds':round(time.perf_counter()-start,2),'limitations':['SQL-shaped staged data only; JSONB/bytea conversion and actual DB constraints require SQL rehearsal.','Transport byte count is not PostgreSQL storage, indexes, temporary space or WAL.','Live serving identity and checked USDA links must be revalidated under lock before loading.','No database writes, external requests, image downloads or telemetry.']}
        (WORK/'report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        require(not OUT.exists() and not OUT.is_symlink(),'Output appeared during execution')
        WORK.rename(OUT)
        print(json.dumps(result,indent=2),flush=True)
        print('SUCCESS: P2.5e.2 six staged load payloads published; no DB changes',flush=True)
    finally:
        for df in reversed(held): df.unpersist()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group(required=True)
    for opt in ('check','self-test','live'): modes.add_argument('--'+opt,action='store_true')
    args=p.parse_args()
    if args.check:
        guard(); return
    inputs=guard() if args.live else None
    from pyspark.sql import SparkSession
    spark=(SparkSession.builder.appName('P2.5e2 bulk load payloads').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        self_test(spark)
        if args.live: live(spark,*inputs)
    finally: spark.stop()

if __name__=='__main__': main()
