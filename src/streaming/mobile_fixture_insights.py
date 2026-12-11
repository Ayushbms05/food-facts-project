"""Opt-in development endpoint for verified synthetic aggregate snapshots only."""
import os
import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from .mobile_fixture_reader import connection, list_latest, load_latest, verify_permissions
from .mobile_fixture_dashboard import view_model

router = APIRouter()
FLAG = 'FOOD_FIXTURE_INSIGHTS_ENABLED'
PREFERRED = 'food-mobile-test-p22a-052765c621fb'
log = logging.getLogger(__name__)


def response(status, body):
    return JSONResponse(status_code=status, content=body, headers={'Cache-Control':'no-store'})


def summary(snapshot):
    v = view_model(snapshot)  # validates schema, totals and aggregate hash
    return {'status':'ok','schema_version':1,'data_source':'development_fixture',
            'topic':v['topic'],'revision':v['revision'],'window_minutes':5,
            'totals':v['totals'],'lookup_success_pct':v['lookup_rate'],
            'prediction_completion_pct':v['completion_rate'],'counts':v['counts']}


@router.get('/insights/fixture', tags=['Development fixtures'])
def fixture_insights():
    """Read one latest verified fixture snapshot; never publish telemetry."""
    if os.environ.get(FLAG) != '1':
        return response(404, {'status':'fixture_disabled'})
    try:
        with connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            verify_permissions(conn)
            topics = list_latest(conn)
            if not topics:
                return response(404, {'status':'no_fixture_snapshot'})
            topic = PREFERRED if PREFERRED in topics else min(topics)
            s = load_latest(conn,topic)
            result = summary(s)
            if result['topic'] != topic or result['revision'] != topics[topic]:
                raise RuntimeError('Unexpected snapshot identity')
        return response(200,result)
    except Exception as exc:
        # Do not expose exceptions, paths, credentials, or SQL to callers.
        log.warning('Fixture insights unavailable: %s', type(exc).__name__)
        return response(503, {'status':'fixture_unavailable'})
