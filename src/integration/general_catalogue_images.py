"""Opt-in private demo: on-demand attributed images, never bulk download."""
import base64
import hashlib
import json
import os
import re
import subprocess
import time
from collections import OrderedDict
from threading import Lock
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from . import catalogue_demo_images as demo, image_attribution_audit as audit
from . import image_eligibility as eligibility, image_transport as transport
from . import image_https_fixture as auth, image_reviewed_https as reviewed
from . import prepare_p25d2_image_probe as probe

FLAG='FOOD_GENERAL_CATALOGUE_IMAGES_ENABLED'
HOST='FOOD_GENERAL_CATALOGUE_IMAGES_HOST'
DEADLINE='FOOD_GENERAL_CATALOGUE_IMAGES_DEADLINE_NS'
MAX_SECONDS=1800
MAX_ATTEMPTS=12
MAX_BYTES=256*1024
MAX_RESPONSE=384*1024
MAX_ENTRIES=8
router=APIRouter()


def metadata(row):
    # Fixed trusted host, code from verified catalogue; no redirects, proxy or retries.
    code=row['off_code']
    audit.require(re.fullmatch(r'[0-9]{13}',code) is not None,'Invalid source code')
    result=subprocess.run(['/usr/bin/curl','-q','--fail','--silent','--show-error','--proto','=https','--connect-timeout','5','--max-time','20','--max-filesize',str(audit.MAX_JSON),'--retry','0','--noproxy','*','--user-agent',probe.UA,'--header','Accept: application/json','--write-out','\n%{http_code}','https://world.openfoodfacts.org/api/v2/product/'+code+'.json?fields=code,images'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=22,env={'PATH':os.defpath},check=False)
    body,sep,status=result.stdout.rpartition(b'\n')
    audit.require(result.returncode==0 and sep and status==b'200' and 0<len(body)<=audit.MAX_JSON,'Source metadata unavailable')
    return json.loads(body,object_pairs_hook=audit.unique)


class Store:
    def __init__(self):
        self.lock=Lock(); self.cache=OrderedDict(); self.attempts=0
        self.blocked=False; self.next_fetch=0.; self.failed=set()

    def get(self,record,gtin,*,lookup,meta,fetch,clock=time.monotonic,sleep=time.sleep):
        if not self.lock.acquire(blocking=False):return 429,'catalogue_image_busy',None
        try:
            try:
                row=eligibility.identity(gtin,lookup(gtin))
                audit.require(row['record_id']==record,'Record mismatch')
            except (ValueError,KeyError,TypeError,RuntimeError):return 404,'catalogue_image_not_available',None
            key=(record,gtin)
            saved=self.cache.get(key)
            if saved is not None:
                if saved[0]==row:
                    self.cache.move_to_end(key);return 200,'ok',saved[1]
                del self.cache[key]
            if self.blocked or self.attempts>=MAX_ATTEMPTS:return 503,'catalogue_image_session_limit',None
            if key in self.failed:return 404,'catalogue_image_not_available',None
            if clock()<self.next_fetch:return 429,'catalogue_image_busy',None
            self.attempts+=1
            # Any metadata transport or JSON failure blocks further misses for this session.
            # Conservative: no need to parse Retry-After or risk retrying in this process.
            try:doc=meta(row)
            except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.SubprocessError,RecursionError):
                self.blocked=True;return 503,'catalogue_image_upstream_unavailable',None
            try:
                audit.verify(row,doc)
                audit.require(eligibility.identity(gtin,lookup(gtin))==row,'Candidate changed')
                sleep(2)
                result=fetch(row.copy())
                if result.status!='verified_jpeg':
                    if result.status!='not_found': self.blocked=True
                    raise ValueError('Image unavailable')
                body=result.body
                audit.require(isinstance(body,bytes) and 0<len(body)<=MAX_BYTES,'Image exceeds demo size limit')
                audit.require(probe.check_body(body,row['width_400'],row['height_400'])=='verified_jpeg','Invalid JPEG')
                audit.require(eligibility.identity(gtin,lookup(gtin))==row,'Candidate changed')
                bundle=dict(status='catalogue_image',schema_version=1,candidate=audit.summary(row),jpeg_base64=base64.b64encode(body).decode('ascii'),jpeg_bytes=len(body),jpeg_sha256=hashlib.sha256(body).hexdigest(),uploader_credit=doc['product']['images'][str(row['image_id'])]['uploader'],licence_reference=audit.LICENCE,source_product_url='https://world.openfoodfacts.org/product/'+row['off_code'],modification_notice=reviewed.NOTICE,legal_approval=False)
                audit.require(len(json.dumps(bundle,ensure_ascii=True).encode())<=MAX_RESPONSE,'Oversize bundle')
            except (ValueError,KeyError,TypeError,RuntimeError,RecursionError):
                self.failed.add(key);return 404,'catalogue_image_not_available',None
            finally:self.next_fetch=clock()+2
            self.cache[key]=(row,bundle)
            while len(self.cache)>MAX_ENTRIES:self.cache.popitem(last=False)
            return 200,'ok',bundle
        finally:self.lock.release()

STORE=Store()


def enabled(request):
    flags=(demo.FLAG,auth.FLAG,reviewed.FLAG,'FOOD_PRODUCT_IMAGES_ENABLED','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED','FOOD_MOBILE_ANALYTICS_ENABLED')
    if os.environ.get(FLAG)!='1' or any(os.environ.get(k)!='0' for k in flags):return 503,'catalogue_images_disabled'
    if not demo.allowed(request.client.host if request.client else None,request.scope.get('headers',()),os.environ.get(HOST)):return 403,'catalogue_images_forbidden'
    if not demo.alive(os.environ.get(DEADLINE),time.monotonic_ns()):return 503,'catalogue_images_expired'
    return 200,'ok'

@router.get('/images/general/status',include_in_schema=False)
def status(request:Request):
    code,msg=enabled(request)
    return auth.reply(code,'general_catalogue_images_ready' if code==200 else msg)

@router.get('/images/general/{gtin}/{record}',include_in_schema=False)
def image(gtin:str,record:int,request:Request):
    code,msg=enabled(request)
    if code!=200:return auth.reply(code,msg)
    if not re.fullmatch(r'0[0-9]{13}',gtin) or not 0<record<=9223372036854775807:return auth.reply(404,'catalogue_image_not_available')
    try:code,msg,bundle=STORE.get(record,gtin,lookup=audit.candidate_for,meta=metadata,fetch=transport.bounded_fetch)
    except Exception:return auth.reply(503,'catalogue_image_unavailable')
    if enabled(request)[0]!=200:return auth.reply(503,'catalogue_images_expired')
    if code!=200:return auth.reply(code,msg)
    return JSONResponse(bundle,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
