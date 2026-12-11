"""P2.4d: explicit local HTTP regression and bounded search latency samples."""
import argparse
import json
import statistics
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

BASE = 'http://127.0.0.1:8000'

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def request(path, **params):
    url = BASE + path + ('?' + urlencode(params) if params else '')
    start = time.perf_counter()
    try:
        response = OPENER.open(Request(url, headers={'Accept': 'application/json'}), timeout=8)
    except HTTPError as exc:
        response = exc
    with response:
        code = response.code
        raw = response.read(512 * 1024 + 1)
        require(len(raw) <= 512 * 1024, 'Response exceeded test size bound')
        body = json.loads(raw)
        cache = response.headers.get('Cache-Control')
    return code, body, cache, (time.perf_counter() - start) * 1000


def verify_page(body, limit, after=None, nova=None, india=False):
    require(isinstance(body, dict) and set(body) == {'status','items','has_more','next_after_id'}, 'Wrong response shape')
    require(body['status'] == 'ok' and type(body['has_more']) is bool, 'Wrong search status')
    items = body['items']
    require(isinstance(items, list) and len(items) <= limit, 'Page exceeds limit')
    ids = []
    fields = {'record_id','gtin14','product_name','brands','recorded_nova','india_tagged','barcode_conflict'}
    for item in items:
        require(isinstance(item, dict) and set(item) == fields, 'Wrong summary fields')
        rid = item['record_id']
        require(type(rid) is int and -(2**63) <= rid < 2**63, 'Invalid record ID')
        require(after is None or rid > after, 'Cursor not advanced')
        ids.append(rid)
        gtin = item['gtin14']
        require(isinstance(gtin,str) and len(gtin)==14 and gtin.isascii() and gtin.isdigit(), 'Invalid GTIN shape')
        for field in ('product_name','brands'):
            val = item[field]
            require(val is None or (isinstance(val,str) and len(val)<=300), 'Unbounded text field')
        n = item['recorded_nova']
        require(n is None or (type(n) is int and n in (1,2,3,4)), 'Invalid recorded NOVA')
        require(item['india_tagged'] is None or type(item['india_tagged']) is bool, 'Invalid India flag')
        require(type(item['barcode_conflict']) is bool, 'Invalid conflict flag')
        if nova is not None: require(n == nova, 'NOVA filter leaked')
        if india: require(item['india_tagged'] is True, 'India filter leaked')
    require(all(a < b for a,b in zip(ids,ids[1:])), 'Non-increasing page IDs')
    if body['has_more']:
        require(len(items)==limit and type(body['next_after_id']) is int and body['next_after_id']==ids[-1], 'Invalid next cursor')
    else:
        require(body['next_after_id'] is None, 'Terminal page exposes cursor')
    return items


def fetch_page(params, limit, after=None):
    query = dict(params, limit=limit)
    if after is not None: query['after_id'] = after
    code, body, cache, elapsed = request('/search/products', **query)
    require(code == 200, 'Search HTTP '+str(code)+' status '+str(body.get('status') if isinstance(body,dict) else 'unknown'))
    require(cache == 'no-store', 'Missing no-store header')
    items = verify_page(body, limit, after, params.get('nova'), params.get('india_only',False))
    return items, body['has_more'], body['next_after_id'], elapsed


def compare_pages(params):
    reference, _, _, _ = fetch_page(params, 15)
    require(bool(reference), 'Expected nonempty catalogue fixture')
    joined = []
    cursor = None
    for _ in range(3):
        items, more, cursor, _ = fetch_page(params, 5, cursor)
        joined.extend(items)
        if not more: break
    require(joined == reference, 'Small pages differ from reference page')
    return len(joined)


