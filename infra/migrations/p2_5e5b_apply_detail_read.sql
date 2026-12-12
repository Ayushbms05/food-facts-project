\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL search_path = pg_catalog;
DO $guard$
BEGIN
 IF current_database() <> 'foodfacts' OR current_user <> 'food_admin' OR current_setting('server_version_num')::integer / 10000 <> 17 THEN RAISE EXCEPTION 'Unexpected database, role or version'; END IF;
 IF to_regclass('catalogue_ext.product_detail_read') IS NOT NULL OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='food_api') THEN RAISE EXCEPTION 'View already exists or API role missing'; END IF;
 IF has_schema_privilege('food_api','catalogue_ext','USAGE,CREATE') OR EXISTS (
 SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='catalogue_ext' AND c.relkind='r' AND (has_table_privilege('food_api',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Unexpected preexisting API access'; END IF;
 RAISE NOTICE 'PASS: database and denied-access guards';
END; $guard$;
LOCK TABLE catalogue.off_products, catalogue.barcode_conflicts, catalogue.curated_links, catalogue_ext.product_metadata, catalogue_ext.usda_metadata, catalogue_ext.image_candidates IN SHARE MODE;
-- Owner-mediated read-only view. No external URL, fingerprint or contributor data is exposed.
CREATE VIEW catalogue_ext.product_detail_read WITH (security_barrier=true) AS
SELECT p.record_id, p.gtin14, m.off_metadata,
       u.branded_food_category AS usda_branded_category,
       u.food_category_id AS usda_food_category_id,
       (i.record_id IS NOT NULL) AS has_image_candidate
FROM catalogue_ext.product_metadata m
JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code
LEFT JOIN catalogue.curated_links c ON c.gtin14=p.gtin14 AND c.off_code=p.off_code AND c.link_status='consistent_checked_fields' AND c.record_count=1
LEFT JOIN catalogue_ext.usda_metadata u ON u.record_id=m.record_id AND u.fdc_id=c.usda_fdc_id
LEFT JOIN catalogue_ext.image_candidates i ON i.record_id=m.record_id
WHERE p.obsolete IS NOT TRUE
  AND NOT EXISTS (SELECT 1 FROM catalogue.barcode_conflicts b WHERE b.gtin14=p.gtin14)
  AND NOT EXISTS (SELECT 1 FROM catalogue.off_products other WHERE other.gtin14=p.gtin14 AND other.record_id<>p.record_id);
REVOKE ALL ON catalogue_ext.product_detail_read FROM PUBLIC, food_api;
GRANT USAGE ON SCHEMA catalogue_ext TO food_api;
GRANT SELECT ON catalogue_ext.product_detail_read TO food_api;
-- Choose deterministic positive fixtures without printing product contents.
DO $fixtures$
DECLARE a bigint; b bigint; candidate bigint;
BEGIN
 -- Limit fixture discovery to indexed primary-key prefixes, then probe the
 -- actual restricted view by one record_id at a time. No unbounded view scan.
 FOR candidate IN SELECT u.record_id FROM catalogue_ext.usda_metadata u ORDER BY u.record_id LIMIT 256 LOOP
  IF EXISTS (SELECT 1 FROM catalogue_ext.product_detail_read v WHERE v.record_id=candidate AND v.usda_branded_category IS NOT NULL AND v.has_image_candidate) THEN
   a := candidate; EXIT;
  END IF;
 END LOOP;
 IF a IS NULL THEN RAISE EXCEPTION 'No checked USDA/image fixture in bounded 256-ID sample'; END IF;
 FOR candidate IN SELECT m.record_id FROM catalogue_ext.product_metadata m ORDER BY m.record_id LIMIT 256 LOOP
  IF EXISTS (SELECT 1 FROM catalogue_ext.product_detail_read v WHERE v.record_id=candidate AND v.usda_branded_category IS NULL AND v.usda_food_category_id IS NULL) THEN
   b := candidate; EXIT;
  END IF;
 END LOOP;
 IF b IS NULL THEN RAISE EXCEPTION 'No nullable USDA fixture in bounded 256-ID sample'; END IF;
 RAISE NOTICE 'PASS: bounded indexed fixture discovery';
 PERFORM set_config('p25e5.fixture_a',a::text,true);
 PERFORM set_config('p25e5.fixture_b',b::text,true);
 IF has_schema_privilege('food_api','catalogue_ext','CREATE') OR NOT has_table_privilege('food_api','catalogue_ext.product_detail_read','SELECT') OR has_table_privilege('food_api','catalogue_ext.product_detail_read','INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relkind='r' AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Privilege isolation failed'; END IF;
 RAISE NOTICE 'PASS: SELECT on view only; no direct enrichment table privileges';
END; $fixtures$;
SET LOCAL ROLE food_api;
DO $role_test$
DECLARE a bigint := current_setting('p25e5.fixture_a')::bigint; b bigint := current_setting('p25e5.fixture_b')::bigint; t text;
BEGIN
 IF current_user <> 'food_api' THEN RAISE EXCEPTION 'Role switch failed'; END IF;
 IF (SELECT count(*) FROM catalogue_ext.product_detail_read WHERE record_id=a AND jsonb_typeof(off_metadata)='object' AND usda_branded_category IS NOT NULL AND has_image_candidate)<>1 THEN RAISE EXCEPTION 'Checked metadata read failed'; END IF;
 IF (SELECT count(*) FROM catalogue_ext.product_detail_read WHERE record_id=b AND usda_branded_category IS NULL AND usda_food_category_id IS NULL)<>1 THEN RAISE EXCEPTION 'Nullable USDA read failed'; END IF;
 IF EXISTS (SELECT 1 FROM catalogue_ext.product_detail_read WHERE record_id=-1) THEN RAISE EXCEPTION 'Unexpected absent-ID result'; END IF;
 FOREACH t IN ARRAY ARRAY['product_metadata','usda_metadata','categories','category_memberships','browse_shortcuts','image_candidates'] LOOP
  BEGIN
   EXECUTE format('SELECT 1 FROM catalogue_ext.%I LIMIT 1',t);
   RAISE EXCEPTION 'Unexpected direct access: %',t;
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
 END LOOP;
 RAISE NOTICE 'PASS: actual food_api view reads, nullable metadata, absent ID and six direct-read denials';
END; $role_test$;
RESET ROLE;
COMMIT;
DO $verify$
BEGIN
 IF to_regclass('catalogue_ext.product_detail_read') IS NULL
 OR NOT has_schema_privilege('food_api','catalogue_ext','USAGE')
 OR has_schema_privilege('food_api','catalogue_ext','CREATE')
 OR NOT has_table_privilege('food_api','catalogue_ext.product_detail_read','SELECT')
 OR has_table_privilege('food_api','catalogue_ext.product_detail_read','INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
 OR EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace
 WHERE n.nspname='catalogue_ext' AND r.relkind='r'
 AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
 OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES')))
 THEN RAISE EXCEPTION 'Post-commit privilege verification failed; inspect committed state before retry'; END IF;
 RAISE NOTICE 'PASS: committed detail view and restricted SELECT grant verified';
END; $verify$;
\echo SUCCESS: P2.5e.5b restricted detail view committed; direct table access denied
