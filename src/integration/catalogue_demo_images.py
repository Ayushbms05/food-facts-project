"""Two reviewed images for explicitly enabled private college demo; no upstream requests in HTTP route."""
import base64
import hashlib
import json
import os
import re
import subprocess
import time
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from . import image_attribution_audit as audit, image_eligibility as eligibility, image_transport as transport
from . import image_https_fixture as auth, image_reviewed_https as reviewed, prepare_p25d2_image_probe as probe

FLAG='FOOD_DEMO_CATALOGUE_IMAGES_ENABLED'
HOST='FOOD_DEMO_CATALOGUE_IMAGES_HOST'
DEADLINE='FOOD_DEMO_CATALOGUE_IMAGES_DEADLINE_NS'
PREFIX='FOOD_DEMO_CATALOGUE_IMAGE_'
MAX_SECONDS=1800
MAX_RESPONSE=65536
# Only photographs actually reviewed in the project. No arbitrary upstream URLs.
SPECS={
 '05607047021262': (27,'front_pt',7,29,152,400,14785,'3940f110739738d8b419c48457f56b118acc9c9c3639ee71895efe6ed73b82c0'),
 '05000169015285': (43,'front_en',1,3,300,400,23854,'986f76ec98df51ec004ca0405a4264a6a807f5d43bf645f3cf71d8c57038bfec'),
}
router=APIRouter()

def expected(gtin):
    record,key,img,rev,w,h,size,digest=SPECS[gtin]
    code=gtin[1:]
    return dict(record_id=record,gtin14=gtin,off_code=code,image_key=key,image_id=img,revision=rev,width_400=w,height_400=h,candidate_url=audit.url(code,key,rev))

