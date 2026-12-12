\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '120s';
SET LOCAL search_path = pg_catalog;
DO $guard$
DECLARE t record; n bigint;
BEGIN
 IF current_database() <> 'foodfacts' OR current_user <> 'food_admin' OR current_setting('server_version_num')::integer / 10000 <> 17 THEN RAISE EXCEPTION 'Wrong DB, role or version'; END IF;
 IF to_regnamespace('catalogue_ext') IS NULL THEN RAISE EXCEPTION 'Missing enrichment schema'; END IF;
 IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') THEN RAISE EXCEPTION 'Unexpected API schema access'; END IF;
 FOR t IN SELECT * FROM (VALUES ('product_metadata',4693004::bigint),('usda_metadata',314305),('categories',122753),('category_memberships',13735521),('browse_shortcuts',8),('image_candidates',3329583)) AS v(name,expected) LOOP
  EXECUTE format('SELECT count(*) FROM catalogue_ext.%I',t.name) INTO n;
  IF n <> t.expected THEN RAISE EXCEPTION 'Count mismatch: %',t.name; END IF;
  IF has_table_privilege('food_api',format('catalogue_ext.%I',t.name),'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') THEN RAISE EXCEPTION 'Unexpected API table access: %',t.name; END IF;
  RAISE NOTICE 'PASS: % rows=%; API access denied',t.name,n;
 END LOOP;
 IF EXISTS (SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('catalogue','catalogue_ext') AND NOT (i.indisvalid AND i.indisready)) THEN RAISE EXCEPTION 'Invalid or unready index'; END IF;
 RAISE NOTICE 'PASS: all relevant indexes valid and ready';
