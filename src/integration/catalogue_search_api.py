"""Food Explorer router: read-only summaries; no research event collection."""
import logging
from typing import Literal
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout
from .catalogue_search import search_statement, page, SearchInputError, MIN_ID, MAX_ID

router = APIRouter()
log = logging.getLogger(__name__)

@router.get('/search/products')
def search(request: Request, q: str = Query(min_length=1, max_length=80),
           scope: Literal['all', 'name', 'brand'] = 'all',
           nova: int | None = Query(default=None, ge=1, le=4),
           india_only: bool = False,
           limit: int = Query(default=20, ge=1, le=50),
           after_id: int | None = Query(default=None, ge=MIN_ID, le=MAX_ID)):
    def reply(status, content):
        return JSONResponse(status_code=status, content=content, headers={'Cache-Control': 'no-store'})
    try:
        sql, params = search_statement(q, scope, nova, india_only, limit, after_id)
    except SearchInputError:
        return reply(400, {'status': 'invalid_search'})
    try:
        with request.app.state.pool.connection(timeout=2.0) as conn:
            with conn.transaction():
                conn.execute("SET LOCAL statement_timeout = '2500ms'")
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(sql, params)
                    result = page(cur.fetchall(), limit)
        return reply(200, result)
    except psycopg.errors.QueryCanceled:
        return reply(503, {'status': 'search_timeout'})
    except (psycopg.Error, PoolTimeout):
        log.warning('Catalogue search database unavailable')
        return reply(503, {'status': 'database_unavailable'})
    except RuntimeError:
        log.error('Catalogue search consistency check failed')
        return reply(500, {'status': 'catalogue_inconsistent'})
