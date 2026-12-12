"""P2.5e.3b: controlled transactional full enrichment load; explicit --apply only.
Use local development DB, Java 17 and the project .venv. Do not run with catalogue writers.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

from src.integration import rehearse_p25e3a_copy as rehearsal
from src.integration import prepare_p25e2_load_payloads as e2

ROOT = e2.ROOT
ORDER = rehearsal.ORDER
REHEARSAL_HASH = 'fc529cb74a787db75c444b9ab12202311fa4f9dafd3059992d307a05816d9d88'
CMD = ['docker','compose','-f','infra/compose.yaml','exec','-T','postgres','psql','-X','-U','food_admin','-d','foodfacts','-v','ON_ERROR_STOP=1','-P','pager=off','-f','-']
RECEIPT = e2.DATA / 'p25e3b_load_report.json'
KEYS = {'product_metadata':['record_id'],'usda_metadata':['record_id'],'categories':['namespace','category_sha256'],'category_memberships':['namespace','category_sha256','record_id'],'browse_shortcuts':['display_order'],'image_candidates':['record_id']}
require = rehearsal.require


def ddl():
    text = rehearsal.SQL.read_text().split('-- Run after p2_5e1_enrichment_schema.sql',1)[0]
    require(text.startswith('\\set ON_ERROR_STOP on\nBEGIN;') and 'CREATE TABLE catalogue_ext.image_candidates' in text,'Unexpected DDL')
    require(text.count("SET LOCAL statement_timeout = '30s';")==1,'Unexpected timeout guard')
    return text.replace("SET LOCAL statement_timeout = '30s';", "SET LOCAL statement_timeout = '1800s';\nSET LOCAL idle_in_transaction_session_timeout = '0';\nSET LOCAL client_encoding = 'UTF8';")


def final_sql():
    checks='\n'.join(f"IF (SELECT count(*) FROM catalogue_ext.{t}) <> {e2.COUNTS[t]} THEN RAISE EXCEPTION 'Row count mismatch: {t}'; END IF;" for t in ORDER)
    return 'DO $verify$ BEGIN\n'+checks+'''
IF EXISTS (SELECT 1 FROM catalogue_ext.product_metadata m LEFT JOIN catalogue.off_products p USING(record_id)
LEFT JOIN catalogue.barcode_conflicts c ON c.gtin14=m.gtin14
WHERE p.record_id IS NULL OR p.gtin14 IS DISTINCT FROM m.gtin14 OR p.off_code IS DISTINCT FROM m.off_code OR c.gtin14 IS NOT NULL) THEN RAISE EXCEPTION 'Identity mismatch'; END IF;
IF EXISTS (SELECT 1 FROM catalogue_ext.usda_metadata u JOIN catalogue_ext.product_metadata m USING(record_id)
LEFT JOIN catalogue.curated_links c ON c.gtin14=m.gtin14
WHERE c.gtin14 IS NULL OR c.off_code IS DISTINCT FROM m.off_code OR c.usda_fdc_id IS DISTINCT FROM u.fdc_id
OR c.link_status IS DISTINCT FROM 'consistent_checked_fields' OR c.record_count IS DISTINCT FROM 1::bigint) THEN RAISE EXCEPTION 'USDA link mismatch'; END IF;
IF EXISTS (SELECT 1 FROM catalogue_ext.categories c LEFT JOIN
 (SELECT namespace, category_sha256, count(*) AS n FROM catalogue_ext.category_memberships GROUP BY namespace, category_sha256) m
 USING(namespace,category_sha256) WHERE c.snapshot_product_count IS DISTINCT FROM m.n) THEN RAISE EXCEPTION 'Category frequency mismatch'; END IF;
IF EXISTS (SELECT 1 FROM catalogue_ext.image_candidates i JOIN catalogue_ext.product_metadata m USING(record_id)
WHERE m.off_code !~ '^[0-9]{13}$') THEN RAISE EXCEPTION 'Unsupported image source code'; END IF;
IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') OR EXISTS (
 SELECT 1 FROM pg_catalog.pg_class r JOIN pg_catalog.pg_namespace n ON n.oid=r.relnamespace
 WHERE n.nspname='catalogue_ext' AND r.relkind IN ('r','p')
 AND has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')) THEN RAISE EXCEPTION 'Unexpected API access'; END IF;
RAISE NOTICE 'PASS: all six counts, live relationships, category frequencies and API access denial';
END $verify$;
'''


def self_test():
    rehearsal.self_test()
    s=final_sql()
    require(all(str(e2.COUNTS[t]) in s and 'catalogue_ext.'+t in s for t in ORDER),'Count guard fixture')
    require('r.oid' in s and 'format(' not in s and 'COMMIT;' not in s,'Permission/commit fixture')
    require('ROLLBACK;' not in ddl() and 'COMMIT;' not in ddl(),'DDL transaction fixture')
    require(sum(e2.COUNTS.values())==22195174,'Total mismatch')
    print('PASS: reused COPY serializer, DDL boundary, all-table counts and OID permission fixtures',flush=True)


def guard():
    require(hashlib.sha256(Path(rehearsal.__file__).read_bytes()).hexdigest()==REHEARSAL_HASH,'Corrected rehearsal source mismatch')
    manifest=rehearsal.guard()
    require(not RECEIPT.exists() and not RECEIPT.is_symlink(),'Load receipt already exists; inspect database, do not reload')
    require(subprocess.run(['git','check-ignore','-q',str(RECEIPT.relative_to(ROOT))],cwd=ROOT).returncode==0,'Receipt path not ignored')
    require(shutil.disk_usage(ROOT).free>=40*1024**3,'Insufficient Mac storage')
    from src.integration import load_i8_3_catalogue_full_v2 as loader
    from src.integration import prepare_p25b2_record_mapping as b2
    jar=b2.jdbc_jar(None)
    require(loader.docker_free_bytes()>=40*1024**3,'At least 40 GiB Docker DB free space required')
    require(loader.psql("SELECT CASE WHEN current_database()='foodfacts' AND current_user='food_admin' AND current_setting('server_version_num')::int/10000=17 AND to_regnamespace('catalogue_ext') IS NULL THEN 'ok' ELSE 'stop' END;")=='ok','DB guard failed; existing schema must not be replaced')
    print('PASS: corrected rehearsal, JDBC, DB absence, ignored receipt and host/Docker space',flush=True)
    return manifest,jar


class Session:
    """Keep one psql transaction alive while Spark reads the locked base tables."""
    def __init__(self):
        self.p=subprocess.Popen(CMD,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        self.q=queue.Queue()
        self.seq=0
        self.thread=threading.Thread(target=self._read,daemon=True); self.thread.start()
    def _read(self):
        for line in self.p.stdout:
            text=line.decode('utf-8','replace').rstrip('\r\n')
            if text.startswith('P25E3B_MARK_'): self.q.put(text)
            else: print(text,flush=True)
        self.q.put(None)
    def send(self,b):
        require(self.p.poll() is None,'psql disconnected; no further commands')
        # FileIO can write partially, so explicitly write all bytes.
        view=memoryview(b)
        while view:
            n=self.p.stdin.write(view)
            require(n is not None and n>0,'psql pipe write failed')
            view=view[n:]
    def execute(self,sql):
        self.send(sql.encode('utf-8')); self.barrier()
    def barrier(self):
        self.seq+=1; mark='P25E3B_MARK_'+str(self.seq)
        self.send(('\n\\echo '+mark+'\n').encode())
        try: result=self.q.get(timeout=1900)
        except queue.Empty: raise RuntimeError('psql acknowledgement timed out') from None
        require(result==mark and self.p.poll() is None,'psql failed before acknowledgement')
    def copy(self,name,path,expected_hash):
        self.send(('COPY catalogue_ext.'+name+' ('+', '.join(e2.SPECS[name])+') FROM STDIN;\n').encode())
        h=hashlib.sha256()
        with path.open('rb') as f:
            while True:
                chunk=f.read(1024*1024)
                if not chunk: break
                h.update(chunk); self.send(chunk)
        require(h.hexdigest()==expected_hash,'Transfer file changed: '+name)
        self.send(b'\\.\n'); self.barrier()
    def close(self):
        # EOF without explicit COMMIT rolls back. Never send a commit from cleanup.
        if self.p.stdin and not self.p.stdin.closed: self.p.stdin.close()
        try: self.p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            try: self.p.wait(timeout=10)
            except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()
        self.thread.join(timeout=5)


def payloads(spark,manifest,directory):
    from pyspark import StorageLevel
    from pyspark.sql import functions as F
    from src.integration import prepare_p25b1_off_enrichment as b1
    from src.integration import prepare_p25b2_record_mapping as b2
    from src.integration import prepare_p25b3_usda_enrichment as b3
    from src.integration import prepare_p25c1_category_index as c1
    from src.integration import prepare_p25c2_browse_catalogue as c2
    from src.integration import prepare_p25d1_image_candidates as d1
    read=lambda p:spark.read.parquet(str(e2.DATA/p))
    mapping=read('p25b2_record_mapping/mapping').select(*e2.IDENTITY)
    b2.validate_mapping(mapping,e2.N)
    joined=read('p25b1_off_enrichment/products').join(mapping,e2.KEYS,'inner').persist(StorageLevel.DISK_ONLY)
    try:
        b2.validate_mapping(joined,e2.N)
        e2.same(joined.select(*e2.IDENTITY),mapping,'OFF mapping')
        usda=read('p25b3_usda_enrichment/products')
        require(b3.metrics(usda)==c1.EXPECTED_USDA,'USDA coverage changed')
        require(usda.select(*e2.IDENTITY).join(mapping,e2.IDENTITY,'left_anti').count()==0,'USDA mapping changed')
        memberships=read('p25c1_category_index/memberships').select(*c1.COLS)
        cats=read('p25c1_category_index/categories').select('namespace','category_value','product_count')
        e2.same(c1.memberships(joined.select('record_id','categories_tags','food_groups_tags'),usda),memberships,'source memberships')
        e2.same(c1.dictionary(memberships),cats,'source dictionary')
        selected=cats.filter((F.col('namespace')==c2.NAMESPACE)&F.col('category_value').isin(*[s[0] for s in c2.SHORTCUTS]))
        shortcuts=c2.build_shortcuts([r.asDict() for r in selected.collect()])
        s=spark.createDataFrame([(r['order'],r['namespace'],r['category_value'],r['display_name']) for r in shortcuts],'display_order int, namespace string, category_value string, display_name string')
        images=read('p25d1_image_candidates/candidates')
        e2.same(d1.project(d1.select_candidates(joined.select(*e2.IDENTITY,'front_image_refs'))),images,'image selection')
        b2.validate_mapping(images,e2.NI)
        images=images.withColumn('image_id',F.col('image_id').cast('long')).withColumn('revision',F.col('revision').cast('long')).withColumn('height_400',F.col('height_400').cast('int')).withColumn('width_400',F.col('width_400').cast('int'))
        expected={'product_metadata':e2.json_metadata(joined),'usda_metadata':usda,
          'categories':e2.category_keys(cats).withColumnRenamed('product_count','snapshot_product_count'),
          'category_memberships':memberships.withColumn('category_sha256',F.unhex(F.sha2('category_value',256))),
          'browse_shortcuts':e2.category_keys(s),'image_candidates':images}
        files={}
        for name in ORDER:
            df=read('p25e2_load_payloads/'+name).persist(StorageLevel.DISK_ONLY)
            try:
                info=manifest['tables'][name]
                require(df.columns==e2.SPECS[name] and df.schema.simpleString()==info['schema'],'Payload schema mismatch: '+name)
                e2.validate_keys(df,KEYS[name],e2.COUNTS[name])
                e2.same(expected[name].select(*df.columns),df,'full staged '+name)
                path=directory/(name+'.copy'); h=hashlib.sha256(); n=0
                # Use exact serializer tested against PostgreSQL, bounded per-partition iteration.
                with path.open('xb',buffering=1024*1024) as f:
                    for row in df.toLocalIterator(prefetchPartitions=False):
                        line=('\t'.join(rehearsal.copy_value(row[c]) for c in df.columns)+'\n').encode('utf-8')
                        f.write(line); h.update(line); n+=1
                require(n==e2.COUNTS[name],'Transfer row count mismatch: '+name)
                files[name]=(path,h.hexdigest())
                print('PASS: source digest and serialized rows',name,n,flush=True)
            finally: df.unpersist()
        return files
    finally: joined.unpersist()


def locked_audit(spark):
    from pyspark import StorageLevel
    from src.integration import prepare_p25b2_record_mapping as b2
    from src.integration import load_i8_3_catalogue_full_v2 as loader
    vals=re.findall(r'^POSTGRES_PASSWORD=([0-9a-f]{48})$',(ROOT/'infra/.env').read_text(),re.M)
    require(len(vals)==1,'Missing expected local DB credential; do not upload env')
    props={'user':'food_admin','password':vals[0],'driver':'org.postgresql.Driver','fetchsize':'1000','readOnly':'true','connectTimeout':'10','options':'-c default_transaction_read_only=on -c statement_timeout=900000'}
    probe=spark.read.jdbc(loader.URL,"(SELECT current_setting('transaction_read_only') AS ro, current_database() AS db) q",properties=props).first()
    require(probe.ro=='on' and probe.db=='foodfacts','Read-only JDBC guard failed')
    cols=spark.read.parquet(str(loader.DATA/'off_products')).columns
    require(len(cols)==24 and all(re.fullmatch('[a-z][a-z0-9_]*',c) for c in cols),'Projection schema mismatch')
    query='(SELECT p.record_id, '+', '.join('p."'+c+'"' for c in cols)+', c.record_count AS conflict_count FROM catalogue.off_products p FULL OUTER JOIN catalogue.barcode_conflicts c ON p.gtin14=c.gtin14) q'
    db=spark.read.jdbc(loader.URL,query,properties=props)
    require(db.select(*cols).schema.simpleString()==spark.read.parquet(str(loader.DATA/'off_products')).schema.simpleString(),'JDBC type mismatch')
    actual=b2.serving_keys(db,cols).persist(StorageLevel.DISK_ONLY)
    try:
        singleton,stats=b2.validate_serving(actual,(4693098,4693051,47,94,0))
        staged=spark.read.parquet(str(e2.OUT/'product_metadata')).select(*e2.IDENTITY)
        b2.validate_mapping(staged,e2.N)
        e2.same(staged,singleton.select(*e2.IDENTITY),'locked live singleton identities')
        print('PASS: all 4,693,004 locked serving fingerprints; conflict counts exact',flush=True)
    finally: actual.unpersist()
    links=spark.read.parquet(str(loader.DATA/'curated_links'))
    require(all(re.fullmatch('[a-z][a-z0-9_]*',c) for c in links.columns),'Link columns invalid')
    live=spark.read.jdbc(loader.URL,'(SELECT '+', '.join('"'+c+'"' for c in links.columns)+' FROM catalogue.curated_links) q',properties=props)
    require(links.count()==368054,'Staged curated count changed')
    e2.same(links,live.select(*links.columns),'locked complete curated links')
    print('PASS: full 368,054 curated link rows reconcile under lock',flush=True)
    return stats


def apply(manifest,jar):
    from pyspark.sql import SparkSession
    from src.integration import load_i8_3_catalogue_full_v2 as loader
    start=time.monotonic()
    spark=(SparkSession.builder.appName('P2.5e3b transactional load').master('local[2]').config('spark.driver.memory','4g').config('spark.sql.shuffle.partitions','64').config('spark.sql.files.maxPartitionBytes','32m').config('spark.sql.parquet.columnarReaderBatchSize','256').config('spark.sql.autoBroadcastJoinThreshold','-1').config('spark.sql.adaptive.autoBroadcastJoinThreshold','-1').config('spark.ui.enabled','false').config('spark.redaction.regex','(?i)secret|password|token|access[.]?key').config('spark.jars',str(jar)).getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        with tempfile.TemporaryDirectory(prefix='p25e3b_copy_',dir=e2.DATA) as tmp:
            print('STAGE 1: rederive all payloads and serialize isolated COPY files',flush=True)
            files=payloads(spark,manifest,Path(tmp))
            require(loader.docker_free_bytes()>=40*1024**3,'Docker storage fell below guard')
            session=Session()
            try:
                print('STAGE 2: open transaction, create schema and lock base catalogue',flush=True)
                # Same session holds all three SHARE locks until COMMIT/rollback.
                session.execute(ddl()+"\nSELECT pg_advisory_xact_lock(25050302);\nLOCK TABLE catalogue.off_products, catalogue.barcode_conflicts, catalogue.curated_links IN SHARE MODE;\n")
                stats=locked_audit(spark)
                session.execute('SELECT 1;\n')
                print('STAGE 3: COPY into constrained tables',flush=True)
                for name in ORDER:
                    session.copy(name,*files[name]); print('PASS: COPY acknowledged',name,flush=True)
                print('STAGE 4: validate all counts, identities, links, category frequencies and access',flush=True)
                session.execute(final_sql())
                session.execute('\n'.join('ANALYZE catalogue_ext.'+name+';' for name in ORDER)+'\n')
                require(loader.docker_free_bytes()>=10*1024**3,'Insufficient remaining Docker space before commit')
                print('STAGE 5: explicit COMMIT after validation',flush=True)
                session.execute('COMMIT;\n')
            finally: session.close()
            counts={name:int(loader.psql('SELECT count(*) FROM catalogue_ext.'+name+';')) for name in ORDER}
            require(counts==e2.COUNTS,'Post-commit count mismatch; inspect database, do not rerun')
            report={'experiment':'P2.5e.3b','tables':counts,'total_rows':sum(counts.values()),'serving':stats,'singleton_digest_mismatches':0,'curated_link_digest_mismatches':0,'api_access':'denied at commit','elapsed_seconds':round(time.monotonic()-start,2),'docker_free_bytes_after':loader.docker_free_bytes(),'limitations':['Direct typed COPY; row counts, constraints and relational checks verified; no separate full SQL content read-back digest.', 'Snapshot verified under locks; later base changes require revalidation.', 'No API grants, image requests or real telemetry.']}
            with RECEIPT.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2); f.write('\n')
            print(json.dumps(report,indent=2),flush=True)
            print('SUCCESS: P2.5e.3b committed enrichment schema; API access remains disabled',flush=True)
    finally: spark.stop()


def main():
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    for mode in ('check','self-test','apply'): g.add_argument('--'+mode,action='store_true')
    args=p.parse_args(); self_test()
    if args.self_test: return
    manifest,jar=guard()
    if args.apply: apply(manifest,jar)

if __name__=='__main__': main()
