"""Read-only category browsing; explicitly enabled for local testing."""
import logging
import os
import re
from typing import Literal, Optional

from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout

router = APIRouter()
log = logging.getLogger(__name__)
FLAG = 'FOOD_CATEGORY_BROWSE_ENABLED'
Namespace = Literal['off_category', 'off_food_group', 'usda_branded_category']
Scope = Literal['all', 'name', 'brand']
SHORTCUT_SQL = '''SELECT display_order,display_name,namespace,
 encode(category_sha256,'hex') AS category_hash,category_value,snapshot_product_count
 FROM catalogue_ext.category_browse_read ORDER BY display_order'''
CATEGORY_SQL = '''SELECT namespace,encode(category_sha256,'hex') AS category_hash,
 category_value,snapshot_product_count FROM catalogue_ext.category_dictionary_read
 WHERE namespace=%s AND category_sha256=%s'''
PAGE_SQL = '''SELECT p.record_id,p.gtin14,p.product_name,p.brands,p.recorded_nova,
 p.india_tagged,(b.gtin14 IS NOT NULL) AS barcode_conflict
 FROM catalogue_ext.category_membership_read m
 JOIN catalogue.off_products p ON p.record_id=m.record_id AND p.gtin14=m.gtin14 AND p.off_code=m.off_code
 LEFT JOIN catalogue.barcode_conflicts b ON b.gtin14=p.gtin14
 WHERE m.namespace=%s AND m.category_sha256=%s AND p.obsolete IS NOT TRUE'''


def reply(code, body):
    return JSONResponse(status_code=code, content=body, headers={'Cache-Control':'no-store'})


def read(request, operation):
    if os.environ.get(FLAG) != '1':
        return reply(503, {'status':'category_browse_disabled'})
    try:
        with request.app.state.pool.connection(timeout=2.0) as conn:
            with conn.transaction():
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                conn.execute("SET LOCAL statement_timeout = '2500ms'")
                with conn.cursor(row_factory=dict_row) as cur:
                    code, body = operation(cur)
        return reply(code, body)
    except psycopg.errors.QueryCanceled:
        return reply(503, {'status':'category_browse_timeout'})
    except (psycopg.Error, PoolTimeout):
        log.warning('Category browse database unavailable')
        return reply(503, {'status':'database_unavailable'})
    except (RuntimeError, TypeError, ValueError, KeyError):
        log.error('Category browse consistency check failed')
        return reply(500, {'status':'catalogue_inconsistent'})


def shortcut_rows(cur):
    cur.execute(SHORTCUT_SQL)
    rows = cur.fetchall()
    if [r['display_order'] for r in rows] != list(range(1,9)):
        raise RuntimeError('Unexpected shortcut order')
    return 200, {'status':'ok','schema_version':1,'items':rows,'count_basis':'snapshot_before_live_filters'}


def page_query(namespace, digest, q, scope, nova, india_only, after_id, limit):
    sql = PAGE_SQL
    params = [namespace, digest]
    if after_id is not None:
        sql += ' AND m.record_id>%s'; params.append(after_id)
    if q is not None:
        pattern = '%' + q.replace('!','!!').replace('%','!%').replace('_','!_') + '%'
        columns = {'name':('p.product_name',),'brand':('p.brands',),'all':('p.product_name','p.brands')}[scope]
        sql += ' AND (' + ' OR '.join(c + " ILIKE %s ESCAPE '!'" for c in columns) + ')'
        params.extend([pattern]*len(columns))
    if india_only:
        sql += ' AND p.india_tagged IS TRUE'
    if nova is not None:
        sql += ' AND p.recorded_nova=%s'; params.append(nova)
    sql += ' ORDER BY m.record_id LIMIT %s'; params.append(limit+1)
    return sql, tuple(params)


def products(cur, namespace, digest, q, scope, nova, india_only, after_id, limit):
    cur.execute(CATEGORY_SQL,(namespace,digest))
    category = cur.fetchone()
    if category is None:
        return 404, {'status':'category_not_found'}
    sql, params = page_query(namespace,digest,q,scope,nova,india_only,after_id,limit)
    cur.execute(sql,params)
    rows = cur.fetchall()
    ids = [r['record_id'] for r in rows]
    if len(rows)>limit+1 or ids!=sorted(set(ids)) or any(type(i) is not int or i<= (after_id or 0) for i in ids):
        raise RuntimeError('Invalid page ordering')
    more = len(rows)>limit
    items = rows[:limit]
    return 200, {'status':'ok','schema_version':1,'category':category,'items':items,
                 'has_more':more,'next_after_id':items[-1]['record_id'] if more else None,
                 'count_basis':'snapshot_before_live_filters'}


@router.get('/browse/categories')
def browse_categories(request: Request):
    return read(request,shortcut_rows)


@router.get('/browse/products')
def browse_products(request: Request, namespace: Namespace,
                    category_hash: str = Query(...,min_length=64,max_length=64),
                    q: Optional[str] = Query(None,max_length=80), scope: Scope = 'all',
                    nova: Optional[int] = Query(None,ge=1,le=4), india_only: bool = False,
                    after_id: Optional[int] = Query(None,ge=1,le=9223372036854775807),
                    limit: int = Query(20,ge=1,le=50)):
    if os.environ.get(FLAG) != '1':
        return reply(503, {'status':'category_browse_disabled'})
    if re.fullmatch('[0-9a-f]{64}',category_hash) is None:
        return reply(400,{'status':'invalid_category_hash'})
    if q is not None:
        q=q.strip()
        if '\x00' in q or not any(all(c.isalnum() for c in q[i:i+3]) for i in range(len(q)-2)):
            return reply(400,{'status':'invalid_search_query'})
    return read(request,lambda cur: products(cur,namespace,bytes.fromhex(category_hash),q,scope,nova,india_only,after_id,limit))
