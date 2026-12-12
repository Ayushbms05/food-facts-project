\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
SET LOCAL search_path=pg_catalog;
DO $guard$
BEGIN
 IF current_database()<>'foodfacts' OR current_user<>'food_admin' OR current_setting('server_version_num')::integer/10000<>17 THEN RAISE EXCEPTION 'Unexpected DB/role/version'; END IF;
 IF NOT has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') OR NOT has_table_privilege('food_api','catalogue_ext.product_detail_read','SELECT') THEN RAISE EXCEPTION 'Existing detail access not as expected'; END IF;
 IF EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relkind='r' AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Unexpected direct table privilege'; END IF;
 IF to_regclass('catalogue_ext.category_dictionary_read') IS NOT NULL OR to_regclass('catalogue_ext.category_browse_read') IS NOT NULL OR to_regclass('catalogue_ext.category_membership_read') IS NOT NULL THEN RAISE EXCEPTION 'Category views already exist'; END IF;
 RAISE NOTICE 'PASS: database and existing detail-access guards';
END; $guard$;
LOCK TABLE catalogue.off_products, catalogue.barcode_conflicts, catalogue_ext.product_metadata, catalogue_ext.categories, catalogue_ext.category_memberships, catalogue_ext.browse_shortcuts IN SHARE MODE;
CREATE VIEW catalogue_ext.category_dictionary_read AS
 SELECT namespace,category_sha256,category_value,snapshot_product_count FROM catalogue_ext.categories;
CREATE VIEW catalogue_ext.category_browse_read AS
 SELECT b.display_order,b.display_name,c.namespace,c.category_sha256,c.category_value,c.snapshot_product_count
 FROM catalogue_ext.browse_shortcuts b JOIN catalogue_ext.categories c USING(namespace,category_sha256);
CREATE VIEW catalogue_ext.category_membership_read AS
 SELECT m.namespace,m.category_sha256,m.record_id,p.gtin14,p.off_code
 FROM catalogue_ext.category_memberships m JOIN catalogue_ext.product_metadata p USING(record_id);
REVOKE ALL ON catalogue_ext.category_dictionary_read,catalogue_ext.category_browse_read,catalogue_ext.category_membership_read FROM PUBLIC,food_api;
GRANT SELECT ON catalogue_ext.category_dictionary_read,catalogue_ext.category_browse_read,catalogue_ext.category_membership_read TO food_api;
SELECT encode(category_sha256,'hex') AS category_hash FROM catalogue_ext.categories WHERE namespace='off_food_group' AND category_value='en:milk-and-dairy-products' \gset
SELECT set_config('p25e6.first',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_memberships m JOIN catalogue_ext.product_metadata s USING(record_id) JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=s.gtin14 AND p.off_code=s.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21) q;
SELECT (current_setting('p25e6.first')::jsonb->19->>'record_id')::bigint AS page_after \gset
SELECT set_config('p25e6.next',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_memberships m JOIN catalogue_ext.product_metadata s USING(record_id) JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=s.gtin14 AND p.off_code=s.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21) q;
SELECT set_config('p25e6.name',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_memberships m JOIN catalogue_ext.product_metadata s USING(record_id) JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=s.gtin14 AND p.off_code=s.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21) q;
SELECT set_config('p25e6.india_nova',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_memberships m JOIN catalogue_ext.product_metadata s USING(record_id) JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=s.gtin14 AND p.off_code=s.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21) q;
DO $priv$
DECLARE v text;
BEGIN
 FOREACH v IN ARRAY ARRAY['category_dictionary_read','category_browse_read','category_membership_read'] LOOP
 IF NOT has_table_privilege('food_api','catalogue_ext.'||v,'SELECT') OR has_table_privilege('food_api','catalogue_ext.'||v,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') THEN RAISE EXCEPTION 'Unexpected view privileges: %',v; END IF;
 END LOOP;
END; $priv$;
SET LOCAL ROLE food_api;
DO $role$
DECLARE t text;
BEGIN
 IF current_user<>'food_api' OR (SELECT count(*) FROM catalogue_ext.category_browse_read)<>8 THEN RAISE EXCEPTION 'Role or shortcut count mismatch'; END IF;
 IF (SELECT count(*) FROM catalogue_ext.category_dictionary_read WHERE namespace='off_food_group' AND category_value='en:milk-and-dairy-products')<>1 THEN RAISE EXCEPTION 'Missing category'; END IF;
 IF EXISTS (SELECT 1 FROM catalogue_ext.category_dictionary_read WHERE namespace='not_a_namespace') THEN RAISE EXCEPTION 'Unexpected category'; END IF;
 FOREACH t IN ARRAY ARRAY['product_metadata','usda_metadata','categories','category_memberships','browse_shortcuts','image_candidates'] LOOP
 BEGIN EXECUTE format('SELECT 1 FROM catalogue_ext.%I LIMIT 1',t); RAISE EXCEPTION 'Direct read unexpectedly allowed: %',t;
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 END LOOP;
 RAISE NOTICE 'PASS: eight shortcuts, dictionary and six direct-read denials under food_api';
END; $role$;
SELECT set_config('p25e6.actual_first',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21) q;
SELECT set_config('p25e6.actual_next',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21) q;
SELECT set_config('p25e6.actual_name',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21) q;
SELECT set_config('p25e6.actual_india_nova',coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.record_id),'[]'::jsonb)::text,true) IS NOT NULL AS saved FROM (SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21) q;
DO $compare$
DECLARE k text; a jsonb; b jsonb;
BEGIN
 FOREACH k IN ARRAY ARRAY['first','next','name','india_nova'] LOOP
 a:=current_setting('p25e6.'||k)::jsonb; b:=current_setting('p25e6.actual_'||k)::jsonb;
 IF a IS DISTINCT FROM b OR jsonb_array_length(a)=0 THEN RAISE EXCEPTION 'Result mismatch or empty fixture: %',k; END IF;
 RAISE NOTICE 'PASS: % exact page projection, rows=%',k,jsonb_array_length(a);
 END LOOP;
END; $compare$;
\echo BENCHMARK restricted_first warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_first run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_first run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_first run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_next warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_next run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_next run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_next run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND m.record_id>:page_after ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_name warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_name run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_name run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_name run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.product_name ILIKE '%milk%' ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_india_nova warmup
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_india_nova run_1
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_india_nova run_2
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
\echo BENCHMARK restricted_india_nova run_3
EXPLAIN (ANALYZE, BUFFERS, SETTINGS) SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict FROM catalogue_ext.category_membership_read m JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14 WHERE m.namespace='off_food_group' AND m.category_sha256=decode(:'category_hash','hex') AND p.obsolete IS NOT TRUE AND p.india_tagged IS TRUE AND p.recorded_nova=1 ORDER BY m.record_id LIMIT 21;
RESET ROLE;
ROLLBACK;
DO $verify$
BEGIN
 IF to_regclass('catalogue_ext.category_dictionary_read') IS NOT NULL OR to_regclass('catalogue_ext.category_browse_read') IS NOT NULL OR to_regclass('catalogue_ext.category_membership_read') IS NOT NULL OR NOT has_table_privilege('food_api','catalogue_ext.product_detail_read','SELECT') OR NOT has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') OR EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relkind='r' AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Rollback/access verification failed'; END IF;
 RAISE NOTICE 'PASS: category views rolled back; existing detail access preserved';
END; $verify$;
\echo SUCCESS: P2.5e.6a category access rehearsal passed; existing grants unchanged
