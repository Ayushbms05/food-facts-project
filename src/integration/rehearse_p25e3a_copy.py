"""P2.5e.3a: bounded real-payload COPY rehearsal, always rolled back."""
import argparse
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

from src.integration import prepare_p25e2_load_payloads as e2
ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / 'infra/migrations/p2_5e1_enrichment_schema_dry_run.sql'
ORDER = ('product_metadata','usda_metadata','categories','category_memberships','browse_shortcuts','image_candidates')
MAX_ROWS = 4096
MAX_BYTES = 32 * 1024**2
MODULE_HASH = 'b646985ac25c73648a8b84b3209efc7eccbb34029719dbe79039e1b38d7e12e8'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def guard():
    require(Path.cwd().resolve()==ROOT,'Run from repo root')
    require(e2.git('rev-parse','HEAD')==e2.BASE and e2.git('branch','--show-current')==e2.BRANCH,'Wrong branch/baseline')
    require(not e2.git('status','--porcelain','--',*e2.ORIGINAL),'Original ETL changed')
    for name,digest in {**e2.HASHES,'src/integration/prepare_p25e2_load_payloads.py':MODULE_HASH}.items():
        p=ROOT/name
        require(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==digest,'Source mismatch: '+name)
    r=e2.report('p25e2_load_payloads','P2.5e.2',ORDER)
    require(r['total_rows']==sum(e2.COUNTS.values()) and set(r['tables'])==set(ORDER),'Manifest mismatch')
    for name in ORDER:
        info=r['tables'][name]
        require(info['rows']==e2.COUNTS[name] and info['columns']==e2.SPECS[name] and info['readback_digest_mismatches']==0,'Manifest mismatch: '+name)
        files=list((e2.OUT/name).glob('*.parquet'))
        require(files and all(p.is_file() and not p.is_symlink() for p in files) and sum(p.stat().st_size for p in files)==info['parquet_bytes'],'Payload file size mismatch: '+name)
    require(shutil.disk_usage(ROOT).free>=40*1024**3,'Insufficient host free space')
    print('PASS: exact upstream sources, manifests, file sizes and host space',flush=True)
    return r


def copy_value(value):
    if value is None: return r'\N'
    if isinstance(value,(bytes,bytearray)): value=r'\x'+bytes(value).hex()
    elif type(value) is int: value=str(value)
    require(isinstance(value,str) and '\x00' not in value,'Invalid COPY value')
    return value.replace('\\','\\\\').replace('\t','\\t').replace('\n','\\n').replace('\r','\\r')


def copy_block(name, rows):
    cols=e2.SPECS[name]
    return 'COPY pg_temp.rehearse_'+name+' ('+', '.join(cols)+') FROM STDIN;\n'+''.join('\t'.join(copy_value(row[c]) for c in cols)+'\n' for row in rows)+'\\.\n'


def self_test():
    assert copy_value(None)==r'\N'
    assert copy_value(r'\N')==r'\\N'
    assert copy_value(r'\.')==r'\\.'
    assert copy_value('a\tb\nc\rd')==r'a\tb\nc\rd'
    assert copy_value(bytes([0,255]))==r'\\x00ff'
    assert copy_value('नमस्ते')=='नमस्ते'
    try: copy_value('a\x00b')
    except RuntimeError: pass
    else: raise AssertionError('NUL accepted')
    print('PASS: COPY null, literal escape, terminator, tabs/newlines, bytea, Unicode and NUL fixtures')


def sample(spark, manifest):
    from pyspark.sql import functions as F
    d={name:spark.read.parquet(str(e2.OUT/name)) for name in ORDER}
    for name,df in d.items():
        require(df.columns==e2.SPECS[name] and df.schema.simpleString()==manifest['tables'][name]['schema'],'Schema mismatch: '+name)
    ids=set()
    for name in ('product_metadata','usda_metadata','image_candidates'):
        ids.update(r.record_id for r in d[name].select('record_id').orderBy('record_id').limit(16).collect())
    shortcuts=d['browse_shortcuts'].orderBy('display_order').limit(9).collect()
    require(len(shortcuts)==8,'Shortcut count mismatch')
    # Choose one representative per shortcut, then include all memberships of selected products.
    for row in shortcuts:
        match=d['category_memberships'].where((F.col('namespace')==row.namespace)&(F.col('category_sha256')==F.lit(bytes(row.category_sha256))))
        first=match.select('record_id').orderBy('record_id').limit(1).collect()
        require(len(first)==1,'Missing shortcut member')
        ids.add(first[0].record_id)
    require(0<len(ids)<=56,'Sample size guard')
    out={}
    for name in ('product_metadata','usda_metadata','category_memberships','image_candidates'):
        out[name]=d[name].where(F.col('record_id').isin(sorted(ids))).limit(MAX_ROWS+1).collect()
    require(len(out['product_metadata'])==len(ids),'Missing/duplicate sampled identity')
    out['browse_shortcuts']=shortcuts
    require(len(out['category_memberships'])<=MAX_ROWS,'Too many sampled memberships')
    keys={(r.namespace,bytes(r.category_sha256)) for r in out['category_memberships']+shortcuts}
    k=spark.createDataFrame(sorted(keys), 'namespace string, category_sha256 binary')
    out['categories']=d['categories'].join(F.broadcast(k),['namespace','category_sha256'],'inner').select(*e2.SPECS['categories']).limit(MAX_ROWS+1).collect()
    require(len(out['categories'])==len(keys),'Missing/duplicate sampled category')
    for name in ORDER:
        require(0<len(out[name])<=MAX_ROWS,'Sample row limit: '+name)
    return out


