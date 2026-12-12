\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
SET LOCAL search_path=pg_catalog;
DO $guard$
DECLARE v text;
BEGIN
 IF current_database()<>'foodfacts' OR current_user<>'food_admin' OR current_setting('server_version_num')::integer/10000<>17 THEN RAISE EXCEPTION 'Unexpected DB/role/version'; END IF;
 IF to_regclass('catalogue_ext.image_candidate_read') IS NOT NULL THEN RAISE EXCEPTION 'Image view already exists'; END IF;
 IF NOT has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') THEN RAISE EXCEPTION 'Unexpected schema grants'; END IF;
 FOREACH v IN ARRAY ARRAY['product_detail_read','category_dictionary_read','category_browse_read','category_membership_read'] LOOP
 IF NOT has_table_privilege('food_api','catalogue_ext.'||v,'SELECT') THEN RAISE EXCEPTION 'Existing view access missing: %',v; END IF;
 END LOOP;
 IF EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relkind='r' AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Unexpected direct table privilege'; END IF;
 RAISE NOTICE 'PASS: database and existing access guards';
END; $guard$;
LOCK TABLE catalogue.off_products,catalogue.barcode_conflicts,catalogue_ext.product_metadata,catalogue_ext.image_candidates IN SHARE MODE;
CREATE VIEW catalogue_ext.image_candidate_read WITH (security_barrier=true) AS
 SELECT p.record_id,p.gtin14,p.off_code,m.serving_projection_sha256,
 i.image_key,i.image_id,i.revision,i.height_400,i.width_400
 FROM catalogue_ext.image_candidates i
 JOIN catalogue_ext.product_metadata m ON m.record_id=i.record_id
 JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code
 WHERE p.obsolete IS NOT TRUE AND p.off_code ~ '^[0-9]{13}$' AND p.gtin14='0'||p.off_code
 AND NOT EXISTS (SELECT 1 FROM catalogue.barcode_conflicts b WHERE b.gtin14=p.gtin14)
 AND NOT EXISTS (SELECT 1 FROM catalogue.off_products other WHERE other.gtin14=p.gtin14 AND other.record_id<>p.record_id);
REVOKE ALL ON catalogue_ext.image_candidate_read FROM PUBLIC,food_api;
GRANT SELECT ON catalogue_ext.image_candidate_read TO food_api;
DO $fixtures$
DECLARE a bigint; b bigint; candidate bigint; expected jsonb;
BEGIN
 FOR candidate IN SELECT record_id FROM catalogue_ext.image_candidates ORDER BY record_id LIMIT 256 LOOP
  IF EXISTS (SELECT 1 FROM catalogue_ext.image_candidate_read WHERE record_id=candidate) THEN a:=candidate; EXIT; END IF;
 END LOOP;
 IF a IS NULL THEN RAISE EXCEPTION 'No valid candidate in bounded sample'; END IF;
 FOR candidate IN SELECT record_id FROM catalogue_ext.product_metadata ORDER BY record_id LIMIT 256 LOOP
  IF EXISTS (SELECT 1 FROM catalogue_ext.product_detail_read WHERE record_id=candidate AND NOT has_image_candidate) THEN b:=candidate; EXIT; END IF;
 END LOOP;
 IF b IS NULL THEN RAISE EXCEPTION 'No active missing-image fixture in bounded sample'; END IF;
 SELECT to_jsonb(q) INTO STRICT expected FROM (
 SELECT p.record_id,p.gtin14,p.off_code,m.serving_projection_sha256,i.image_key,i.image_id,i.revision,i.height_400,i.width_400
 FROM catalogue_ext.image_candidates i JOIN catalogue_ext.product_metadata m USING(record_id)
 JOIN catalogue.off_products p ON p.record_id=i.record_id WHERE i.record_id=a
 ) q;
 PERFORM set_config('p257a.positive',a::text,true);
 PERFORM set_config('p257a.negative',b::text,true);
 PERFORM set_config('p257a.expected',expected::text,true);
 IF NOT has_table_privilege('food_api','catalogue_ext.image_candidate_read','SELECT') OR has_table_privilege('food_api','catalogue_ext.image_candidate_read','INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api','catalogue_ext.image_candidate_read','INSERT,UPDATE,REFERENCES') THEN RAISE EXCEPTION 'Unexpected candidate view privileges'; END IF;
 RAISE NOTICE 'PASS: bounded positive/negative fixtures and restricted SELECT';