def live():
    # Read-only requests; no pilot headers or personal information.
    cases = [('name', {'q':'milk','scope':'name'}),
             ('brand', {'q':'nestle','scope':'brand'}),
             ('combined', {'q':'cardamom','scope':'all'}),
             ('India + NOVA', {'q':'milk','nova':1,'india_only':True})]
    for name, params in cases:
        n = compare_pages(params)
        print(f'PASS: {name}: {n} ordered results reconcile across pages',flush=True)
    params = {'q':'milk','scope':'name'}
    first = fetch_page(params,5)[:3]
    require(fetch_page(params,5)[:3] == first, 'Repeat page changed')
    print('PASS: repeated first page unchanged')
    for params, after in [({'q':'zzqvnoresultxk'},None),({'q':'milk'},2**63-1)]:
        require(fetch_page(params,5,after)[:3] == ([],False,None), 'Expected terminal empty page')
    print('PASS: no-match and terminal cursor pages')
    for params, expected in [({'q':'ab'},400),({'q':'milk','limit':51},422),({'q':'milk','scope':'other'},422),({'q':'milk','nova':5},422),({'q':'milk','after_id':2**63},422)]:
        code, body, _, _ = request('/search/products',**params)
        require(code == expected, 'Unexpected invalid-input HTTP status')
        require(body == {'status':'invalid_search' if expected==400 else 'invalid_request'}, 'Unexpected error contract')
    print('PASS: invalid search parameters rejected')
    # Check the original detail endpoint for the known nonconflicting summaries.
    for item in first[0]:
        code, body, _, _ = request('/products/'+item['gtin14'])
        if item['barcode_conflict']:
            require(code==409 and body.get('status')=='ambiguous', 'Conflict safeguard mismatch')
        else:
            require(code==200 and body.get('status')=='found' and body.get('product',{}).get('record_id')==item['record_id'], 'Detail identity mismatch')
    print('PASS: first-page summaries agree with barcode detail identities/status')
    print('===== API latency samples (1 warmup + 5 measured requests per case) =====')
    for name, params in cases + [('no match',{'q':'zzqvnoresultxk'})]:
        fetch_page(params,20)
        times=[fetch_page(params,20)[3] for _ in range(5)]
        print(f'{name}: median={statistics.median(times):.2f} ms; min={min(times):.2f} ms; max={max(times):.2f} ms',flush=True)
    print('SUCCESS: P2.4d local HTTP pagination, filtering and latency checks passed')


def item(i=1):
    return {'record_id':i,'gtin14':'00000000000017','product_name':'Milk','brands':None,'recorded_nova':1,'india_tagged':True,'barcode_conflict':False}


def body(items, more=False, cursor=None):
    return {'status':'ok','items':items,'has_more':more,'next_after_id':cursor}


class Tests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(verify_page(body([item(1),item(2)],True,2),2,nova=1,india=True),[item(1),item(2)])
    def test_empty(self):
        self.assertEqual(verify_page(body([]),5),[])
    def test_bad_order(self):
        for rows in ([item(2),item(1)],[item(1),item(1)]):
            with self.assertRaises(AssertionError):verify_page(body(rows),2)
    def test_bad_cursor(self):
        for payload in (body([item()],True,2),body([item()],False,1),body([],True,1)):
            with self.assertRaises(AssertionError):verify_page(payload,1)
        with self.assertRaises(AssertionError):verify_page(body([item()]),1,after=1)
    def test_filters(self):
        with self.assertRaises(AssertionError):verify_page(body([item()]),1,nova=4)
        with self.assertRaises(AssertionError):verify_page(body([dict(item(),india_tagged=False)]),1,india=True)
    def test_bounds(self):
        for row in (dict(item(),product_name='x'*301),dict(item(),barcode_conflict='false'),dict(item(),gtin14='123'),dict(item(),recorded_nova=True)):
            with self.assertRaises(AssertionError):verify_page(body([row]),1)
        with self.assertRaises(AssertionError):verify_page(body([item(1),item(2)]),1)
    def test_page_comparison(self):
        from unittest.mock import patch
        rows=[item(i) for i in range(1,16)]
        def fake(params,limit,after=None):
            eligible=[r for r in rows if after is None or r['record_id']>after]
            part=eligible[:limit];more=len(eligible)>limit
            return part,more,part[-1]['record_id'] if more else None,0
        with patch(__name__+'.fetch_page',side_effect=fake): self.assertEqual(compare_pages({'q':'milk'}),15)
        with patch(__name__+'.fetch_page',side_effect=[(rows,False,None,0),([rows[0]],False,None,0)]):
            with self.assertRaises(AssertionError):compare_pages({'q':'milk'})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--live',action='store_true');args=p.parse_args()
    if args.live: live()
    else: unittest.main(argv=['test_p2_4d_catalogue_search_live'],verbosity=2)
