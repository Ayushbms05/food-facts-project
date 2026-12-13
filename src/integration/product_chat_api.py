"""Bounded, read-only product Q&A for the explicitly enabled private demo."""
import json
import math
import os
import re
import subprocess
import sys
import time
from threading import Lock
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from . import product_chat_routing as routing

FLAG = 'FOOD_PRODUCT_CHAT_ENABLED'
MAX_BODY = 4096
MAX_TURNS = 30
MAX_ANSWER = 12000
router = APIRouter()
LOCK = Lock()
turns = 0

def reply(code, status, **fields):
    return JSONResponse(dict(status=status, **fields), status_code=code,
                        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

def gate(request):
    # Same private host/deadline and disabled-analytics checks as general images.
    from . import general_catalogue_images as general
    if os.environ.get(FLAG) != '1': return 503
    return general.enabled(request)[0]

def gtin_ok(s):
    return (type(s) is str and re.fullmatch(r'[0-9]{14}',s) is not None and any(c!='0' for c in s)
            and (sum(int(c)*(3 if i%2==0 else 1) for i,c in enumerate(reversed(s[:-1])))+int(s[-1]))%10==0)

def parse(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BODY: raise ValueError('Invalid body')
    obj=json.loads(raw,object_pairs_hook=routing.unique)
    if type(obj) is not dict or set(obj) not in ({'first','second','question'},{'first','second','question','nutrient_context'}): raise ValueError('Invalid request')
    ids=[]
    for key in ('first','second'):
        value=obj[key]
        if type(value) is not dict or set(value)!={'record_id','gtin14'}: raise ValueError('Invalid identity')
        n,s=value['record_id'],value['gtin14']
        if type(n) is not int or not 0<n<=9223372036854775807 or not gtin_ok(s): raise ValueError('Invalid identity')
        ids.append((n,s))
    if ids[0][0]==ids[1][0] or ids[0][1]==ids[1][1]: raise ValueError('Duplicate identity')
    q=obj['question']
    if type(q) is not str or not 0<len(q.strip())<=256 or len(q)>256 or any(ord(c)<32 for c in q): raise ValueError('Invalid question')
    previous=obj.get('nutrient_context')
    if 'nutrient_context' in obj and (type(previous) is not str or previous not in routing.CONTEXTS): raise ValueError('Invalid context')
    return ids,q.strip(),previous

def field(v, limit=1024):
    if not isinstance(v,str) or not v.strip(): return None
    # Bound display only, visibly mark truncation. No inference from absence.
    v=''.join(c if ord(c)>=32 or c=='\n' else ' ' for c in v).strip()
    return v if len(v)<=limit else v[:limit-len('… [source text shortened]')]+'… [source text shortened]'

def tags(raw):
    if raw is None: return None
    try:
        if not isinstance(raw,str) or len(raw)>262144: return 'Source field unavailable'
        items=json.loads(raw,object_pairs_hook=routing.unique)
        if not isinstance(items,list) or len(items)>512 or not all(isinstance(v,str) and v.strip() and len(v)<=512 for v in items): return 'Source field unavailable'
        return field(', '.join(items)) if items else 'No entries recorded'
    except (ValueError,RecursionError): return 'Source field unavailable'

def tag_items(raw):
    if not isinstance(raw,str) or len(raw)>262144: return []
    try:
        items=json.loads(raw,object_pairs_hook=routing.unique)
        if isinstance(items,list) and len(items)<=512 and all(isinstance(v,str) and v.strip() and len(v)<=512 for v in items): return items
    except (ValueError,RecursionError): pass
    return []

def nutrient_data(raw):
    if raw is None: return None
    if not isinstance(raw,str) or len(raw)>262144: return 'invalid'
    try:
        items=json.loads(raw,object_pairs_hook=routing.unique)
        if not isinstance(items,list) or len(items)>256: return 'invalid'
        result=[]
        def scalar(v):
            if type(v) is str:
                return v if len(v)<=128 and re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',v) and math.isfinite(float(v)) else None
            if type(v) in (int,float) and len(str(v))<=128 and math.isfinite(v): return str(v)
            return None
        for n in items:
            if not isinstance(n,dict) or not isinstance(n.get('name'),str) or not 0<len(n['name'])<=256: return 'invalid'
            unit=n.get('unit')
            unit=unit if isinstance(unit,str) and 0<len(unit)<=128 and all(ord(c)>=32 for c in unit) else None
            result.append({'name':n['name'],'unit':unit,'100g':scalar(n.get('100g')),'serving':scalar(n.get('serving'))})
        return result
    except (ValueError,OverflowError,RecursionError): return 'invalid'


def context(result, identity):
    record,gtin=identity
    if not isinstance(result,dict) or result.get('status')!='found' or result.get('gtin14')!=gtin or type(result.get('matching_rows')) is not int or result['matching_rows']!=1: raise ValueError('Unverified record')
    p=result.get('product')
    if not isinstance(p,dict) or type(p.get('record_id')) is not int or p['record_id']!=record or p.get('gtin14')!=gtin or 'obsolete' not in p or (p['obsolete'] is not False and p['obsolete'] is not None): raise ValueError('Unverified product')
    nova=p.get('recorded_nova')
    if nova is not None and (type(nova) is not int or nova not in (1,2,3,4)): raise ValueError('Invalid classification')
    return {'name':field(p.get('product_name'),256), 'gtin14':gtin,
            'ingredients':field(p.get('ingredients_en')) or field(p.get('ingredients_raw')),
            'ingredients_en':field(p.get('ingredients_en')), 'ingredients_raw':field(p.get('ingredients_raw')),
            'allergen_items':tag_items(p.get('allergen_tags_json')),
            'nova':str(nova) if nova is not None else None,
            'allergens':tags(p.get('allergen_tags_json')),'traces':tags(p.get('trace_tags_json')),'additives':tags(p.get('additive_tags_json')),
            'nutrients':nutrient_data(p.get('nutrients_json')), 'quantity':field(p.get('quantity')),'serving':field(p.get('serving_size')),'basis':field(p.get('nutrition_data_per'))}

def retrieve(request, identities):
    from .catalogue_lookup import lookup
    # DB connections released before model inference. No mobile analytics hook.
    with request.app.state.pool.connection() as conn:
        return [context(jsonable_encoder(lookup(conn,gtin)),(record,gtin)) for record,gtin in identities]

def classify(question):
    # Hard parent-side deadline; prompt via stdin, no shell, no proxy or network except fixed loopback.
    r=subprocess.run([sys.executable,'-m','src.integration.product_chat_routing'],input=question.encode('utf-8'),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=22,check=False,env={'PATH':os.defpath})
    if r.returncode or len(r.stdout)>64: raise RuntimeError('Local routing unavailable')
    topic=r.stdout.decode('ascii').strip()
    if topic not in routing.TOPICS: raise ValueError('Unexpected topic')
    return topic

def answer(topic, products, ingredient=None):
    text = routing.render_presence(ingredient,*products) if ingredient else routing.render(topic,*products)
    if topic!='unknown' or ingredient:
        text += '\n\nSource: recorded local catalogue.'
    if len(text)>MAX_ANSWER: raise ValueError('Answer too long')
    return text

def process(request, ids, question, previous=None):
    global turns
    if not LOCK.acquire(blocking=False): return reply(429,'chat_busy')
    try:
        if gate(request)!=200: return reply(503,'chat_unavailable')
        if turns>=MAX_TURNS: return reply(429,'chat_session_limit')
        try: products=retrieve(request,ids)
        except ValueError: return reply(409,'chat_identity_unverified')
        except Exception: return reply(503,'chat_catalogue_unavailable')
        turns+=1
        try:
            selection=routing.nutrient_query(question,previous)
            if selection:
                text=routing.render_nutrient(selection,products)+'\n\nSource: recorded local catalogue.'
            else:
                ingredient=routing.ingredient_query(question)
                topic='ingredients' if ingredient else 'unknown' if routing.unhandled_nutrient(question) else classify(question)
                text=answer(topic,products,ingredient)
            if len(text)>MAX_ANSWER: raise ValueError('Answer too long')
        except Exception: return reply(503,'chat_model_unavailable')
        if gate(request)!=200: return reply(503,'chat_unavailable')
        return reply(200,'answered',schema_version=1,first={'record_id':ids[0][0],'gtin14':ids[0][1]},second={'record_id':ids[1][0],'gtin14':ids[1][1]},answer=text,nutrient_context=selection[0] if selection else None)
    finally: LOCK.release()

@router.get('/chat/products/status',include_in_schema=False)
def status(request:Request):
    code=gate(request)
    return reply(code,'product_chat_ready' if code==200 else 'chat_unavailable')

@router.post('/chat/products',include_in_schema=False)
async def chat(request:Request):
    code=gate(request)
    if code!=200: return reply(code,'chat_unavailable')
    if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json': return reply(415,'invalid_request')
    try:
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>MAX_BODY: return reply(413,'invalid_request')
            body.extend(chunk)
        ids,q,previous=parse(bytes(body))
    except (ValueError,TypeError,RecursionError,UnicodeError): return reply(400,'invalid_request')
    return await run_in_threadpool(process,request,ids,q,previous)
