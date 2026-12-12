"""One fixed-candidate local photograph review; no HTTP serving or persistent catalogue changes."""
import argparse
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import stat
from . import image_attribution_audit as audit
from . import image_transport as transport
from . import prepare_p25d2_image_probe as probe

GTIN = '05607047021262'
EXPECTED = dict(record_id=27, gtin14=GTIN, off_code='5607047021262', image_key='front_pt', image_id=7, revision=29, width_400=152, height_400=400, candidate_url='https://images.openfoodfacts.org/images/products/560/704/702/1262/front_pt.29.400.jpg')


def prepare_bytes(row, doc, *, fetch, lookup):
    audit.require(audit.summary(row) == EXPECTED, 'Candidate differs from reviewed snapshot')
    evidence = audit.verify(row, doc)
    identity = transport.checked_row(row)
    result = fetch(identity)
    if result.status != 'verified_jpeg':
        # Do not retry, even for a transient or throttled response.
        return {'status':result.status, 'retry_after_seconds':result.retry_after, 'legal_approval':False}, None, None
    body = result.body
    audit.require(isinstance(body,bytes) and probe.check_body(body, row['width_400'], row['height_400']) == 'verified_jpeg', 'JPEG failed parent validation')
    audit.require(transport.checked_row(lookup(GTIN)) == identity, 'Catalogue identity changed during download')
    credit = doc['product']['images'][str(row['image_id'])]['uploader']
    evidence.update(status='local_jpeg_verified_review_required', jpeg_bytes=len(body), jpeg_sha256=hashlib.sha256(body).hexdigest(), upstream_requests=1)
    return evidence, credit, body


def prepare(row, doc, *, fetch, lookup):
    evidence, credit, body = prepare_bytes(row, doc, fetch=fetch, lookup=lookup)
    return evidence, None if body is None else review_html(row, credit, body)


def review_html(row, credit, body):
    e = html.escape
    source = e(row['candidate_url'],quote=True)
    product = 'https://world.openfoodfacts.org/product/'+e(row['off_code'],quote=True)
    data = base64.b64encode(body).decode('ascii')
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>IngrediScope local photograph review</title><style>body{{font:16px system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem;line-height:1.5}}img{{display:block;max-width:100%;height:auto}}small{{color:#555}}a{{overflow-wrap:anywhere}}</style></head>
<body><h1>Local photograph review</h1><p>Catalogue candidate {e(row['gtin14'])}; revision {row['revision']}, image ID {row['image_id']}.</p>
<img alt="Selected front product photograph" width="{row['width_400']}" height="{row['height_400']}" src="data:image/jpeg;base64,{data}">
<p>Uploader credit supplied by Open Food Facts: <strong>{e(credit)}</strong></p>
<p><a href="{source}">Selected image source</a> · <a href="{product}">Source product</a> · <a href="{audit.LICENCE}">CC BY-SA 3.0</a></p>
<p>OFF selected 400px derivative; no additional image editing performed here.</p>
<small>Local review only. Uploader field is not independent proof of authorship. Review source notices and other rights before redistribution. No legal approval or public delivery.</small></body></html>'''


def write_review(directory, page):
    directory = Path(directory).resolve(strict=True)
    audit.require(directory.is_dir() and directory != probe.ROOT and probe.ROOT not in directory.parents, 'Review directory must be outside repository')
    info = directory.stat()
    audit.require(info.st_uid == os.getuid() and not stat.S_IMODE(info.st_mode) & 0o077, 'Review directory must be owned by you and private (0700)')
    path = directory/'review.html'
    fd = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(page)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--metadata',type=Path,required=True)
    p.add_argument('--review-dir',type=Path,required=True)
    p.add_argument('--fetch-one',action='store_true',required=True)
    args=p.parse_args()
    try:
        # Refuse an unsafe output location before any image request.
        d=args.review_dir.resolve(strict=True)
        info=d.stat()
        audit.require(d.is_dir() and d!=probe.ROOT and probe.ROOT not in d.parents and info.st_uid==os.getuid() and not stat.S_IMODE(info.st_mode)&0o077 and not os.path.lexists(d/'review.html'), 'Unsafe or occupied review directory')
        row=audit.candidate_for(GTIN)
        result,page=prepare(row,audit.read_metadata(args.metadata),fetch=transport.bounded_fetch,lookup=audit.candidate_for)
        if page is not None: write_review(d,page)
        print(json.dumps(result,indent=2,ensure_ascii=True))
        if page is None: raise SystemExit(1)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        raise SystemExit('FAIL: local review validation failed; no delivery enabled; do not automatically retry')

if __name__=='__main__': main()
