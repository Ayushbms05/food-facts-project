"""Read-only product enrichment, disabled unless explicitly enabled for local testing."""
import logging
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout
from .catalogue_lookup import normalize_barcode

router = APIRouter()
log = logging.getLogger(__name__)
FLAG = 'FOOD_EXTENDED_DETAILS_ENABLED'
META_FIELDS = (
    'categories_tags', 'food_groups_tags', 'ingredients_tags', 'labels_tags',
    'packaging_tags', 'data_quality_errors_tags', 'categories', 'compared_to_category',
    'product_quantity', 'product_quantity_unit', 'origins', 'manufacturing_places',
    'ingredients_n', 'known_ingredients_n', 'created_t', 'last_modified_t', 'packagings',
)
PACK_FIELDS = ('material', 'number_of_units', 'quantity_per_unit', 'quantity_per_unit_unit',
               'quantity_per_unit_value', 'recycling', 'shape', 'weight_measured')
BASE_SQL = '''SELECT p.record_id, p.gtin14, p.obsolete,
 EXISTS (SELECT 1 FROM catalogue.barcode_conflicts b WHERE b.gtin14=p.gtin14) AS conflict
 FROM catalogue.off_products p WHERE p.gtin14=%s ORDER BY p.record_id LIMIT 2'''
DETAIL_SQL = '''SELECT record_id, gtin14, off_metadata, usda_branded_category,
 usda_food_category_id, has_image_candidate
 FROM catalogue_ext.product_detail_read WHERE record_id=%s AND gtin14=%s LIMIT 2'''


def resolve(cur, gtin):
    cur.execute(BASE_SQL, (gtin,))
    base = cur.fetchall()
    if len(base) > 1 or any(row['conflict'] for row in base):
        return 409, {'status': 'ambiguous'}
    if not base or base[0]['obsolete'] is True:
        return 404, {'status': 'not_found'}
    record = base[0]
    cur.execute(DETAIL_SQL, (record['record_id'], gtin))
    rows = cur.fetchall()
    if not rows:
        return 404, {'status': 'extended_metadata_unavailable'}
    if len(rows) != 1:
        raise RuntimeError('Unexpected duplicate enrichment')
    row = rows[0]
    if row['record_id'] != record['record_id'] or row['gtin14'] != gtin:
        raise RuntimeError('Enrichment identity mismatch')
    metadata = row['off_metadata']
    if not isinstance(metadata, dict) or set(metadata) != set(META_FIELDS):
        raise RuntimeError('Unexpected metadata projection')
    safe = {field: metadata[field] for field in META_FIELDS}
    packs = safe['packagings']
    if packs is not None:
        if not isinstance(packs, list) or any(not isinstance(p, dict) or set(p) != set(PACK_FIELDS) for p in packs):
            raise RuntimeError('Unexpected packaging projection')
    if type(row['has_image_candidate']) is not bool:
        raise RuntimeError('Unexpected image availability')
    return 200, {
        'status': 'found', 'schema_version': 1,
        'record_id': record['record_id'], 'gtin14': gtin,
        'off_metadata': safe,
        'usda_metadata': {'branded_food_category': row['usda_branded_category'],
                          'food_category_id': row['usda_food_category_id']},
        'has_image_candidate': row['has_image_candidate'],
    }


@router.get('/products/{barcode}/extended')
def extended_product(barcode: str, request: Request):
    def reply(status, content):
        return JSONResponse(status_code=status, content=content, headers={'Cache-Control': 'no-store'})
    if os.environ.get(FLAG) != '1':
        return reply(503, {'status': 'extended_details_disabled'})
    try:
        gtin = normalize_barcode(barcode)
    except ValueError:
        gtin = None
    if not isinstance(gtin, str) or len(gtin) != 14 or not gtin.isascii() or not gtin.isdigit():
        return reply(400, {'status': 'invalid_barcode'})
    try:
        with request.app.state.pool.connection(timeout=2.0) as conn:
            with conn.transaction():
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                conn.execute("SET LOCAL statement_timeout = '2500ms'")
                with conn.cursor(row_factory=dict_row) as cur:
                    status, body = resolve(cur, gtin)
        return reply(status, body)
    except psycopg.errors.QueryCanceled:
        return reply(503, {'status': 'extended_details_timeout'})
    except (psycopg.Error, PoolTimeout):
        log.warning('Extended details database unavailable')
        return reply(503, {'status': 'database_unavailable'})
    except (RuntimeError, TypeError, ValueError, KeyError):
        log.error('Extended details consistency check failed')
        return reply(500, {'status': 'catalogue_inconsistent'})
