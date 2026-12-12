\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '300s';
SET LOCAL search_path = pg_catalog;
DO $guard$
BEGIN
 IF current_database() <> 'foodfacts' OR current_user <> 'food_admin' OR current_setting('server_version_num')::integer / 10000 <> 17 THEN RAISE EXCEPTION 'Wrong DB, role or version'; END IF;
 IF to_regnamespace('catalogue_ext') IS NULL OR to_regclass('catalogue.idx_p25e4a_india_nova_active') IS NOT NULL THEN RAISE EXCEPTION 'Missing enrichment or candidate index already exists'; END IF;
 IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') THEN RAISE EXCEPTION 'Unexpected API schema access'; END IF;
 IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='catalogue_ext' AND c.relkind='r' AND has_table_privilege('food_api',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')) THEN RAISE EXCEPTION 'Unexpected API table access'; END IF;
END; $guard$;
-- Hold a writer-excluding lock for stable comparison; reads remain allowed.
LOCK TABLE catalogue.off_products IN SHARE MODE;
LOCK TABLE catalogue_ext.category_memberships, catalogue_ext.categories IN SHARE MODE;
SELECT encode(category_sha256,'hex') AS category_hash FROM catalogue_ext.categories WHERE namespace='off_food_group' AND category_value='en:milk-and-dairy-products' \gset
CREATE TEMP TABLE p25_before ON COMMIT DROP AS SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
SELECT record_id AS cursor_id FROM p25_before ORDER BY record_id OFFSET 19 LIMIT 1 \gset
CREATE TEMP TABLE p25_before_next ON COMMIT DROP AS SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_first_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_first_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_first_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_first_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_next_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_next_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_next_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK before_next_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo ===== verified partial index (permanent installation) =====
CREATE INDEX idx_p25e4a_india_nova_active ON catalogue.off_products (recorded_nova,record_id) WHERE obsolete IS NOT TRUE AND india_tagged IS TRUE;
SELECT pg_size_pretty(pg_relation_size('catalogue.idx_p25e4a_india_nova_active'::regclass)) AS candidate_index_size;
CREATE TEMP TABLE p25_after ON COMMIT DROP AS SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
CREATE TEMP TABLE p25_after_next ON COMMIT DROP AS SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
DO $compare$
BEGIN
 IF EXISTS ((SELECT * FROM pg_temp.p25_before EXCEPT ALL SELECT * FROM pg_temp.p25_after) UNION ALL (SELECT * FROM pg_temp.p25_after EXCEPT ALL SELECT * FROM pg_temp.p25_before)) OR EXISTS ((SELECT * FROM pg_temp.p25_before_next EXCEPT ALL SELECT * FROM pg_temp.p25_after_next) UNION ALL (SELECT * FROM pg_temp.p25_after_next EXCEPT ALL SELECT * FROM pg_temp.p25_before_next)) THEN RAISE EXCEPTION 'Result equivalence failed'; END IF;
 RAISE NOTICE 'PASS: first and next page result equivalence';
END; $compare$;
\echo BENCHMARK after_first_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_first_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_first_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_first_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_next_page warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_next_page run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_next_page run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK after_next_page run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova FROM catalogue_ext.category_memberships m JOIN catalogue.off_products p USING(record_id) WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 AND m.record_id > :cursor_id ORDER BY m.record_id LIMIT 21;
DO $ready$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='catalogue' AND c.relname='idx_p25e4a_india_nova_active' AND i.indrelid='catalogue.off_products'::regclass AND i.indisvalid AND i.indisready AND i.indislive) THEN RAISE EXCEPTION 'Candidate index is not valid and ready'; END IF;
 IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') OR EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='catalogue_ext' AND c.relkind='r' AND has_table_privilege('food_api',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')) THEN RAISE EXCEPTION 'Unexpected API access'; END IF;
 RAISE NOTICE 'PASS: index valid and ready; API access unchanged';
END; $ready$;
COMMIT;
DO $verify$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_index WHERE indexrelid=to_regclass('catalogue.idx_p25e4a_india_nova_active') AND indisvalid AND indisready AND indislive) THEN RAISE EXCEPTION 'Committed index not visible or invalid'; END IF;
 RAISE NOTICE 'PASS: committed index valid and visible';
END; $verify$;
SELECT pg_get_indexdef('catalogue.idx_p25e4a_india_nova_active'::regclass) AS index_definition, pg_size_pretty(pg_relation_size('catalogue.idx_p25e4a_india_nova_active'::regclass)) AS index_size;
\echo SUCCESS: P2.5e.4b partial index committed; API access unchanged