END; $guard$;
\echo ===== TABLE STORAGE =====
SELECT n.nspname AS schema_name,c.relname AS table_name,pg_table_size(c.oid) AS table_bytes,pg_indexes_size(c.oid) AS index_bytes,pg_total_relation_size(c.oid) AS total_bytes FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('catalogue','catalogue_ext') AND c.relkind='r' ORDER BY 1,2;
SELECT n.nspname AS schema_name,sum(pg_total_relation_size(c.oid))::bigint AS total_bytes,pg_size_pretty(sum(pg_total_relation_size(c.oid))) AS total_size FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('catalogue','catalogue_ext') AND c.relkind='r' GROUP BY 1 ORDER BY 1;
\echo ===== INDEXES =====
SELECT schemaname,tablename,indexname,indexdef FROM pg_indexes WHERE schemaname IN ('catalogue','catalogue_ext') ORDER BY 1,2,3;
\echo ===== BROWSE SHORTCUT SNAPSHOT COUNTS =====
SELECT b.display_order,b.display_name,c.category_value,c.snapshot_product_count FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256) ORDER BY b.display_order;
-- Verify benchmark key exists and use an eligible detail fixture with USDA and image metadata.
SELECT record_id AS fixture_id FROM catalogue_ext.usda_metadata u JOIN catalogue_ext.image_candidates i USING(record_id) JOIN catalogue.off_products p USING(record_id) WHERE p.obsolete IS NOT TRUE AND EXISTS (SELECT 1 FROM catalogue_ext.category_memberships m WHERE m.record_id=p.record_id) ORDER BY record_id LIMIT 1 \gset
SELECT encode(category_sha256,'hex') AS category_hash FROM catalogue_ext.categories WHERE namespace='off_food_group' AND category_value='en:milk-and-dairy-products' \gset
-- Ensure query fixtures return non-empty results without printing product contents.
DO $keys$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM catalogue_ext.categories WHERE namespace='off_food_group' AND category_value='en:milk-and-dairy-products') THEN RAISE EXCEPTION 'Missing benchmark category'; END IF;
END; $keys$;
\echo BENCHMARK detail_join warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.ingredients_raw,p.nutrients_json,m.off_metadata,u.branded_food_category,i.image_key,i.revision FROM catalogue.off_products p JOIN catalogue_ext.product_metadata m USING(record_id) LEFT JOIN catalogue_ext.usda_metadata u USING(record_id) LEFT JOIN catalogue_ext.image_candidates i USING(record_id) WHERE p.record_id=:fixture_id AND p.obsolete IS NOT TRUE;
\echo BENCHMARK detail_join run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.ingredients_raw,p.nutrients_json,m.off_metadata,u.branded_food_category,i.image_key,i.revision FROM catalogue.off_products p JOIN catalogue_ext.product_metadata m USING(record_id) LEFT JOIN catalogue_ext.usda_metadata u USING(record_id) LEFT JOIN catalogue_ext.image_candidates i USING(record_id) WHERE p.record_id=:fixture_id AND p.obsolete IS NOT TRUE;
\echo BENCHMARK detail_join run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.ingredients_raw,p.nutrients_json,m.off_metadata,u.branded_food_category,i.image_key,i.revision FROM catalogue.off_products p JOIN catalogue_ext.product_metadata m USING(record_id) LEFT JOIN catalogue_ext.usda_metadata u USING(record_id) LEFT JOIN catalogue_ext.image_candidates i USING(record_id) WHERE p.record_id=:fixture_id AND p.obsolete IS NOT TRUE;
\echo BENCHMARK detail_join run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.ingredients_raw,p.nutrients_json,m.off_metadata,u.branded_food_category,i.image_key,i.revision FROM catalogue.off_products p JOIN catalogue_ext.product_metadata m USING(record_id) LEFT JOIN catalogue_ext.usda_metadata u USING(record_id) LEFT JOIN catalogue_ext.image_candidates i USING(record_id) WHERE p.record_id=:fixture_id AND p.obsolete IS NOT TRUE;
\echo BENCHMARK product_categories warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT c.namespace,c.category_value FROM catalogue_ext.category_memberships m JOIN catalogue_ext.categories c USING(namespace,category_sha256) WHERE m.record_id=:fixture_id ORDER BY c.namespace,c.category_value;
\echo BENCHMARK product_categories run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT c.namespace,c.category_value FROM catalogue_ext.category_memberships m JOIN catalogue_ext.categories c USING(namespace,category_sha256) WHERE m.record_id=:fixture_id ORDER BY c.namespace,c.category_value;
\echo BENCHMARK product_categories run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT c.namespace,c.category_value FROM catalogue_ext.category_memberships m JOIN catalogue_ext.categories c USING(namespace,category_sha256) WHERE m.record_id=:fixture_id ORDER BY c.namespace,c.category_value;
\echo BENCHMARK product_categories run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT c.namespace,c.category_value FROM catalogue_ext.category_memberships m JOIN catalogue_ext.categories c USING(namespace,category_sha256) WHERE m.record_id=:fixture_id ORDER BY c.namespace,c.category_value;
\echo BENCHMARK browse_shortcuts warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT b.display_order,b.display_name,c.category_value,c.snapshot_product_count FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256) ORDER BY b.display_order;
\echo BENCHMARK browse_shortcuts run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT b.display_order,b.display_name,c.category_value,c.snapshot_product_count FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256) ORDER BY b.display_order;
\echo BENCHMARK browse_shortcuts run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT b.display_order,b.display_name,c.category_value,c.snapshot_product_count FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256) ORDER BY b.display_order;
\echo BENCHMARK browse_shortcuts run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT b.display_order,b.display_name,c.category_value,c.snapshot_product_count FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256) ORDER BY b.display_order;
\echo BENCHMARK category_first_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_first_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_first_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_first_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_keyset_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND m.record_id>1000000 AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_keyset_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND m.record_id>1000000 AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_keyset_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND m.record_id>1000000 AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_keyset_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND m.record_id>1000000 AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_name warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_name run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_name run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_name run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_india_nova warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_india_nova run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_india_nova run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK category_india_nova run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
ROLLBACK;
\echo SUCCESS: P2.5e.4 read-only database benchmark completed; API access unchanged
