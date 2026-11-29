"""Pure view-model and snapshot-loading tests; --live checks DB via reader."""
import argparse
from copy import deepcopy
from .analytics_dashboard import dashboard_data
from .analytics_db_access import META,TABLES,digest,load_snapshot,reader_connection,list_runs,require


def fixture():
    return {'metadata':dict(zip(META,('i10_4a_history_ba7bc5364030','food-scan-live-ba7bc5364030','da3131b2a717934c055f0d334408b83838cf4460b0f164c74ba896e0020ed169',28,6,3,19,10,9))),
        'tables':{'status_counts':[['synthetic','barcode_scan',s,n] for s,n in [('ambiguous',2),('database_unavailable',2),('found',6),('invalid_barcode',2),('not_found',4)]]+[['synthetic','nova_prediction','predicted',3]],
        'nova_counts':[['synthetic','predicted',1,2],['synthetic','predicted',4,1],['synthetic','recorded',0,2],['synthetic','recorded',1,4]],
        'product_counts':[['synthetic','00000105000011',4],['synthetic','00000105000059',2]],
        'minute_counts':[[1795945260,1795945320,'synthetic',k,s,n] for k,s,n in [('barcode_scan','ambiguous',1),('barcode_scan','database_unavailable',1),('barcode_scan','found',3),('barcode_scan','invalid_barcode',1),('barcode_scan','not_found',2),('nova_prediction','predicted',2)]]}}


class MockResult:
    def __init__(self,rows): self.rows=rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows


class MockConn:
    def __init__(self,s,sha): self.s=s; self.sha=sha
    def execute(self,query,params):
        require(params==(self.s['metadata']['run_id'],),'Missing run filter')
        if 'analytics.pipeline_runs' in query: return MockResult([tuple(self.s['metadata'][k] for k in META)+(self.sha,)])
        for table in TABLES:
            if 'analytics.'+table in query: return MockResult([tuple(x) for x in self.s['tables'][table]])
        raise RuntimeError('Unexpected SQL')


def self_test():
    s=fixture(); sha=digest(s)
    require(sha=='1c688c609f7f9c11c466f1a2e78ad07238f24e5a68d9627a070074a3d962bca6','Fixture digest does not match supplied output')
    require(load_snapshot(MockConn(s,sha),s['metadata']['run_id'])==s,'Readback mismatch')
    d=dashboard_data(s)
    require((d['scans'],d['predictions'],d['found'],d['predicted'])==(16,3,6,3),'KPI mismatch')
    require(d['nova']['recorded']=={0:2,1:4} and d['nova']['predicted']=={1:2,4:1},'NOVA mismatch')
    require(d['products']==[('00000105000011',4),('00000105000059',2)],'Product order mismatch')
    require(d['minutes']==[('2026-11-29 09:41',8,2)],'Minute totals mismatch')
    for mode in ('digest','inflated','missing'):
        bad=deepcopy(s); h=sha
        if mode=='digest': h='a'*64
        elif mode=='inflated': bad['tables']['status_counts'][0][-1]+=1
        else: bad['tables']['minute_counts'].pop()
        try: load_snapshot(MockConn(bad,h),s['metadata']['run_id'])
        except RuntimeError: pass
        else: raise RuntimeError('Accepted corrupted snapshot: '+mode)
    print('PASS: exact supplied snapshot digest, dashboard KPIs, separate NOVA populations, GTIN strings, UTC minute counts and three negative checks')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--live',action='store_true'); a=p.parse_args(); self_test()
    if a.live:
        from .analytics_db_access import verify
        verify()
        with reader_connection() as conn:
            s=load_snapshot(conn,fixture()['metadata']['run_id']); require(s==fixture(),'Live snapshot differs from supplied fixture'); dashboard_data(s)
        print('SUCCESS: live dashboard data matches the verified I10.4b snapshot.')
