"""Explicit on-demand catalogue image delivery; upstream disabled by default."""
import logging
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout
from .catalogue_lookup import normalize_barcode
from .extended_details_api import BASE_SQL
from .prepare_p25d1_image_candidates import url
from .prepare_p25d2_image_probe import validate
from .product_image_cache import ImageCache
from .image_transport import bounded_fetch
from .image_access_policy import TOKEN_ENV, local_test_allowed

router = APIRouter()
log = logging.getLogger(__name__)
FLAG = 'FOOD_PRODUCT_IMAGES_ENABLED'
UPSTREAM_FLAG = 'FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED'
IMAGE_SQL = '''SELECT record_id,gtin14,off_code,serving_projection_sha256,
 image_key,image_id,revision,height_400,width_400
 FROM catalogue_ext.image_candidate_read WHERE record_id=%s AND gtin14=%s LIMIT 2'''


def reply(code, status):
    return JSONResponse(status_code=code, content={'status':status}, headers={'Cache-Control':'no-store'})


# One cache per server process. The deployment must use one worker.
# Constructed without external traffic, proxies, redirects or credentials.
_CACHE = ImageCache(None, fetcher=bounded_fetch)


def resolve(cur, gtin):
    cur.execute(BASE_SQL, (gtin,))
    rows = cur.fetchall()
    if len(rows)>1 or any(r['conflict'] for r in rows):
        return 409, 'ambiguous', None
    if not rows or rows[0]['obsolete'] is True:
        return 404, 'not_found', None
    record = rows[0]
    if record['gtin14'] != gtin or type(record['record_id']) is not int or record['record_id'] <= 0:
        raise RuntimeError('Base identity mismatch')
    cur.execute(IMAGE_SQL,(record['record_id'],gtin))
    rows = cur.fetchall()
    if not rows:
        return 404, 'image_unavailable', None
    if len(rows)!=1:
        raise RuntimeError('Duplicate image candidate')
    row = dict(rows[0])
    if row['record_id']!=record['record_id'] or row['gtin14']!=gtin or type(row['image_id']) is not int or row['image_id']<=0:
        raise RuntimeError('Candidate identity mismatch')
    row['candidate_url'] = url(row['off_code'],row['image_key'],row['revision'])
    validate(row)
    return 200, 'candidate_found', row


@router.get('/products/{barcode}/image')
def product_image(barcode: str, request: Request):
    if os.environ.get(FLAG) != '1':
        return reply(503,'product_images_disabled')
    # Local test only. Never proxy this listener. The normal phone launcher
    # disables both flags and strips the independent local-test credential.
    host = request.client.host if request.client else None
    if not local_test_allowed(host, request.scope.get('headers', ()), os.environ.get(TOKEN_ENV)):
        return reply(403,'local_image_test_only')
    try:
        gtin = normalize_barcode(barcode)
    except ValueError:
        gtin = None
    if not isinstance(gtin,str) or len(gtin)!=14 or not gtin.isascii() or not gtin.isdigit():
        return reply(400,'invalid_barcode')
    try:
        with request.app.state.pool.connection(timeout=2.0) as conn:
            with conn.transaction():
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                conn.execute("SET LOCAL statement_timeout = '2500ms'")
                with conn.cursor(row_factory=dict_row) as cur:
                    code,status,row = resolve(cur,gtin)
        # No pool connection or transaction held during network retrieval.
        if row is None:
            return reply(code,status)
        if os.environ.get(UPSTREAM_FLAG) != '1':
            return reply(503,'image_upstream_disabled')
        result = _CACHE.get(row)
        if result.status in ('verified_jpeg','cache_hit') and result.body:
            return Response(result.body,media_type='image/jpeg',headers={
                'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
                'X-Image-Attribution':'Open Food Facts contributors',
                'Link':f'<{row["candidate_url"]}>; rel="via", <https://world.openfoodfacts.org/terms-of-use>; rel="license"',
            })
        if result.status in ('busy','throttled','cooldown','upstream_blocked','network_error','upstream_error','transport_timeout','transport_error'):
            return reply(503,'image_temporarily_unavailable')
        return reply(404,'image_unavailable')
    except psycopg.errors.QueryCanceled:
        return reply(503,'image_lookup_timeout')
    except (psycopg.Error,PoolTimeout):
        log.warning('Image lookup database unavailable')
        return reply(503,'database_unavailable')
    except (RuntimeError,TypeError,ValueError,KeyError,ImportError):
        log.error('Image lookup or validation failed')
        return reply(500,'image_validation_failed')
