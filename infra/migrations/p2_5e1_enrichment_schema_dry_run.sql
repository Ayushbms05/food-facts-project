\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';
SET LOCAL search_path = pg_catalog;
DO $guard$
BEGIN
    IF current_database() <> 'foodfacts' OR current_user <> 'food_admin' OR current_setting('server_version_num')::integer / 10000 <> 17 THEN
        RAISE EXCEPTION 'Unexpected database, role or PostgreSQL major version';
    END IF;
    IF to_regnamespace('catalogue_ext') IS NOT NULL THEN
        RAISE EXCEPTION 'Enrichment schema already exists; refusing rehearsal';
    END IF;
    IF to_regclass('catalogue.off_products') IS NULL OR to_regclass('catalogue.barcode_conflicts') IS NULL OR to_regclass('catalogue.curated_links') IS NULL OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='food_api') THEN
        RAISE EXCEPTION 'Required baseline tables or serving role missing';
    END IF;
    RAISE NOTICE 'PASS: PostgreSQL 17, expected database, role and schema guards';
END;
$guard$;
-- P2.5e.1: proposed schema, PostgreSQL 17. Run only within an explicit transaction.
-- No bulk load, grants to serving role, or changes to original catalogue tables.
CREATE SCHEMA catalogue_ext;
REVOKE ALL ON SCHEMA catalogue_ext FROM PUBLIC, food_api;

CREATE TABLE catalogue_ext.product_metadata (
    record_id bigint PRIMARY KEY REFERENCES catalogue.off_products(record_id),
    gtin14 text NOT NULL UNIQUE CHECK (gtin14 ~ '^[0-9]{14}$'),
    off_code text NOT NULL,
    serving_projection_sha256 text NOT NULL CHECK (serving_projection_sha256 ~ '^[0-9a-f]{64}$'),
    off_metadata jsonb NOT NULL CHECK (
        jsonb_typeof(off_metadata) = 'object' AND
        off_metadata - ARRAY['categories_tags','food_groups_tags','ingredients_tags','labels_tags',
        'packaging_tags','data_quality_errors_tags','categories','compared_to_category',
        'product_quantity','product_quantity_unit','origins','manufacturing_places',
        'ingredients_n','known_ingredients_n','created_t','last_modified_t','packagings']::text[] = '{}'::jsonb
    )
);
-- Identity fingerprints must be reconciled against a locked live snapshot before loading.
-- The FK alone does not establish GTIN/source/fingerprint equality.
CREATE TABLE catalogue_ext.usda_metadata (
    record_id bigint PRIMARY KEY REFERENCES catalogue_ext.product_metadata(record_id),
    fdc_id text NOT NULL UNIQUE CHECK (length(btrim(fdc_id)) > 0),
    branded_food_category text CHECK (length(btrim(branded_food_category)) > 0),
    food_category_id text CHECK (length(btrim(food_category_id)) > 0)
);

-- Fixed-width digest keys avoid B-tree limits for unusually long source strings.
-- Exact source values are retained; future loading must reject digest collisions.
CREATE TABLE catalogue_ext.categories (
    namespace text NOT NULL CHECK (namespace IN ('off_category','off_food_group','usda_branded_category')),
    category_sha256 bytea NOT NULL,
    category_value text NOT NULL CHECK (length(btrim(category_value)) > 0),
    snapshot_product_count bigint NOT NULL CHECK (snapshot_product_count > 0),
    PRIMARY KEY (namespace, category_sha256),
    CHECK (octet_length(category_sha256) = 32 AND category_sha256 = sha256(convert_to(category_value,'UTF8')))
);
CREATE TABLE catalogue_ext.category_memberships (
    namespace text NOT NULL,
    category_sha256 bytea NOT NULL,
    record_id bigint NOT NULL REFERENCES catalogue_ext.product_metadata(record_id),
    PRIMARY KEY (namespace, category_sha256, record_id),
    FOREIGN KEY (namespace, category_sha256) REFERENCES catalogue_ext.categories(namespace, category_sha256)
);
CREATE INDEX idx_ext_memberships_record ON catalogue_ext.category_memberships(record_id, namespace, category_sha256);

CREATE TABLE catalogue_ext.browse_shortcuts (
    display_order integer PRIMARY KEY CHECK (display_order BETWEEN 1 AND 8),
    namespace text NOT NULL CHECK (namespace = 'off_food_group'),
    category_sha256 bytea NOT NULL,
    display_name text NOT NULL CHECK (length(btrim(display_name)) > 0),
    UNIQUE (namespace, category_sha256),
    FOREIGN KEY (namespace, category_sha256) REFERENCES catalogue_ext.categories(namespace, category_sha256)
);

