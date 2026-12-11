-- IngrediScope P2.4b: PostgreSQL 17, local foodfacts database.
-- psql -X -v ON_ERROR_STOP=1 -v apply=0 (check) or -v apply=1 (apply).
-- Do not run during catalogue import or other schema maintenance.
\set ON_ERROR_STOP on
\if :{?apply}
\else
  \set apply 0
\endif
\if :apply
  BEGIN;
\else
  BEGIN READ ONLY;
\endif
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30min';
SET LOCAL maintenance_work_mem = '128MB';

DO $guard$
BEGIN
  IF current_database() <> 'foodfacts' OR current_user <> 'food_admin'
     OR current_setting('server_version_num')::integer NOT BETWEEN 170000 AND 179999 THEN
    RAISE EXCEPTION 'Expected food_admin on foodfacts PostgreSQL 17';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname='catalogue' AND c.relname='off_products' AND c.relkind='r') THEN
    RAISE EXCEPTION 'Expected ordinary catalogue.off_products table';
  END IF;
  IF EXISTS (
    SELECT 1 FROM (VALUES ('record_id','bigint'),('gtin14','text'),('product_name','text'),
                    ('brands','text'),('recorded_nova','integer'),('india_tagged','boolean'),('obsolete','boolean')) AS required(name,typ)
    WHERE NOT EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid='catalogue.off_products'::regclass
      AND a.attname=required.name AND a.attnum>0 AND NOT a.attisdropped
      AND format_type(a.atttypid,a.atttypmod)=required.typ)
  ) THEN RAISE EXCEPTION 'Catalogue columns differ from audited schema'; END IF;
  IF NOT EXISTS (SELECT 1 FROM catalogue.off_products LIMIT 1) THEN
    RAISE EXCEPTION 'Catalogue is empty';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name='pg_trgm') THEN
    RAISE EXCEPTION 'pg_trgm not available';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace
             WHERE e.extname='pg_trgm' AND n.nspname<>'public') THEN
    RAISE EXCEPTION 'Unexpected pg_trgm schema; inspect before proceeding';
  END IF;
END
$guard$;

\if :apply
  -- Prevent catalogue writes and competing index builds during verification and creation.
  LOCK TABLE catalogue.off_products IN SHARE ROW EXCLUSIVE MODE;
  SELECT pg_advisory_xact_lock(24002, 1);
\endif

-- Reuse an existing target index only if its structural definition is exactly compatible.
DO $indexes$
DECLARE item record; existing oid;
BEGIN
  FOR item IN SELECT * FROM (VALUES ('idx_off_products_name_trgm_active','product_name'),
                                    ('idx_off_products_brands_trgm_active','brands')) AS v(idx,col)
  LOOP
    existing := to_regclass(format('catalogue.%I',item.idx));
    IF existing IS NULL THEN CONTINUE; END IF;
    IF NOT EXISTS (
      SELECT 1 FROM pg_index i
      JOIN pg_class c ON c.oid=i.indexrelid
      JOIN pg_am am ON am.oid=c.relam
      JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=i.indkey[0]
      JOIN pg_opclass op ON op.oid=i.indclass[0]
      JOIN pg_namespace ns ON ns.oid=op.opcnamespace
      WHERE i.indexrelid=existing AND i.indrelid='catalogue.off_products'::regclass
        AND c.relkind='i' AND am.amname='gin' AND a.attname=item.col
        AND op.opcname='gin_trgm_ops' AND ns.nspname='public'
        AND i.indisvalid AND i.indisready AND i.indislive AND NOT i.indisunique
        AND i.indnatts=1 AND i.indnkeyatts=1 AND i.indexprs IS NULL
        AND i.indcollation[0]=a.attcollation
        AND pg_get_expr(i.indpred,i.indrelid)='(obsolete IS NOT TRUE)'
    ) THEN RAISE EXCEPTION 'Unexpected or invalid existing index: %',item.idx; END IF;
  END LOOP;
END
$indexes$;

\if :apply
  \echo Building or verifying partial GIN indexes. Catalogue reads remain available.
  CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
  CREATE INDEX IF NOT EXISTS idx_off_products_name_trgm_active
    ON catalogue.off_products USING gin (product_name public.gin_trgm_ops)
    WHERE obsolete IS NOT TRUE;
  CREATE INDEX IF NOT EXISTS idx_off_products_brands_trgm_active
    ON catalogue.off_products USING gin (brands public.gin_trgm_ops)
    WHERE obsolete IS NOT TRUE;
  DO $verify$
  BEGIN
    IF (SELECT count(*) FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
        WHERE i.indrelid='catalogue.off_products'::regclass
          AND c.relname IN ('idx_off_products_name_trgm_active','idx_off_products_brands_trgm_active')
          AND i.indisvalid AND i.indisready AND i.indislive) <> 2 THEN
      RAISE EXCEPTION 'Expected two valid search indexes';
    END IF;
  END
  $verify$;
  ANALYZE catalogue.off_products (record_id, product_name, brands, obsolete, recorded_nova, india_tagged);
  COMMIT;
  \echo PASS: search indexes committed and planner statistics refreshed.
\else
  ROLLBACK;
  \echo PASS: read-only catalogue and index preflight; no changes applied.
\endif

SELECT e.extname,n.nspname AS extension_schema,e.extversion
FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='pg_trgm';
SELECT c.relname AS index_name, i.indisvalid AS valid, i.indisready AS ready,
       pg_size_pretty(pg_relation_size(c.oid)) AS size, pg_get_indexdef(c.oid) AS definition
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
WHERE i.indrelid='catalogue.off_products'::regclass ORDER BY c.relname;