def build_sql(rows):
    # Use only the exact tested DDL, excluding the synthetic fixture block and its psql rollback tail.
    ddl=SQL.read_text().split('-- Run after p2_5e1_enrichment_schema.sql',1)[0]
    require(ddl.startswith('\\set ON_ERROR_STOP on\nBEGIN;') and 'CREATE TABLE catalogue_ext.image_candidates' in ddl,'Unexpected schema markers')
    ddl=ddl.replace("SET LOCAL statement_timeout = '30s';","SET LOCAL statement_timeout = '180s';\nSET LOCAL client_encoding = 'UTF8';")
    parts=[ddl,'LOCK TABLE catalogue.off_products, catalogue.barcode_conflicts, catalogue.curated_links IN SHARE MODE;\n']
    for name in ORDER:
        parts.append(f'CREATE TEMP TABLE rehearse_{name} (LIKE catalogue_ext.{name}) ON COMMIT DROP;\n')
        if name=='product_metadata': parts.append('ALTER TABLE pg_temp.rehearse_product_metadata ALTER COLUMN off_metadata TYPE text;\n')
        parts.append(copy_block(name,rows[name]))
        cols=e2.SPECS[name]
        projection=', '.join('off_metadata::jsonb AS off_metadata' if c=='off_metadata' else c for c in cols)
        parts.append(f'INSERT INTO catalogue_ext.{name} ({", ".join(cols)}) SELECT {projection} FROM pg_temp.rehearse_{name};\n')
        parts.append(f'''DO $check$ BEGIN
IF (SELECT count(*) FROM catalogue_ext.{name}) <> {len(rows[name])} OR EXISTS (
  (SELECT {projection} FROM pg_temp.rehearse_{name} EXCEPT ALL SELECT {', '.join(cols)} FROM catalogue_ext.{name})
  UNION ALL
  (SELECT {', '.join(cols)} FROM catalogue_ext.{name} EXCEPT ALL SELECT {projection} FROM pg_temp.rehearse_{name})
) THEN RAISE EXCEPTION 'Sample round-trip mismatch: {name}'; END IF;
RAISE NOTICE 'PASS: {name} {len(rows[name])} sampled rows, typed round-trip';
END $check$;\n''')
    parts.append('''DO $verify$ BEGIN
IF EXISTS (SELECT 1 FROM catalogue_ext.product_metadata m LEFT JOIN catalogue.off_products p USING(record_id)
LEFT JOIN catalogue.barcode_conflicts c ON c.gtin14=m.gtin14
WHERE p.record_id IS NULL OR p.gtin14 IS DISTINCT FROM m.gtin14 OR p.off_code IS DISTINCT FROM m.off_code OR c.gtin14 IS NOT NULL
OR (SELECT count(*) FROM catalogue.off_products z WHERE z.gtin14=m.gtin14) <> 1) THEN RAISE EXCEPTION 'Sample identity mismatch'; END IF;
IF EXISTS (SELECT 1 FROM catalogue_ext.usda_metadata u JOIN catalogue_ext.product_metadata m USING(record_id)
LEFT JOIN catalogue.curated_links c ON c.gtin14=m.gtin14
WHERE c.gtin14 IS NULL OR c.off_code IS DISTINCT FROM m.off_code OR c.usda_fdc_id IS DISTINCT FROM u.fdc_id
OR c.link_status IS DISTINCT FROM 'consistent_checked_fields' OR c.record_count IS DISTINCT FROM 1::bigint) THEN RAISE EXCEPTION 'Sample USDA link mismatch'; END IF;
IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') OR EXISTS (
    SELECT 1 FROM pg_catalog.pg_class AS r
    JOIN pg_catalog.pg_namespace AS n ON n.oid = r.relnamespace
    WHERE n.nspname = 'catalogue_ext' AND r.relkind IN ('r', 'p')
      AND has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
) THEN RAISE EXCEPTION 'Unexpected API access'; END IF;
RAISE NOTICE 'PASS: sampled live GTIN/code/singleton and USDA link checks; API access denied';
END $verify$;
ROLLBACK;
DO $after$ BEGIN
IF to_regnamespace('catalogue_ext') IS NOT NULL THEN RAISE EXCEPTION 'Schema retained after rollback'; END IF;
RAISE NOTICE 'PASS: rollback verified; no enrichment schema retained';
END $after$;
\\echo SUCCESS: P2.5e.3a sample COPY rehearsal completed; no permanent load
''')
    result=''.join(parts).encode('utf-8')
    require(len(result)<=MAX_BYTES,'Sample SQL exceeds size bound')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    for opt in ('check','self-test','live'): mode.add_argument('--'+opt,action='store_true')
    args=parser.parse_args()
    self_test()
    if args.self_test: return
    manifest=guard()
    if args.check: return
    from pyspark.sql import SparkSession
    start=time.monotonic()
    spark=(SparkSession.builder.appName('P2.5e3a COPY rehearsal').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try: rows=sample(spark,manifest)
    finally: spark.stop()
    print('Sample counts:',json.dumps({name:len(rows[name]) for name in ORDER}),flush=True)
    sql=build_sql(rows)
    cmd=['docker','compose','-f','infra/compose.yaml','exec','-T','postgres','psql','-X','-U','food_admin','-d','foodfacts','-v','ON_ERROR_STOP=1','-P','pager=off','-f','-']
    subprocess.run(cmd,input=sql,cwd=ROOT,check=True)
    print('Elapsed seconds:',round(time.monotonic()-start,2),flush=True)
    print('LIMITATION: bounded sample only; no full projection fingerprint or all-row live USDA reconciliation; no permanent database load.',flush=True)

if __name__=='__main__': main()
