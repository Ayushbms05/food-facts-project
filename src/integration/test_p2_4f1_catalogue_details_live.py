"""P2.4f.1: read-only local detail contract audit; no telemetry opt-in."""
import argparse
import json
import re
import unittest
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlencode

BASE = 'http://127.0.0.1:8000'
MAX_BYTES = 4 * 1024 * 1024
JSON_FIELDS = ('ingredients_structured_json', 'country_tags_json', 'allergen_tags_json',
               'trace_tags_json', 'additive_tags_json', 'nutrients_json')
TEXT_FIELDS = ('product_name', 'brands', 'ingredients_raw', 'ingredients_en',
               'quantity', 'serving_size', 'nutrition_data_per', 'nutriscore_grade')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def get(path, params=None):
    if not (path == '/search/products' or re.fullmatch(r'/products/[0-9]{14}', path)):
        raise ValueError('unexpected local path')
    opener = build_opener(ProxyHandler({}), NoRedirect())
    url = BASE + path + ('?' + urlencode(params) if params else '')
    req = Request(url, headers={'Accept': 'application/json'})
    try:
        response = opener.open(req, timeout=12)
    except HTTPError as exc:
        response = exc
    with response as r:
        code = r.code
        if r.headers.get_content_type() != 'application/json':
            raise ValueError('unexpected content type')
        raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('response exceeds audit size limit')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('expected object response')
        return code, result

def require(ok, message):
    if not ok:
        raise ValueError(message)

def verify(item, code, detail):
    require(type(item.get('record_id')) is int and re.fullmatch(r'[0-9]{14}', item.get('gtin14','')) is not None, 'invalid summary identity')
    require(type(item.get('barcode_conflict')) is bool, 'missing conflict flag')
    require(detail.get('gtin14') == item['gtin14'], 'barcode mismatch')
    if item['barcode_conflict']:
        require(code == 409 and detail.get('status') == 'ambiguous' and type(detail.get('matching_rows')) is int and detail['matching_rows'] > 1, 'conflict was not rejected')
        require('product' not in detail, 'ambiguous detail leaked a selected product')
        return None
    require(code == 200 and detail.get('status') == 'found' and detail.get('matching_rows') == 1, 'expected singleton detail')
    p = detail.get('product')
    require(isinstance(p, dict), 'missing product')
    require(type(p.get('record_id')) is int and p['record_id'] == item['record_id'] and p.get('gtin14') == item['gtin14'], 'selected record mismatch')
    require(p.get('obsolete') is not True, 'obsolete product')
    require(p.get('recorded_nova') == item.get('recorded_nova'), 'recorded NOVA mismatch')
    for field in ('product_name','brands'):
        value = p.get(field)
        require(value is None or isinstance(value,str), 'unexpected text type: '+field)
        require((value[:300] if value is not None else None) == item.get(field), 'summary mismatch: '+field)
    require(p.get('india_tagged') == item.get('india_tagged'), 'India tag mismatch')
    require(isinstance(detail.get('curated_link_status'),str), 'missing link status')
    comparison = detail.get('source_comparison')
    require(comparison is None or (isinstance(comparison,dict) and detail['curated_link_status']=='consistent_checked_fields' and comparison.get('record_count')==1), 'unchecked comparison exposed')
    return p

def shape(value):
    if value is None: return 'null'
    if isinstance(value,str):
        if not value.strip(): return 'blank text'
        try: value = json.loads(value)
        except (ValueError, RecursionError): return 'invalid JSON text'
    if isinstance(value,dict):
        keys = sorted(str(k) for k in value)
        return 'object; keys=' + repr(keys[:20]) + (' ...' if len(keys)>20 else '')
    if isinstance(value,list):
        types = sorted(set(type(x).__name__ for x in value))
        keys = sorted({str(k) for x in value[:10] if isinstance(x,dict) for k in x})
        return f'array; length={len(value)}; types={types}; sample object keys={keys[:20]}'
    return 'scalar: '+type(value).__name__

def live():
    checked = set(); found = conflicts = 0
    for query in ('milk','cardamom','nestle'):
        code, payload = get('/search/products', {'q':query, 'limit':5})
        require(code==200 and payload.get('status')=='ok' and isinstance(payload.get('items'),list), 'search unavailable')
        require(0 < len(payload['items']) <= 5, 'unexpected sample size')
        for item in payload['items']:
            require(isinstance(item,dict), 'invalid summary')
            key = item['record_id']
            if key in checked: continue
            checked.add(key)
            code, result = get('/products/'+item['gtin14'])
            product = verify(item,code,result)
            if product is None:
                conflicts += 1
                print(f'PASS record {key}: ambiguous barcode blocked')
                continue
            found += 1
            print(f'PASS record {key}: matching detail; link={result["curated_link_status"]}')
            for field in TEXT_FIELDS:
                v = product.get(field)
                print(f'  {field}: '+('null' if v is None else f'text ({len(v)} chars)' if isinstance(v,str) else type(v).__name__))
            for field in JSON_FIELDS:
                print(f'  {field}: {shape(product.get(field))}')
            comparison = result.get('source_comparison')
            print('  source_comparison: '+('null' if comparison is None else shape(comparison)))
    require(found > 0, 'no singleton detail verified')
    print(f'SUCCESS: {found} singleton details verified; {conflicts} conflicting summaries checked. Conflict coverage may be zero.')
    print('Metadata shape audit only; no inference about nutrition units, allergen absence or formulation identity.')

class Tests(unittest.TestCase):
    def setUp(self):
        self.item={'record_id':5,'gtin14':'00000105000011','barcode_conflict':False,'product_name':'Tea','brands':None,'recorded_nova':None,'india_tagged':None}
        self.detail={'status':'found','gtin14':self.item['gtin14'],'matching_rows':1,'product':{k:v for k,v in self.item.items() if k!='barcode_conflict'},'curated_link_status':'no_curated_link','source_comparison':None}
    def test_singleton(self): self.assertEqual(verify(self.item,200,self.detail)['record_id'],5)
    def test_record_mismatch(self):
        self.detail['product']['record_id']=6
        with self.assertRaises(ValueError): verify(self.item,200,self.detail)
    def test_conflict(self):
        self.item['barcode_conflict']=True
        self.assertIsNone(verify(self.item,409,{'status':'ambiguous','gtin14':self.item['gtin14'],'matching_rows':2}))
        with self.assertRaises(ValueError): verify(self.item,200,self.detail)
    def test_obsolete(self):
        self.detail['product']['obsolete']=True
        with self.assertRaises(ValueError): verify(self.item,200,self.detail)
    def test_comparison(self):
        self.detail['source_comparison']={'record_count':1}
        with self.assertRaises(ValueError): verify(self.item,200,self.detail)
    def test_shapes(self):
        self.assertEqual(shape(None),'null')
        self.assertEqual(shape('broken'),'invalid JSON text')
        self.assertIn('object;',shape('{"a":1}'))
        self.assertIn('array;',shape('[{"a":1}]'))
    def test_summary_truncation(self):
        self.item['product_name']='a'*300; self.detail['product']['product_name']='a'*301
        verify(self.item,200,self.detail)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--live',action='store_true'); args=parser.parse_args()
    if args.live: live()
    else: unittest.main(argv=[__file__],verbosity=2)