def validate(gtin,b):
    candidate=expected(gtin); size,digest=SPECS[gtin][-2:]
    audit.require(isinstance(b,dict) and set(b)=={'status','schema_version','candidate','jpeg_base64','jpeg_bytes','jpeg_sha256','uploader_credit','licence_reference','source_product_url','modification_notice','legal_approval'},'Invalid bundle fields')
    audit.require(b['status']=='reviewed_image_rehearsal' and type(b['schema_version']) is int and b['schema_version']==1 and b['legal_approval'] is False,'Invalid bundle scope')
    audit.require(b['candidate']==candidate and b['licence_reference']==audit.LICENCE and b['source_product_url']=='https://world.openfoodfacts.org/product/'+candidate['off_code'] and b['modification_notice']==reviewed.NOTICE,'Invalid identity or attribution')
    credit=b['uploader_credit']; audit.require(isinstance(credit,str) and 0<len(credit)<=256 and credit==credit.strip() and all(c.isprintable() for c in credit),'Invalid credit')
    encoded=b['jpeg_base64']; audit.require(isinstance(encoded,str) and len(encoded)==4*((size+2)//3),'Invalid encoding')
    body=base64.b64decode(encoded,validate=True)
    audit.require(len(body)==size and type(b['jpeg_bytes']) is int and b['jpeg_bytes']==size and b['jpeg_sha256']==digest and hashlib.sha256(body).hexdigest()==digest,'Reviewed digest changed')
    audit.require(probe.check_body(body,candidate['width_400'],candidate['height_400'])=='verified_jpeg','Invalid JPEG')
    return body

def metadata(gtin):
    code=expected(gtin)['off_code']
    # curl is bounded by both total deadline and body size. No redirect or retry.
    result=subprocess.run(['/usr/bin/curl','-q','--fail','--silent','--show-error','--proto','=https','--connect-timeout','5','--max-time','20','--max-filesize',str(audit.MAX_JSON),'--retry','0','--noproxy','*','--user-agent',probe.UA,'--header','Accept: application/json','--write-out','\n%{http_code}','https://world.openfoodfacts.org/api/v2/product/'+code+'.json?fields=code,images'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=22,env={'PATH':os.defpath},check=False)
    body,sep,code=result.stdout.rpartition(b'\n')
    audit.require(result.returncode==0 and sep and code==b'200' and 0<len(body)<=audit.MAX_JSON,'Source metadata unavailable')
    return json.loads(body,object_pairs_hook=audit.unique)

def build(gtin,doc,*,lookup=audit.candidate_for,fetch=transport.bounded_fetch):
    row=eligibility.identity(gtin,lookup(gtin)); audit.require(audit.summary(row)==expected(gtin),'Reviewed candidate changed')
    audit.verify(row,doc)
    audit.require(eligibility.identity(gtin,lookup(gtin))==row,'Candidate changed before fetch')
    result=fetch(row.copy()); audit.require(result.status=='verified_jpeg' and isinstance(result.body,bytes),'Image fetch failed; do not retry automatically')
    audit.require(eligibility.identity(gtin,lookup(gtin))==row,'Candidate changed after fetch')
    body=result.body
    b=dict(status='reviewed_image_rehearsal',schema_version=1,candidate=expected(gtin),jpeg_base64=base64.b64encode(body).decode('ascii'),jpeg_bytes=len(body),jpeg_sha256=hashlib.sha256(body).hexdigest(),uploader_credit=doc['product']['images'][str(row['image_id'])]['uploader'],licence_reference=audit.LICENCE,source_product_url='https://world.openfoodfacts.org/product/'+row['off_code'],modification_notice=reviewed.NOTICE,legal_approval=False)
    validate(gtin,b);return b

def prepare():
    result={}
    for gtin in SPECS:
        doc=metadata(gtin);time.sleep(2)
        bundle=build(gtin,doc)
        raw=json.dumps(bundle,ensure_ascii=True,separators=(',',':'))
        audit.require(len(raw)<=MAX_RESPONSE,'Bundle too large')
        result[PREFIX+gtin]=raw
        time.sleep(2)
    return result

def allowed(peer,headers,host):
    # This is NOT identity authentication. Access relies on the private tailnet ACL
    # and an explicit launcher mode. Loopback processes are trusted in this demo.
    if peer not in ('127.0.0.1','::1') or not auth.HOST_RE.fullmatch(host or ''):return False
    hosts=[v for k,v in headers if k.lower()==b'host']
    return len(hosts)==1 and hosts[0] in (host.encode(),(host+':443').encode())

def alive(raw,now):
    return bool(re.fullmatch(r'[1-9][0-9]{0,19}',raw or '') and 0<int(raw)-now<=MAX_SECONDS*1_000_000_000)

@router.get('/images/catalogue-demo/{gtin}',include_in_schema=False)
def catalogue_demo_image(gtin:str,request:Request):
    if os.environ.get(FLAG)!='1' or any(os.environ.get(k)!='0' for k in (auth.FLAG,reviewed.FLAG,'FOOD_PRODUCT_IMAGES_ENABLED','FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED','FOOD_MOBILE_ANALYTICS_ENABLED')):
        return auth.reply(503,'catalogue_demo_images_disabled')
    if not allowed(request.client.host if request.client else None,request.scope.get('headers',()),os.environ.get(HOST)):
        return auth.reply(403,'catalogue_demo_images_forbidden')
    if not alive(os.environ.get(DEADLINE),time.monotonic_ns()):return auth.reply(503,'catalogue_demo_images_expired')
    if gtin not in SPECS:return auth.reply(404,'catalogue_demo_image_not_reviewed')
    try:
        raw=os.environ.get(PREFIX+gtin,'');audit.require(0<len(raw)<=MAX_RESPONSE,'Missing bundle')
        b=json.loads(raw,object_pairs_hook=audit.unique);validate(gtin,b)
    except (ValueError,KeyError,TypeError,RuntimeError,RecursionError):return auth.reply(503,'catalogue_demo_image_unavailable')
    if not alive(os.environ.get(DEADLINE),time.monotonic_ns()):return auth.reply(503,'catalogue_demo_images_expired')
    return JSONResponse(b,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
