"""P2.5d.2: bounded, opt-in public catalogue image reachability audit.
No user inputs, image retention, DB access, or application traffic.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.request
from src.integration import prepare_p25d1_image_candidates as d1

ROOT = d1.ROOT
C1 = ROOT / 'data/backend/p25c1_category_index'
OUT = ROOT / 'data/backend/p25d2_image_probe'
WORK = OUT.with_name(OUT.name + '.inprogress')
LIMIT = 8
MAX_BYTES = 2 * 1024 * 1024
UA = 'IngrediScope/0.1 (https://github.com/Ayushbms05/food-facts-project; academic image audit)'
GROUPS = ['en:milk-and-dairy-products', 'en:cereals-and-potatoes', 'en:fruits-and-vegetables']
STATUS = {'no_front_reference':1205457, 'candidate':3329583, 'unsupported_source_code':157938, 'unsupported_front_reference':26}
D1_HASH = 'f6c1b82d3a859299b4e85cdcf9b24bee5216f16d8e337e43df0452b077632d14'


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def guard():
    require(Path.cwd().resolve() == ROOT, 'Run from repository root')
    require(d1.git('rev-parse','HEAD') == '912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5' and d1.git('branch','--show-current') == 'feature/phase2-extended-product-info', 'Unexpected baseline/branch')
    for name, digest in {**d1.HASHES, 'src/integration/prepare_p25d1_image_candidates.py':D1_HASH}.items():
        p = ROOT / name
        require(p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest() == digest, 'Upstream source mismatch: '+name)
    for base, child in [(d1.OUT,'candidates'),(C1,'memberships'),(d1.B2,'mapping')]:
        require(base.is_dir() and not base.is_symlink() and not (base/child).is_symlink() and (base/child/'_SUCCESS').is_file(), 'Incomplete input: '+str(base))
    r = json.loads((d1.OUT/'report.json').read_text())
    require(r.get('experiment')=='P2.5d.1' and r.get('status_counts')==STATUS and r.get('candidate_records')==3329583 and r.get('readback_digest_mismatches')==0,'Image candidate report mismatch')
    r = json.loads((C1/'report.json').read_text())
    require(r.get('experiment')=='P2.5c.1' and r.get('readback_digest_mismatches')==0 and r['metrics']['membership_rows']==13735521,'Category report mismatch')
    r = json.loads((d1.B2/'report.json').read_text())
    require(r.get('experiment')=='P2.5b.2' and r.get('mapping')=={'rows':4693004,'keys':4693004,'ids':4693004,'invalid':0} and r.get('readback_digest_mismatches')==0 and r.get('singleton_digest_mismatches')==0,'Mapping report mismatch')
    for p in (OUT,WORK):
        require(not p.exists() and not p.is_symlink(),'Existing output: inspect before running again')
        require(subprocess.run(['git','check-ignore','-q',str(p.relative_to(ROOT))]).returncode==0,'Output must be Git ignored')
    print('PASS: exact upstream sources, verified reports and isolated output guards',flush=True)


def validate(row):
    require(type(row['record_id']) is int and row['record_id'] > 0,'Invalid record ID')
    code=row['off_code']
    require(isinstance(code,str) and row['gtin14']=='0'+code,'Invalid source identity')
    require(isinstance(row['serving_projection_sha256'],str) and re.fullmatch(r'[a-f0-9]{64}',row['serving_projection_sha256']) is not None,'Invalid fingerprint')
    expected=d1.url(code,row['image_key'],row['revision'])
    require(expected is not None and row['candidate_url']==expected,'URL is not exact documented OFF URL')
    for k in ('height_400','width_400'):
        require(type(row[k]) is int and 1<=row[k]<=400,'Invalid metadata dimensions')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_body(body, width, height):
    from PIL import Image
    if len(body)>MAX_BYTES:
        return 'oversize'
    try:
        with Image.open(io.BytesIO(body)) as img:
            if img.format!='JPEG': return 'not_jpeg'
            if img.size!=(width,height): return 'dimension_mismatch'
            img.verify()
        with Image.open(io.BytesIO(body)) as img:
            img.load()
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        return 'invalid_jpeg'
    return 'verified_jpeg'


def probe(row, opener):
    validate(row)
    req=urllib.request.Request(row['candidate_url'],headers={'User-Agent':UA,'Accept':'image/jpeg','Accept-Encoding':'identity'},method='GET')
    started=time.monotonic()
    status=None
    try:
        with opener.open(req,timeout=10) as resp:
            status=resp.status
            if status!=200 or resp.geturl()!=row['candidate_url']:
                result='unexpected_response'
            elif resp.headers.get_content_type()!='image/jpeg':
                result='wrong_content_type'
            elif resp.headers.get('Content-Encoding','identity').lower()!='identity':
                result='unsupported_encoding'
            else:
                size=resp.headers.get('Content-Length')
                if size is not None and (not size.isdecimal() or int(size)>MAX_BYTES):
                    result='oversize_or_invalid_length'
                else:
                    body=resp.read(MAX_BYTES+1)
                    if size is not None and len(body)!=int(size):
                        result='length_mismatch'
                    else:
                        result=check_body(body,row['width_400'],row['height_400'])
    except urllib.error.HTTPError as exc:
        status=exc.code
        exc.close()
        result='http_'+str(status)
    except (urllib.error.URLError, OSError, TimeoutError):
        result='network_error'
    return {'record_id':row['record_id'],'status':result,'http_status':status,'elapsed_ms':round((time.monotonic()-started)*1000,1)}


def stop(result):
    return result['http_status'] in (401,403,429,503) or result['status']=='network_error'


def self_test():
    from PIL import Image
    from email.message import Message
    d1.self_test()
    code='3168930010883'
    row={'record_id':1,'gtin14':'0'+code,'off_code':code,'serving_projection_sha256':'a'*64,'image_key':'front_fr','revision':4,'width_400':20,'height_400':30,'candidate_url':d1.url(code,'front_fr',4)}
    validate(row)
    for changed in ({'candidate_url':'https://example.org/a.jpg'},{'gtin14':'9'+code},{'revision':5},{'height_400':401}):
        try: validate({**row,**changed})
        except RuntimeError: pass
        else: raise AssertionError('Unsafe row accepted')
    buf=io.BytesIO(); Image.new('RGB',(20,30)).save(buf,format='JPEG'); jpeg=buf.getvalue()
    require(check_body(jpeg,20,30)=='verified_jpeg','JPEG fixture failed')
    require(check_body(jpeg,30,20)=='dimension_mismatch','Dimension fixture failed')
    require(check_body(b'not JPEG',20,30)=='invalid_jpeg','Corrupt fixture failed')
    require(check_body(b'x'*(MAX_BYTES+1),20,30)=='oversize','Size fixture failed')
    class Response(io.BytesIO):
        status=200
        def __init__(self,content,ctype):
            super().__init__(content); self.headers=Message(); self.headers['Content-Type']=ctype; self.headers['Content-Length']=str(len(content))
        def geturl(self): return row['candidate_url']
    class Fake:
        def __init__(self,ctype): self.ctype=ctype
        def open(self,req,timeout):
            require(req.full_url==row['candidate_url'] and req.get_method()=='GET','Bad request fixture')
            return Response(jpeg,self.ctype)
    require(probe(row,Fake('image/jpeg'))['status']=='verified_jpeg','Mock HTTP fixture failed')
    require(probe(row,Fake('text/html'))['status']=='wrong_content_type','Content type fixture failed')
    class Limited:
        def open(self,req,timeout): raise urllib.error.HTTPError(req.full_url,429,'limited',{},None)
    require(stop(probe(row,Limited())),'Rate limit stop fixture failed')
    require(not stop({'http_status':404,'status':'http_404'}),'404 must not stop sample')
    print('PASS: strict URLs, JPEG decoding, dimensions, size, content type and rate-limit fixtures',flush=True)


def select_sample():
    from pyspark.sql import SparkSession, functions as F
    spark=(SparkSession.builder.appName('P2.5d.2 deterministic sample').master('local[2]').config('spark.driver.memory','2g').config('spark.ui.enabled','false').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    try:
        members=spark.read.parquet(str(C1/'memberships')).filter((F.col('namespace')=='off_food_group') & F.col('category_value').isin(GROUPS)).select('record_id').distinct()
        candidates=spark.read.parquet(str(d1.OUT/'candidates'))
        sample=(candidates.join(members,'record_id','left_semi').orderBy(F.sha2(F.concat(F.lit('p25d2-v1:'),F.col('gtin14')),256),'record_id').limit(LIMIT))
        rows=[r.asDict() for r in sample.collect()]
        require(len(rows)==LIMIT and len({r['record_id'] for r in rows})==LIMIT and len({r['candidate_url'] for r in rows})==LIMIT,'Sample cardinality mismatch')
        for row in rows: validate(row)
        keys=['record_id',*d1.KEYS]
        mapping=spark.read.parquet(str(d1.B2/'mapping')).select(*keys)
        small=spark.createDataFrame([tuple(r[k] for k in keys) for r in rows],schema='record_id long, gtin14 string, off_code string, serving_projection_sha256 string')
        require(small.join(mapping,keys,'inner').count()==LIMIT and small.join(mapping,keys,'left_anti').count()==0,'Sample mapping mismatch')
        return rows
    finally:
        spark.stop()


def live():
    guard(); self_test()
    print('STAGE 1: select eight fixed catalogue candidates and validate staged identity',flush=True)
    rows=select_sample()
    WORK.mkdir(exist_ok=False)
    # No proxy configuration, redirects, cookies, credentials or custom TLS exceptions.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    print('STAGE 2: bounded sequential requests to OFF image host',flush=True)
    results=[]
    for i,row in enumerate(rows):
        if i: time.sleep(2)
        r=probe(row,opener); results.append(r)
        print(f"Probe {i+1}/{LIMIT}: {r['status']} (HTTP {r['http_status']})",flush=True)
        if stop(r): break
    report={'experiment':'P2.5d.2','utc':datetime.now(timezone.utc).isoformat(),'planned':LIMIT,'attempted':len(results),'unattempted':LIMIT-len(results),'status_counts':dict(Counter(r['status'] for r in results)),'stopped_early':len(results)<LIMIT,'results':results,'limitations':['Small deterministic sample, not a catalogue-wide availability estimate.','JPEG and dimensions checked; no semantic image review or live obsolete/identity revalidation.','No retained image bytes, database writes, user traffic or research telemetry.','External host receives ordinary request metadata; no user identifiers or app activity sent.','Serving requires separate attribution, privacy, caching and live identity checks.']}
    (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    require(json.loads((WORK/'report.json').read_text())==report,'Report readback mismatch')
    require(not OUT.exists() and not OUT.is_symlink(),'Output appeared during run')
    WORK.rename(OUT)
    print(json.dumps(report,indent=2),flush=True)
    print('SUCCESS: bounded probe report published; inspect outcomes before serving',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    modes=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--self-test','--live'): modes.add_argument(flag,action='store_true')
    a=ap.parse_args()
    if a.self_test: self_test()
    elif a.check: guard(); from PIL import Image; print('PASS: Pillow available; no network calls')
    else: live()


if __name__=='__main__': main()