END; $fixtures$;
SET LOCAL ROLE food_api;
DO $test$
DECLARE a bigint:=current_setting('p257a.positive')::bigint; b bigint:=current_setting('p257a.negative')::bigint; actual jsonb; t text;
BEGIN
 IF current_user<>'food_api' THEN RAISE EXCEPTION 'Role switch failed'; END IF;
 SELECT to_jsonb(v) INTO STRICT actual FROM catalogue_ext.image_candidate_read v WHERE record_id=a;
 IF actual IS DISTINCT FROM current_setting('p257a.expected')::jsonb THEN RAISE EXCEPTION 'Candidate projection mismatch'; END IF;
 IF EXISTS (SELECT 1 FROM catalogue_ext.image_candidate_read WHERE record_id IN (b,-1)) THEN RAISE EXCEPTION 'Unexpected missing-image or absent ID'; END IF;
 IF EXISTS (SELECT 1 FROM catalogue_ext.image_candidate_read WHERE record_id=a AND gtin14=(CASE WHEN actual->>'gtin14'='00000000000000' THEN '00000000000001' ELSE '00000000000000' END)) THEN RAISE EXCEPTION 'Mismatched GTIN returned'; END IF;
 FOREACH t IN ARRAY ARRAY['product_metadata','usda_metadata','categories','category_memberships','browse_shortcuts','image_candidates'] LOOP
  BEGIN
   EXECUTE format('SELECT 1 FROM catalogue_ext.%I LIMIT 1',t);
   RAISE EXCEPTION 'Unexpected direct access: %',t;
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
 END LOOP;
 RAISE NOTICE 'PASS: exact candidate projection, missing image, absent ID and six direct-read denials';
END; $test$;
RESET ROLE;
COMMIT;
DO $verify$
DECLARE v text;
BEGIN
 IF to_regclass('catalogue_ext.image_candidate_read') IS NULL THEN RAISE EXCEPTION 'Committed image view missing'; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relname='image_candidate_read' AND r.relkind='v' AND 'security_barrier=true'=ANY(r.reloptions)) THEN RAISE EXCEPTION 'Committed security barrier view not verified'; END IF;
 IF NOT has_table_privilege('food_api','catalogue_ext.image_candidate_read','SELECT') OR has_table_privilege('food_api','catalogue_ext.image_candidate_read','INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api','catalogue_ext.image_candidate_read','INSERT,UPDATE,REFERENCES') THEN RAISE EXCEPTION 'Unexpected committed image view privileges'; END IF;
 IF NOT has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') THEN RAISE EXCEPTION 'Schema access changed'; END IF;
 FOREACH v IN ARRAY ARRAY['product_detail_read','category_dictionary_read','category_browse_read','category_membership_read'] LOOP
 IF NOT has_table_privilege('food_api','catalogue_ext.'||v,'SELECT') THEN RAISE EXCEPTION 'Existing view grant missing'; END IF;
 END LOOP;
 IF EXISTS (SELECT 1 FROM pg_class r JOIN pg_namespace n ON n.oid=r.relnamespace WHERE n.nspname='catalogue_ext' AND r.relkind='r' AND (has_table_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_any_column_privilege('food_api',r.oid,'SELECT,INSERT,UPDATE,REFERENCES'))) THEN RAISE EXCEPTION 'Unexpected direct table privilege'; END IF;
 RAISE NOTICE 'PASS: committed security-barrier image view, SELECT-only grant and existing access verified';
END; $verify$;
\echo SUCCESS: P2.5e.7b image candidate view committed; direct table access denied; no image requests