-- Store the selected reference rather than an arbitrary external URL.
-- Reconstruct a fixed OFF URL from trusted source code and reference at delivery time.
CREATE TABLE catalogue_ext.image_candidates (
    record_id bigint PRIMARY KEY REFERENCES catalogue_ext.product_metadata(record_id),
    image_key text NOT NULL CHECK (image_key ~ '^front_[a-z]{2}$'),
    image_id bigint NOT NULL CHECK (image_id > 0),
    revision bigint NOT NULL CHECK (revision > 0),
    height_400 integer NOT NULL CHECK (height_400 BETWEEN 1 AND 400),
    width_400 integer NOT NULL CHECK (width_400 BETWEEN 1 AND 400)
);
REVOKE ALL ON ALL TABLES IN SCHEMA catalogue_ext FROM PUBLIC, food_api;
-- Run after p2_5e1_enrichment_schema.sql in the same transaction, then ROLLBACK.
DO $verify$
DECLARE
    p record;
    h bytea := sha256(convert_to('en:fixture-category','UTF8'));
    bad_h bytea := sha256(convert_to('en:absent-category','UTF8'));
    ns text := 'off_food_group';
    t text;
    actual_tables text[];
BEGIN
    SELECT array_agg(tablename::text ORDER BY tablename::text) INTO actual_tables
    FROM pg_tables WHERE schemaname='catalogue_ext';
    IF actual_tables IS DISTINCT FROM ARRAY['browse_shortcuts','categories','category_memberships','image_candidates','product_metadata','usda_metadata']::text[] THEN
        RAISE EXCEPTION 'Unexpected enrichment table set';
    END IF;
    -- Borrow only a base identity to exercise the FK; all added metadata is synthetic.
    SELECT x.record_id, x.gtin14, x.off_code INTO STRICT p
    FROM catalogue.off_products x
    WHERE x.obsolete IS NOT TRUE AND x.off_code IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM catalogue.barcode_conflicts c WHERE c.gtin14=x.gtin14)
    ORDER BY x.record_id LIMIT 1;
    INSERT INTO catalogue_ext.product_metadata VALUES (p.record_id,p.gtin14,p.off_code,repeat('a',64),'{}'::jsonb);
    INSERT INTO catalogue_ext.usda_metadata VALUES (p.record_id,'fixture-fdc','Fixture category',NULL);
    INSERT INTO catalogue_ext.categories VALUES (ns,h,'en:fixture-category',1);
    INSERT INTO catalogue_ext.category_memberships VALUES (ns,h,p.record_id);
    INSERT INTO catalogue_ext.browse_shortcuts VALUES (1,ns,h,'Fixture category');
    INSERT INTO catalogue_ext.image_candidates VALUES (p.record_id,'front_en',1,1,400,300);
    RAISE NOTICE 'PASS: six tables and positive synthetic FK fixture';
    BEGIN
        INSERT INTO catalogue_ext.category_memberships VALUES (ns,h,p.record_id);
        RAISE EXCEPTION 'Duplicate membership accepted';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
        INSERT INTO catalogue_ext.category_memberships VALUES (ns,bad_h,p.record_id);
        RAISE EXCEPTION 'Orphan category accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    BEGIN
        INSERT INTO catalogue_ext.categories VALUES ('off_category',h,'different value',1);
        RAISE EXCEPTION 'Wrong category digest accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE catalogue_ext.product_metadata SET off_metadata='{"unexpected_field":true}'::jsonb;
        RAISE EXCEPTION 'Unexpected metadata field accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE catalogue_ext.product_metadata SET serving_projection_sha256='invalid';
        RAISE EXCEPTION 'Malformed fingerprint accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE catalogue_ext.image_candidates SET image_key='../front_en';
        RAISE EXCEPTION 'Invalid image key accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE catalogue_ext.image_candidates SET width_400=401;
        RAISE EXCEPTION 'Invalid dimensions accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        UPDATE catalogue_ext.browse_shortcuts SET namespace='off_category';
        RAISE EXCEPTION 'Unexpected shortcut namespace accepted';
    EXCEPTION WHEN check_violation THEN NULL; END;
    RAISE NOTICE 'PASS: eight negative integrity fixtures';
    IF has_schema_privilege('food_api','catalogue_ext','USAGE') OR has_schema_privilege('food_api','catalogue_ext','CREATE') THEN
        RAISE EXCEPTION 'Serving role unexpectedly has schema access';
    END IF;
    FOREACH t IN ARRAY actual_tables LOOP
        IF has_table_privilege('food_api',format('catalogue_ext.%I',t),'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') THEN
            RAISE EXCEPTION 'Serving role unexpectedly has table access: %',t;
        END IF;
    END LOOP;
    RAISE NOTICE 'PASS: food_api has no enrichment schema or table access';
END;
$verify$;
ROLLBACK;
DO $after$
BEGIN
    IF to_regnamespace('catalogue_ext') IS NOT NULL THEN
        RAISE EXCEPTION 'Unexpected enrichment schema after rollback';
    END IF;
    RAISE NOTICE 'PASS: rollback verified; no enrichment schema retained';
END;
$after$;
\echo SUCCESS: P2.5e.1 rollback-only schema rehearsal completed
