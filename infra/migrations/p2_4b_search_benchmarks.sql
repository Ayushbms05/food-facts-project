-- Read-only comparison against P2.4b.1 baseline; normal planner settings.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout='45s';
\echo ===== PRODUCT NAME SEARCH =====
EXPLAIN (ANALYZE, BUFFERS)
SELECT record_id, gtin14, product_name, brands, recorded_nova
FROM catalogue.off_products WHERE product_name ILIKE '%milk%' AND obsolete IS NOT TRUE
ORDER BY record_id LIMIT 21;
\echo ===== BRAND SEARCH =====
EXPLAIN (ANALYZE, BUFFERS)
SELECT record_id, gtin14, product_name, brands, recorded_nova
FROM catalogue.off_products WHERE brands ILIKE '%nestle%' AND obsolete IS NOT TRUE
ORDER BY record_id LIMIT 21;
\echo ===== SELECTIVE COMBINED SEARCH =====
EXPLAIN (ANALYZE, BUFFERS)
SELECT record_id, gtin14, product_name, brands, recorded_nova
FROM catalogue.off_products WHERE (product_name ILIKE '%cardamom%' OR brands ILIKE '%cardamom%')
AND obsolete IS NOT TRUE ORDER BY record_id LIMIT 21;
\echo ===== RARE / EXPECTED NO MATCH =====
EXPLAIN (ANALYZE, BUFFERS)
SELECT record_id, gtin14, product_name, brands, recorded_nova
FROM catalogue.off_products WHERE (product_name ILIKE '%zzqvnoresultxk%' OR brands ILIKE '%zzqvnoresultxk%')
AND obsolete IS NOT TRUE ORDER BY record_id LIMIT 21;
COMMIT;
