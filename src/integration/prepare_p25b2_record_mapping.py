"""P2.5b.2: map verified OFF enrichment keys to live serving record IDs.
Read-only JDBC; isolated ignored Parquet output. Java 17, project .venv.
Do not run concurrently with catalogue writers. Recheck before a later DB load.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import zipfile

from pyspark import StorageLevel
from pyspark.sql import SparkSession, functions as F
from src.integration import prepare_p25b1_off_enrichment as b1
from src.integration import load_i8_3_catalogue_full_v2 as loader

ROOT = b1.ROOT
OUT = ROOT / 'data/backend/p25b2_record_mapping'
WORK = OUT.with_name(OUT.name + '.inprogress')
N = 4_693_098
EXPECTED = 4_693_004
KEYS = ['gtin14', 'off_code', 'serving_projection_sha256']
METRICS = {'rows': EXPECTED, 'keys': EXPECTED, 'invalid_identity': 0,
           'categories_tags':1886630, 'food_groups_tags':1478653,
           'ingredients_tags':1276830, 'labels_tags':1264670,
           'packaging_tags':365998, 'data_quality_errors_tags':174032,
           'packagings':409542, 'front_image_refs':3487547,
           'positive_last_modified':EXPECTED}
JAR_VERSION = '42.7.14'
B1_SHA256 = '45ec63bbd46de517baa437e38cf13cbfa5e1dc2d3011826848cea3d9ff7b8431'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def guard():
    require(Path.cwd().resolve() == ROOT, 'Run from repository root')
    require(b1.git('rev-parse','HEAD') == b1.BASE and b1.git('branch','--show-current') == b1.BRANCH, 'Unexpected branch or baseline')
    require(not b1.git('status','--porcelain','--','src/integration/prepare_i8_3_catalogue_full.py','src/integration/prepare_i8_3_catalogue_pilot.py','src/integration/load_i8_3_catalogue_full_v2.py'), 'Original ETL changed')
    require(hashlib.sha256(Path(b1.__file__).read_bytes()).hexdigest() == B1_SHA256, 'P2.5b.1 source changed')
    require((b1.OUT/'products'/'_SUCCESS').is_file(), 'Missing completed enrichment Parquet')
    report = json.loads((b1.OUT/'report.json').read_text(encoding='utf-8'))
    require(report.get('experiment') == 'P2.5b.1' and report.get('metrics') == METRICS and report.get('readback_digest_mismatches') == 0 and report.get('source_projection_missing') == report.get('source_projection_extra') == 0 and report.get('excluded_conflict_keys') == 47 and report.get('excluded_conflicting_rows') == 94, 'Unexpected P2.5b.1 report')
    for path in (OUT, WORK):
        require(not path.exists() and not path.is_symlink(), 'Output or incomplete output already exists; inspect manually')
        require(subprocess.run(['git','check-ignore','-q',str(path.relative_to(ROOT))]).returncode == 0, 'Output must be Git ignored')
    require(shutil.disk_usage(ROOT).free >= 40*1024**3, 'At least 40 GiB free required')
    print('PASS: branch, ETL hashes, completed enrichment report, output and storage guards', flush=True)


def jdbc_jar(explicit):
    if explicit:
        paths = [Path(explicit).expanduser()]
    else:
        home = Path.home()
        paths = list(home.glob(f'.ivy2*/jars/org.postgresql_postgresql-{JAR_VERSION}.jar'))
        paths += list(home.glob(f'.m2/repository/org/postgresql/postgresql/{JAR_VERSION}/postgresql-{JAR_VERSION}.jar'))
    good = []
    for p in paths:
        if p.is_file() and p.name in (f'org.postgresql_postgresql-{JAR_VERSION}.jar', f'postgresql-{JAR_VERSION}.jar'):
            try:
                with zipfile.ZipFile(p) as z:
                    if 'org/postgresql/Driver.class' in z.namelist():
                        good.append(p.resolve())
            except (OSError, zipfile.BadZipFile):
                pass
    require(good, 'Cached JDBC driver 42.7.14 missing; use --jdbc-jar (no downloads)')
    return sorted(set(good))[0]


def serving_keys(df, columns):
    # Same JSON field order and explicit nulls as b1.fingerprint. The live DB
    # already contains the four corrected text fields, so no mutation needed.
    return df.select('record_id','gtin14','off_code','conflict_count',
        F.sha2(F.to_json(F.struct(*[F.col(c) for c in columns]),
                       {'ignoreNullFields':'false'}),256).alias('serving_projection_sha256'))


def validate_serving(df, expected):
    # Includes orphan conflict-table rows from FULL JOIN (invalid null IDs).
    totals = df.agg(F.count('*').alias('rows'), F.countDistinct('record_id').alias('ids'),
        F.count(F.when(F.col('record_id').isNull() | (F.col('record_id') <= 0) |
                       F.col('gtin14').isNull() | ~F.col('gtin14').rlike(r'^[0-9]{14}$') |
                       F.col('off_code').isNull(),1)).alias('invalid')).first().asDict()
    require(totals['rows'] == totals['ids'] == expected[0] and totals['invalid'] == 0, 'Serving record identity/count mismatch')
    groups = df.groupBy('gtin14').agg(F.count('*').alias('n'),F.count('conflict_count').alias('present'),
                        F.min('conflict_count').alias('low'),F.max('conflict_count').alias('high'))
    invalid = ((F.col('n') == 1) & (F.col('present') != 0)) | ((F.col('n') > 1) &
        ((F.col('present') != F.col('n')) | (F.col('low') != F.col('n')) | (F.col('high') != F.col('n'))))
    stats = groups.agg(F.count('*').alias('keys'),F.count(F.when(F.col('n') > 1,1)).alias('conflict_keys'),
             F.coalesce(F.sum(F.when(F.col('n')>1,F.col('n'))),F.lit(0)).alias('conflict_rows'),
             F.count(F.when(invalid,1)).alias('conflict_mismatches')).first().asDict()
    require(tuple(stats[k] for k in ('keys','conflict_keys','conflict_rows','conflict_mismatches')) == expected[1:], 'Serving GTIN/conflict reconciliation mismatch')
    return df.filter(F.col('conflict_count').isNull()).select('record_id',*KEYS), {**totals,**stats}


def validate_mapping(df, expected):
    stats = df.agg(F.count('*').alias('rows'),F.countDistinct('gtin14').alias('keys'),F.countDistinct('record_id').alias('ids'),
        F.count(F.when(F.col('record_id').isNull() | (F.col('record_id') <= 0) | F.col('gtin14').isNull() |
                       ~F.col('gtin14').rlike(r'^[0-9]{14}$') | F.col('off_code').isNull() |
                       F.col('serving_projection_sha256').isNull() | ~F.col('serving_projection_sha256').rlike(r'^[a-f0-9]{64}$'),1)).alias('invalid')).first().asDict()
    require(stats['rows'] == stats['keys'] == stats['ids'] == expected and stats['invalid'] == 0, 'Mapping incomplete, ambiguous or fingerprint mismatch')
    return stats


def map_keys(enriched, singleton):
    # Left join on all three identity fields. Any mismatch leaves a null ID.
    return enriched.select(*KEYS).join(singleton, KEYS, 'left').select('record_id',*KEYS)


def reject(call):
    try:
        call()
    except RuntimeError:
        return
    raise RuntimeError('Negative fixture unexpectedly accepted')


def self_test(spark):
    cols = ['gtin14','off_code','product_name']
    schema = 'record_id long, gtin14 string, off_code string, product_name string, conflict_count long'
    rows = [(11,'00000000000017','17','a b',None),(22,'00000000000024','24','tea',None),
            (33,'00000000000031','31','x',2),(44,'00000000000031','31','y',2)]
    live = spark.createDataFrame(rows,schema)
    actual = serving_keys(live,cols)
    singleton,_ = validate_serving(actual,(4,3,1,2,0))
    raw = spark.createDataFrame([('00000000000017','17','a\x00b'),('00000000000024','24','tea')], 'gtin14 string, off_code string, product_name string')
    enriched = b1.fingerprint(raw)
    mapped = map_keys(enriched,singleton)
    validate_mapping(mapped,2)
    require([r.record_id for r in mapped.orderBy('gtin14').collect()] == [11,22],'Record ID fixture failed')
    reject(lambda: validate_mapping(map_keys(enriched.withColumn('serving_projection_sha256',F.lit('0'*64)),singleton),2))
    reject(lambda: validate_mapping(map_keys(enriched.withColumn('off_code',F.lit('wrong')),singleton),2))
    reject(lambda: validate_mapping(mapped.unionByName(mapped.limit(1)),2))
    reject(lambda: validate_serving(serving_keys(live.withColumn('conflict_count',F.lit(None).cast('long')),cols),(4,3,1,2,0)))
    reject(lambda: validate_serving(serving_keys(live.withColumn('record_id',F.lit(1).cast('long')),cols),(4,3,1,2,0)))
    require(loader.compare(mapped,mapped.orderBy(F.desc('record_id'))) == (0,0),'Read-back digest fixture failed')
    print('PASS: exact fingerprints, historical NUL, real record IDs, duplicate/mismatch rejection and digest fixtures',flush=True)


def live(spark,password):
    start = time.perf_counter()
    enriched = spark.read.parquet(str(b1.OUT/'products'))
    require(b1.verify_output(enriched,EXPECTED) == METRICS,'Enrichment read-back metrics changed')
    columns = spark.read.parquet(str(loader.DATA/'off_products')).columns
    require(len(columns) == 24 and all(re.fullmatch('[a-z][a-z0-9_]*',c) for c in columns) and set(['gtin14','off_code']) <= set(columns), 'Unexpected original schema')
    props = {'user':'food_admin','password':password,'driver':'org.postgresql.Driver','fetchsize':'1000','readOnly':'true','connectTimeout':'10','options':'-c default_transaction_read_only=on -c statement_timeout=900000'}
    probe = spark.read.jdbc(loader.URL,"(SELECT current_setting('transaction_read_only') AS ro, current_database() AS db) q",properties=props).first()
    require(probe.ro == 'on' and probe.db == 'foodfacts','Read-only JDBC guard failed')
    query = '(SELECT p.record_id, '+', '.join('p."'+c+'"' for c in columns)+', c.record_count AS conflict_count FROM catalogue.off_products p FULL OUTER JOIN catalogue.barcode_conflicts c ON p.gtin14=c.gtin14) q'
    print('STAGE 1: read-only serving snapshot and canonical fingerprints',flush=True)
    db = spark.read.jdbc(loader.URL,query,properties=props)
    require(db.select(*columns).schema.simpleString() == spark.read.parquet(str(loader.DATA/'off_products')).schema.simpleString(), 'JDBC projection type mismatch')
    # Cache only compact identities, not the complete product texts.
    actual = serving_keys(db,columns).persist(StorageLevel.DISK_ONLY)
    mapped = None
    try:
        require(actual.rdd.getNumPartitions() == 1, 'Expected single JDBC partition')
        singleton, serving_stats = validate_serving(actual,(N,4693051,47,94,0))
        print('PASS: serving counts, unique IDs and conflict-table reconciliation',flush=True)
        print('STAGE 2: join on GTIN, source code and full projection fingerprint',flush=True)
        mapped = map_keys(enriched,singleton).persist(StorageLevel.DISK_ONLY)
        metrics = validate_mapping(mapped,EXPECTED)
        require(loader.compare(mapped,singleton.select('record_id',*KEYS)) == (0,0),'Mapped vs serving singleton identities mismatch')
        print('PASS: all singleton identities reconcile in both directions',flush=True)
        print('STAGE 3: write isolated mapping and verify read-back',flush=True)
        WORK.mkdir(exist_ok=False)
        mapped.write.mode('errorifexists').parquet(str(WORK/'mapping'))
        readback = spark.read.parquet(str(WORK/'mapping'))
        require(validate_mapping(readback,EXPECTED) == metrics,'Mapping read-back counts changed')
        require(loader.compare(mapped,readback) == (0,0),'Mapping read-back digest mismatch')
        report = {'experiment':'P2.5b.2','spark_version':spark.version,'serving':serving_stats,'mapping':metrics,
                  'singleton_digest_mismatches':0,'readback_digest_mismatches':0,
                  'elapsed_seconds':round(time.perf_counter()-start,2),
                  'limitations':['Mapping describes the audited serving snapshot; revalidate under lock before load.',
                                 'Metadata contents not independently re-audited; no image fetching, USDA or DB writes.']}
        (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        require(not OUT.exists(),'Output appeared during execution; inspect manually')
        WORK.rename(OUT)
        print(json.dumps(report,indent=2),flush=True)
        print('SUCCESS: P2.5b.2 verified record-ID mapping published; no database changes',flush=True)
    finally:
        if mapped is not None: mapped.unpersist()
        actual.unpersist()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): mode.add_argument(flag,action='store_true')
    ap.add_argument('--jdbc-jar')
    args = ap.parse_args()
    spark = None
    password = None
    try:
        if not args.self_test: guard()
        jar = None if args.self_test else jdbc_jar(args.jdbc_jar)
        if args.check:
            print('PASS: cached JDBC driver; no Spark or database connection',flush=True)
            return
        if args.live:
            values = re.findall(r'^POSTGRES_PASSWORD=([0-9a-f]{48})$',(ROOT/'infra/.env').read_text(),re.M)
            require(len(values)==1,'Expected local database credential; never upload env')
            password=values[0]
        builder=(SparkSession.builder.appName('P2.5b2 Record Mapping').master('local[2]')
            .config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64')
            .config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256')
            .config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1')
            .config('spark.ui.enabled','false').config('spark.redaction.regex','(?i)secret|password|token|access[.]?key'))
        if jar: builder=builder.config('spark.jars',str(jar))
        spark=builder.getOrCreate()
        spark.sparkContext.setLogLevel('ERROR')
        self_test(spark)
        if args.live: live(spark,password)
    except Exception as exc:
        msg=str(exc) if type(exc) is RuntimeError else type(exc).__name__+'; inspect local Spark/DB diagnostics privately'
        if password: msg=msg.replace(password,'[REDACTED]')
        print('FAIL: '+msg[:500],file=sys.stderr,flush=True)
        raise SystemExit(1) from None
    finally:
        if spark is not None: spark.stop()


if __name__=='__main__': main()
