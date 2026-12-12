"""One reviewed photograph, private one-shot HTTPS rehearsal; no upstream work in route."""
import base64
import hashlib
import json
import os
import re
import time
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from . import image_https_fixture as auth
from . import image_local_review as review
from . import image_attribution_audit as audit
from . import prepare_p25d2_image_probe as probe

FLAG = 'FOOD_IMAGE_REVIEWED_HTTPS_ENABLED'
DEADLINE_ENV = 'FOOD_IMAGE_REVIEWED_HTTPS_DEADLINE_NS'
MAX_SESSION_NS = 600_000_000_000
BUNDLE_ENV = 'FOOD_IMAGE_REVIEWED_HTTPS_BUNDLE'
PATH = '/images/reviewed-product'
DIGEST = '3940f110739738d8b419c48457f56b118acc9c9c3639ee71895efe6ed73b82c0'
BYTE_COUNT = 14785
MAX_BUNDLE = 32768
NOTICE = 'OFF selected 400px derivative; no additional image editing performed.'
router = APIRouter()


def validate_bundle(bundle):
    audit.require(isinstance(bundle,dict) and set(bundle)=={'status','schema_version','candidate','jpeg_base64','jpeg_bytes','jpeg_sha256','uploader_credit','licence_reference','source_product_url','modification_notice','legal_approval'}, 'Invalid bundle fields')
    audit.require(bundle['status']=='reviewed_image_rehearsal' and type(bundle['schema_version']) is int and bundle['schema_version']==1 and bundle['legal_approval'] is False, 'Invalid bundle scope')
    audit.require(bundle['candidate']==review.EXPECTED, 'Invalid image identity')
    audit.require(bundle['licence_reference']==audit.LICENCE and bundle['source_product_url']=='https://world.openfoodfacts.org/product/'+review.EXPECTED['off_code'] and bundle['modification_notice']==NOTICE, 'Invalid attribution reference')
    credit=bundle['uploader_credit']
    audit.require(isinstance(credit,str) and 0<len(credit)<=256 and credit==credit.strip() and all(c.isprintable() for c in credit), 'Invalid credit')
    encoded=bundle['jpeg_base64']
    audit.require(isinstance(encoded,str) and len(encoded)<=MAX_BUNDLE, 'Invalid image encoding')
    body=base64.b64decode(encoded,validate=True)
    audit.require(len(body)==BYTE_COUNT==bundle['jpeg_bytes'] and hashlib.sha256(body).hexdigest()==DIGEST==bundle['jpeg_sha256'], 'Reviewed JPEG digest changed')
    audit.require(probe.check_body(body,152,400)=='verified_jpeg', 'Invalid JPEG')
    return body


def build_bundle(metadata, *, fetch, lookup):
    row=lookup(review.GTIN)
    evidence,credit,body=review.prepare_bytes(row,metadata,fetch=fetch,lookup=lookup)
    audit.require(body is not None, 'Single image request failed; do not retry automatically')
    bundle={'status':'reviewed_image_rehearsal','schema_version':1,'candidate':evidence['candidate'],'jpeg_base64':base64.b64encode(body).decode('ascii'),'jpeg_bytes':len(body),'jpeg_sha256':hashlib.sha256(body).hexdigest(),'uploader_credit':credit,'licence_reference':audit.LICENCE,'source_product_url':'https://world.openfoodfacts.org/product/'+review.EXPECTED['off_code'],'modification_notice':NOTICE,'legal_approval':False}
    validate_bundle(bundle)
    return bundle


def encode_bundle(bundle):
    validate_bundle(bundle)
    encoded=json.dumps(bundle,ensure_ascii=True,separators=(',',':'))
    audit.require(len(encoded)<=MAX_BUNDLE,'Bundle too large')
    return encoded


def within_session_deadline(raw, now):
    # No deadline is the existing one-shot mode; launcher strips inherited values.
    if raw is None:
        return True
    if not re.fullmatch(r'[1-9][0-9]{0,19}',raw):
        return False
    return 0 < int(raw)-now <= MAX_SESSION_NS


@router.get(PATH,include_in_schema=False)
def reviewed_image(request: Request):
    if os.environ.get(FLAG)!='1' or any(os.environ.get(k)!='0' for k in (auth.FLAG,'FOOD_PRODUCT_IMAGES_ENABLED','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED','FOOD_MOBILE_ANALYTICS_ENABLED')):
        return auth.reply(503,'reviewed_image_disabled')
    if not auth.allowed(request.client.host if request.client else None,request.scope.get('headers',()),os.environ.get(auth.HOST_ENV),os.environ.get(auth.TOKEN_ENV)):
        return auth.reply(403,'reviewed_image_forbidden')
    if not within_session_deadline(os.environ.get(DEADLINE_ENV),time.monotonic_ns()):
        return auth.reply(503,'reviewed_image_session_expired')
    try:
        raw=os.environ.get(BUNDLE_ENV,'')
        audit.require(0<len(raw)<=MAX_BUNDLE,'Missing bundle')
        bundle=json.loads(raw)
        validate_bundle(bundle)
    except (ValueError,TypeError,KeyError,RuntimeError):
        return auth.reply(503,'reviewed_image_unavailable')
    if not within_session_deadline(os.environ.get(DEADLINE_ENV),time.monotonic_ns()):
        return auth.reply(503,'reviewed_image_session_expired')
    return JSONResponse(bundle,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
