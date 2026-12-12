"""Read-only, one-product image attribution audit; no upstream requests or image bytes."""
import argparse
import json
from pathlib import Path
import re
from .prepare_p25d1_image_candidates import url

MAX_JSON = 2 * 1024 * 1024
LICENCE = 'https://creativecommons.org/licenses/by-sa/3.0/'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'[1-9][0-9]{0,17}', value):
        return int(value)
    raise ValueError('Invalid numeric image metadata')


def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, 'Duplicate JSON key')
        out[k] = v
    return out


def read_metadata(path):
    with Path(path).open('rb') as f:
        data = f.read(MAX_JSON + 1)
    require(len(data) <= MAX_JSON, 'Metadata file exceeds limit')
    return json.loads(data, object_pairs_hook=unique)


def candidate_for(gtin):
    # Same restricted role and resolver as product_image_api, but no cache or transport call.
    import psycopg
    from psycopg.rows import dict_row
    from .api_db_access import api_connection_kwargs
    from .product_image_api import resolve
    require(isinstance(gtin, str) and re.fullmatch(r'0[0-9]{13}', gtin), 'Expected zero-prefixed GTIN14')
    with psycopg.connect(**api_connection_kwargs()) as conn:
        with conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            conn.execute("SET LOCAL statement_timeout = '2500ms'")
            with conn.cursor(row_factory=dict_row) as cur:
                code, status, row = resolve(cur, gtin)
    require(code == 200 and row is not None, 'No verified live image candidate: '+status)
    return row


def summary(row):
    return {k: row[k] for k in ('record_id','gtin14','off_code','image_key','image_id','revision','width_400','height_400','candidate_url')}


def verify(row, doc):
    """Match legacy API image schema exactly; reject missing/stale credit. No legal approval."""
    require(isinstance(doc, dict) and type(doc.get('status')) is int and doc['status']==1, 'Product not found or unsupported response')
    product = doc.get('product')
    require(isinstance(product, dict) and product.get('code') == row['off_code'], 'Source product code mismatch')
    require(doc.get('code', row['off_code']) == row['off_code'], 'Response code mismatch')
    require(row['gtin14']=='0'+row['off_code'], 'Candidate identity mismatch')
    expected = url(row['off_code'], row['image_key'], row['revision'])
    require(expected is not None and row['candidate_url']==expected, 'Candidate URL mismatch')
    images = product.get('images')
    require(isinstance(images, dict), 'Unsupported image metadata schema')
    selected = images.get(row['image_key'])
    require(isinstance(selected, dict), 'Selected image missing')
    require(number(selected.get('imgid'))==number(row['image_id']), 'Raw image ID mismatch')
    require(number(selected.get('rev'))==number(row['revision']), 'Selected revision mismatch')
    sizes = selected.get('sizes')
    size = sizes.get('400') if isinstance(sizes, dict) else None
    require(isinstance(size, dict) and number(size.get('w'))==row['width_400'] and number(size.get('h'))==row['height_400'], 'Selected dimensions mismatch')
    raw = images.get(str(row['image_id']))
    require(isinstance(raw, dict), 'Raw image metadata missing')
    credit = raw.get('uploader')
    require(isinstance(credit, str) and 0<len(credit)<=256 and credit==credit.strip() and all(c.isprintable() for c in credit), 'Uploader credit missing or invalid')
    # Do not expose contributor identifiers in logs or store them in the repository.
    return {'status':'metadata_match_review_required','uploader_credit_present':True,'candidate':summary(row),'licence_reference':LICENCE,'modification_notice':'OFF selected 400px derivative; no additional app editing in proposed display','legal_approval':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gtin',required=True)
    p.add_argument('--metadata',type=Path,help='Locally saved OFF API v2 JSON; never committed')
    args=p.parse_args()
    try:
        row=candidate_for(args.gtin)
        result=verify(row,read_metadata(args.metadata)) if args.metadata else summary(row)
        print(json.dumps(result,indent=2,ensure_ascii=True))
    except (ValueError, KeyError, OSError, RuntimeError, TypeError):
        raise SystemExit('FAIL: candidate or attribution metadata did not pass validation; no images enabled')

if __name__=='__main__':
    main()
