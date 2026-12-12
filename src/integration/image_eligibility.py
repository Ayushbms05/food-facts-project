"""Read-only eligibility and optional single-image local review for supported OFF products.
No serving, database writes, automatic retries, or legal approval. Metadata is operator supplied.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from . import image_attribution_audit as audit
from . import image_transport as transport
from . import image_local_review as review
from . import prepare_p25d2_image_probe as probe


def identity(gtin, row):
    audit.require(isinstance(gtin,str) and re.fullmatch(r'0[0-9]{13}',gtin) is not None,
                  'Unsupported barcode')
    checked = transport.checked_row(row)
    audit.require(checked['gtin14']==gtin, 'Requested product identity mismatch')
    return checked


def eligible(gtin, row, doc):
    checked = identity(gtin,row)
    evidence = audit.verify(checked,doc)
    evidence.update(status='eligible_for_local_review',image_serving_enabled=False,
                    upstream_image_requests=0)
    return evidence


def fetch_review(gtin,row,doc,*,fetch,lookup):
    checked = identity(gtin,row)
    evidence = eligible(gtin,checked,doc)
    # Recheck before releasing any request, then again after the download.
    audit.require(identity(gtin,lookup(gtin))==checked,'Candidate changed before fetch')
    result = fetch(checked.copy())
    evidence['upstream_image_requests']=1
    if result.status!='verified_jpeg':
        evidence.update(status=result.status,retry_after_seconds=result.retry_after)
        return evidence,None
    body = result.body
    audit.require(isinstance(body,bytes) and probe.check_body(body,checked['width_400'],checked['height_400'])=='verified_jpeg','JPEG validation failed')
    audit.require(identity(gtin,lookup(gtin))==checked,'Candidate changed after fetch')
    credit = doc['product']['images'][str(checked['image_id'])]['uploader']
    evidence.update(status='local_jpeg_verified_review_required',jpeg_bytes=len(body),jpeg_sha256=hashlib.sha256(body).hexdigest())
    return evidence,review.review_html(checked,credit,body)


def check_directory(directory):
    d=Path(directory).resolve(strict=True)
    info=d.stat()
    audit.require(d.is_dir() and d!=probe.ROOT and probe.ROOT not in d.parents and
                  info.st_uid==os.getuid() and not stat.S_IMODE(info.st_mode)&0o077 and
                  not os.path.lexists(d/'review.html'),'Unsafe or occupied review directory')
    return d


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gtin',required=True)
    p.add_argument('--metadata',type=Path)
    p.add_argument('--review-dir',type=Path)
    p.add_argument('--fetch-one',action='store_true')
    p.add_argument('--reviewed-source-notices',action='store_true')
    args=p.parse_args()
    if args.fetch_one:
        if not (args.metadata and args.review_dir and args.reviewed_source_notices):
            p.error('Fetch requires metadata, private review directory and reviewed source notices')
    elif args.review_dir or args.reviewed_source_notices:
        p.error('Review options require --fetch-one')
    try:
        d=check_directory(args.review_dir) if args.fetch_one else None
        row=identity(args.gtin,audit.candidate_for(args.gtin))
        if not args.metadata:
            evidence={'status':'candidate_found_metadata_required','candidate':audit.summary(row),'legal_approval':False,'image_serving_enabled':False,'upstream_image_requests':0}
        else:
            doc=audit.read_metadata(args.metadata)
            if args.fetch_one:
                evidence,page=fetch_review(args.gtin,row,doc,fetch=transport.bounded_fetch,lookup=audit.candidate_for)
                if page is not None: review.write_review(d,page)
            else:
                evidence=eligible(args.gtin,row,doc)
        print(json.dumps(evidence,indent=2,ensure_ascii=True))
        if args.fetch_one and page is None: raise SystemExit(1)
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,RecursionError):
        raise SystemExit('FAIL: candidate or review validation failed; no delivery enabled; do not automatically retry')

if __name__=='__main__':main()
