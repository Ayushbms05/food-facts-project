"""P2.5b.1: extract source-backed OFF enrichment into isolated Parquet.
No PostgreSQL writes or image retrieval. Use Java 17 and the project .venv.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time

from pyspark import StorageLevel
from pyspark.sql import SparkSession, functions as F
from src.integration import prepare_i8_3_catalogue_full as full
from src.integration import prepare_i8_3_catalogue_pilot as pilot
from src.integration import load_i8_3_catalogue_full_v2 as loader

BASE = '912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5'
BRANCH = 'feature/phase2-extended-product-info'
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data/backend/p25b1_off_enrichment'
WORK = OUT.with_name(OUT.name + '.inprogress')
EXPECTED = 4_693_004
NUL_COUNTS = {'product_name': 3, 'brands': 2, 'ingredients_raw': 7, 'ingredients_en': 5}
TAGS = ['categories_tags', 'food_groups_tags', 'ingredients_tags', 'labels_tags',
        'packaging_tags', 'data_quality_errors_tags']
TEXT = ['categories', 'compared_to_category', 'product_quantity', 'product_quantity_unit',
        'origins', 'manufacturing_places']
NUM = ['ingredients_n', 'known_ingredients_n', 'created_t', 'last_modified_t']
PACK = ['material', 'number_of_units', 'quantity_per_unit', 'quantity_per_unit_unit',
        'quantity_per_unit_value', 'recycling', 'shape', 'weight_measured']
FIELDS = TAGS + TEXT + NUM + ['images', 'packagings']


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def guard():
    require(Path.cwd().resolve() == ROOT, 'Run from repository root')
    require(git('rev-parse', 'HEAD') == BASE and git('branch', '--show-current') == BRANCH,
            'Unexpected branch or HEAD')
    require(not git('status', '--porcelain', '--', 'src/integration/prepare_i8_3_catalogue_full.py',
                    'src/integration/prepare_i8_3_catalogue_pilot.py',
                    'src/integration/load_i8_3_catalogue_full_v2.py'), 'Original ETL changed')
    require(not OUT.exists() and not WORK.exists(), 'Output or incomplete output already exists; inspect it, never overwrite')
    require(not OUT.is_symlink() and not WORK.is_symlink(), 'Symlink output not allowed')
    require(subprocess.run(['git','-C',str(ROOT),'check-ignore','-q',str(OUT.relative_to(ROOT))]).returncode == 0
            and subprocess.run(['git','-C',str(ROOT),'check-ignore','-q',str(WORK.relative_to(ROOT))]).returncode == 0,
            'Output and work directories must be ignored by Git')
    require(pilot.RAW.exists() and (loader.DATA / 'off_products').exists(), 'Source or staged Parquet missing')
    require(shutil.disk_usage(ROOT).free >= 40*1024**3, 'At least 40 GiB free required')


def nonblank(c):
    return c.isNotNull() & (F.length(F.trim(c)) > 0)


def tags(c):
    # Preserve absent arrays (NULL) separately from present-but-empty arrays.
    return F.array_distinct(F.transform(F.filter(c, lambda x: nonblank(x)), lambda x: F.trim(x)))


def front(x):
    key = F.lower(F.trim(x.getField('key')))
    sz = x.getField('sizes').getField('400')
    return (key.rlike(r'^front(_[a-z]{2,3}([-_][a-z0-9]+)*)?$') &
            (x.getField('imgid') > 0) & (x.getField('rev') > 0) &
            (sz.getField('h') > 0) & (sz.getField('w') > 0))


def front_refs(c):
    # Explicit allowlist: never copy image uploader, contributor IDs or URLs.
    return F.array_distinct(F.transform(F.filter(c, front), lambda x: F.struct(
        F.trim(x.getField('key')).alias('key'), x.getField('imgid').alias('imgid'),
        x.getField('rev').alias('rev'), x.getField('sizes').getField('400').getField('h').alias('height_400'),
        x.getField('sizes').getField('400').getField('w').alias('width_400'))))


def metadata(df):
    return df.select('gtin14', *[tags(F.col(c)).alias(c) for c in TAGS],
        *[F.when(nonblank(F.col(c)), F.trim(F.col(c))).alias(c) for c in TEXT],
        *[F.col(c) for c in NUM],
        F.transform(F.filter('packagings', lambda x: x.isNotNull()),
                    lambda x: F.struct(*[x.getField(c).alias(c) for c in PACK])).alias('packagings'),
        front_refs(F.col('images')).alias('front_image_refs'))


def fingerprint(df):
    # Match original loader's canonical JSON hashing, including null fields and column order.
    corrected = df.select(*[loader.replace_nul(F.col(c)).alias(c) if c in NUL_COUNTS else F.col(c) for c in df.columns])
    return corrected.select('gtin14', 'off_code', F.sha2(F.to_json(F.struct(*[F.col(c) for c in corrected.columns]),
                        {'ignoreNullFields':'false'}), 256).alias('serving_projection_sha256'))


def singletons(df):
    groups = df.groupBy('gtin14').count()
    conflicts = groups.filter('count > 1')
    return df.join(conflicts.select('gtin14'), 'gtin14', 'left_anti'), groups, conflicts


def verify_output(df, expected):
    row = df.agg(F.count('*').alias('rows'), F.countDistinct('gtin14').alias('keys'),
        F.count(F.when(F.col('gtin14').isNull() | ~F.col('gtin14').rlike(r'^[0-9]{14}$') |
                       F.col('off_code').isNull() | F.col('serving_projection_sha256').isNull() |
                       ~F.col('serving_projection_sha256').rlike(r'^[0-9a-f]{64}$'), 1)).alias('invalid_identity'),
        *[F.count(F.when(F.size(c) > 0, 1)).alias(c) for c in TAGS + ['packagings', 'front_image_refs']],
        F.count(F.when(F.col('last_modified_t') > 0, 1)).alias('positive_last_modified')).first().asDict()
    require(row['rows'] == row['keys'] == expected and row['invalid_identity'] == 0, 'Output identity/count mismatch')
    return row


def self_test(spark):
    raw = spark.createDataFrame([('a', [' en:tea ', None, '', 'en:tea']), ('b', None), ('c', [])], 'id string, t array<string>')
    got = [r.t for r in raw.select('id', tags(F.col('t')).alias('t')).orderBy('id').collect()]
    require(got == [['en:tea'], None, []], 'Tag cleanup/null fixture failed')
    im_schema = 'id string, images array<struct<key:string,imgid:int,rev:int,sizes:struct<`400`:struct<h:int,w:int>>,uploader:string>>'
    valid = ('front_en', 1, 2, ((400, 350),), 'fixture-contributor')
    invalid = [('ingredients_en', 1, 2, ((400,350),), 'fixture'), ('front_fr', 0, 2, ((400,350),), None),
               ('front_de', 1, 2, ((0,350),), None), ('front_es', 1, 0, ((400,350),), None)]
    imgs = spark.createDataFrame([('a', [valid, valid, None, *invalid]), ('b', None), ('c', [])], im_schema)
    result = imgs.select('id', front_refs(F.col('images')).alias('refs')).orderBy('id').collect()
    require(len(result[0].refs) == 1 and result[0].refs[0].asDict() == {'key':'front_en','imgid':1,'rev':2,'height_400':400,'width_400':350}
            and result[1].refs is None and result[2].refs == [], 'Front image fixture failed')
    a = spark.createDataFrame([('00000000000017', '17'), ('00000000000017', 'alias'), ('00000000000024', '24')], 'gtin14 string, off_code string')
    only, groups, conflicts = singletons(a)
    require(only.count() == 1 and groups.count() == 2 and conflicts.first()['count'] == 2, 'Singleton fixture failed')
    p = spark.createDataFrame([('00000000000024','24','a\x00b'), ('00000000000031','31',None)], 'gtin14 string, off_code string, product_name string')
    q = p.withColumn('product_name', loader.replace_nul(F.col('product_name')))
    require(fingerprint(p).orderBy('gtin14').collect() == fingerprint(q).orderBy('gtin14').collect(), 'Historical NUL fingerprint fixture failed')
    # Exercise actual metadata projection, including packaging and nullable fields.
    test = imgs.filter("id = 'a'").withColumn('gtin14', F.lit('00000000000024'))
    for c in TAGS: test = test.withColumn(c, F.array(F.lit(' en:test ')))
    for c in TEXT: test = test.withColumn(c, F.lit(' test '))
    for c in NUM: test = test.withColumn(c, F.lit(1).cast('long'))
    pack_schema = 'array<struct<material:string,number_of_units:long,quantity_per_unit:string,quantity_per_unit_unit:string,quantity_per_unit_value:string,recycling:string,shape:string,weight_measured:float>>'
    test = test.withColumn('packagings', F.from_json(F.lit('[null,{"material":"en:paper","number_of_units":2}]'), pack_schema))
    r = metadata(test).first()
    require(r.categories_tags == ['en:test'] and r.categories == 'test' and len(r.packagings) == 1 and r.packagings[0].number_of_units == 2 and len(r.front_image_refs) == 1, 'Metadata projection fixture failed')
    print('PASS: tag nulls/dedup, front refs/privacy, duplicate exclusion, NUL fingerprint, packaging projection fixtures', flush=True)


def live(spark):
    from pyspark.sql import types as T
    start = time.perf_counter()
    guard()
    raw = spark.read.parquet(str(pilot.RAW))
    cols = list(dict.fromkeys(pilot.RAW_COLS + FIELDS))
    require(set(cols) <= set(raw.columns), 'Original metadata fields missing')
    accepted = full.barcode_status(raw.select(*cols)).filter("row_status = 'active_valid'").persist(StorageLevel.DISK_ONLY)
    output = None
    try:
        require(accepted.count() == 4_693_098, 'Accepted row count mismatch')
        staged = spark.read.parquet(str(loader.DATA / 'off_products'))
        projection = pilot.prepare_products(accepted)
        require(len(projection.columns) == 24 and projection.columns == staged.columns, 'Projection fields changed')
        print('STAGE 1: revalidate source -> original staged projection', flush=True)
        missing, extra = loader.compare(projection, staged)
        require((missing, extra) == (0, 0), 'Source/staged digest mismatch; stop')
        print('PASS: missing_digest_rows=0, extra_digest_rows=0', flush=True)
        strings = [f.name for f in staged.schema if isinstance(f.dataType, T.StringType)]
        observed = staged.agg(*[F.count(F.when(F.instr(F.col(c), '\x00') > 0, 1)).alias(c) for c in strings]).first().asDict()
        require({k:v for k,v in observed.items() if v} == NUL_COUNTS, 'Historical NUL counts mismatch')
        print('STAGE 2: exclude globally conflicting GTINs', flush=True)
        unique, groups, conflicts = singletons(accepted)
        conflict_rows = conflicts.agg(F.count('*').alias('keys'), F.sum('count').alias('rows')).first()
        require((conflict_rows['keys'], conflict_rows['rows']) == (47, 94), 'Unexpected conflict population')
        print('STAGE 3: build metadata and corrected serving fingerprints', flush=True)
        output = metadata(unique).join(fingerprint(pilot.prepare_products(unique)), 'gtin14', 'inner')\
            .select('gtin14','off_code','serving_projection_sha256', *TAGS, *TEXT, *NUM, 'packagings','front_image_refs')\
            .persist(StorageLevel.DISK_ONLY)
        metrics = verify_output(output, EXPECTED)
        for k, previous in [('categories_tags',1886696),('food_groups_tags',1478707),('front_image_refs',3487636),('packagings',409573),('labels_tags',1264702)]:
            require(previous-94 <= metrics[k] <= previous, f'Coverage changed outside excluded-record bound: {k}')
        print('STAGE 4: write isolated Parquet and verify read-back', flush=True)
        WORK.mkdir(exist_ok=False)
        output.write.mode('errorifexists').parquet(str(WORK/'products'))
        readback = spark.read.parquet(str(WORK/'products'))
        require(verify_output(readback, EXPECTED) == metrics, 'Parquet read-back metrics mismatch')
        require(loader.compare(output, readback) == (0, 0), 'Parquet read-back digest mismatch')
        report = {'experiment':'P2.5b.1', 'source':'OFF local snapshot', 'spark_version':spark.version,
                  'source_projection_missing':missing, 'source_projection_extra':extra, 'excluded_conflict_keys':47,
                  'excluded_conflicting_rows':94, 'metrics':metrics, 'readback_digest_mismatches':0,
                  'elapsed_seconds':round(time.perf_counter()-start,2),
                  'limitations':['Staged only; revalidate fingerprints against live DB before any load.',
                    'Image references are metadata only; no reachability check.', 'No USDA enrichment, record_id assignment, or database writes.']}
        (WORK/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        require(not OUT.exists(), 'Output appeared during run; inspect manually')
        WORK.rename(OUT)
        print(json.dumps(report, indent=2), flush=True)
        print('SUCCESS: P2.5b.1 verified enrichment Parquet published; no database changes', flush=True)
    finally:
        if output is not None: output.unpersist()
        accepted.unpersist()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--self-test', action='store_true')
    mode.add_argument('--live', action='store_true')
    args = ap.parse_args()
    if args.live: guard()
    spark = (SparkSession.builder.appName('P2.5b1 OFF enrichment').master('local[2]')
             .config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64')
             .config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256')
             .config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1')
             .config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        self_test(spark)
        if args.live: live(spark)
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
