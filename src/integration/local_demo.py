"""I11.1: local-only startup shortcuts for the existing Food Facts prototype."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / '.venv-integration/bin/python'
SPARK = ROOT / '.venv/bin/python'
DASHBOARD = ROOT / '.venv-dashboard/bin/python'
COMPOSE = [('infra/compose.yaml', 'postgres'), ('infra/compose.kafka.yaml', 'kafka')]
SECRETS = ['infra/.env', 'infra/.env.api', 'infra/.env.analytics', 'infra/.env.analytics-writer']
BASE = 'http://127.0.0.1:8000'
OPENER = build_opener(ProxyHandler({}))


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], cwd=ROOT, check=True, **kwargs)


def foreground(*args, env=None):
    os.chdir(ROOT)
    os.execve(str(args[0]), [str(a) for a in args], env if env is not None else os.environ.copy())


def spark_env():
    java = run('/usr/libexec/java_home', '-v', '17', capture_output=True, text=True).stdout.strip()
    require(bool(java), 'Java 17 path unavailable')
    version = run(Path(java)/'bin/java', '-version', capture_output=True, text=True).stderr
    require('version "17.' in version, 'Selected Java is not version 17')
    return dict(os.environ, JAVA_HOME=java, PATH=java+'/bin:'+os.environ.get('PATH',''),
                SPARK_LOCAL_IP='127.0.0.1', PYSPARK_PYTHON=str(SPARK))


def infra():
    for compose, service in COMPOSE:
        # Start existing containers only. Never create, recreate or delete them.
        ids = run('docker','compose','-f',compose,'ps','-aq',service,capture_output=True,text=True).stdout.split()
        require(len(ids)==1, f'Expected one existing {service} container; inspect existing setup first')
        run('docker','compose','-f',compose,'start','--wait','--wait-timeout','180',service)
        status = run('docker','inspect','--format','{{.State.Health.Status}}',ids[0],capture_output=True,text=True).stdout.strip()
        require(status=='healthy', f'{service} is not healthy')
        print('PASS:', service, 'healthy', flush=True)


def check():
    for p in (INTEGRATION, SPARK, DASHBOARD):
        require(p.is_file() and os.access(p, os.X_OK), f'Missing environment: {p.relative_to(ROOT)}')
    for path in SECRETS:
        require((ROOT/path).is_file(), f'Missing local credential file: {path}; do not recreate blindly')
        run('git','check-ignore','-q',path)
        require(not run('git','ls-files','--',path,capture_output=True,text=True).stdout.strip(), f'Tracked credential: {path}')
    print('PASS: three Python environments and ignored credential paths',flush=True)
    spark_env()
    print('PASS: Java 17 selected',flush=True)
    run(SPARK,'-c','import pyspark; print("PASS: Spark import", pyspark.__version__)')
    run(DASHBOARD,'-c','import streamlit, psycopg; print("PASS: dashboard imports", streamlit.__version__)')
    run(INTEGRATION,'-c','import fastapi, uvicorn, psycopg, torch, transformers; print("PASS: backend imports")')
    for compose, service in COMPOSE:
        ids = run('docker','compose','-f',compose,'ps','-q',service,capture_output=True,text=True).stdout.split()
        require(len(ids)==1, f'{service} not running')
        status = run('docker','inspect','--format','{{.State.Health.Status}}',ids[0],capture_output=True,text=True).stdout.strip()
        require(status=='healthy', f'{service} not healthy')
        print('PASS:',service,'healthy',flush=True)
    from confluent_kafka.admin import AdminClient
    md=AdminClient({'bootstrap.servers':'127.0.0.1:9092','socket.timeout.ms':5000}).list_topics(timeout=10)
    require(len(md.brokers)==1 and all((b.host,b.port)==('127.0.0.1',9092) for b in md.brokers.values()), 'Unexpected Kafka advertised listener')
    print('PASS: native Kafka metadata',flush=True)
    for module in ('src.integration.api_db_access','src.streaming.analytics_db_access','src.streaming.analytics_db_writer'):
        run(INTEGRATION,'-m',module,'--verify-only')
    print('SUCCESS: local infrastructure and restricted-role preflight verified.',flush=True)


def fetch(path, body=None):
    data=None if body is None else json.dumps(body).encode('utf-8')
    req=Request(BASE+path, data=data, headers={'Content-Type':'application/json'} if data is not None else {})
    try:
        with OPENER.open(req, timeout=30) as res:
            return res.status, json.load(res)
    except HTTPError as e:
        with e:
            return e.code, json.load(e)


def smoke(get=fetch):
    def case(name,path,code,status,body=None,extra=lambda x:True):
        http,obj=get(path,body)
        require(http==code and isinstance(obj,dict) and obj.get('status')==status and extra(obj), f'{name}: unexpected HTTP/status/content')
        print('PASS:',name,'HTTP',http,status,flush=True)
    http,obj=get('/openapi.json',None)
    require(http==200 and obj['info']['version']=='0.3.0' and all(p in obj['paths'] for p in ('/health','/products/{barcode}','/predict')), 'Unexpected API version or routes')
    print('PASS: serving API 0.3.0',flush=True)
    case('database health','/health',200,'ok')
    case('known barcode','/products/00000105000011',200,'found',extra=lambda o:o.get('gtin14')=='00000105000011' and o.get('product',{}).get('recorded_nova')==1)
    case('absent barcode','/products/99999999990017',404,'not_found',extra=lambda o:'product' not in o)
    case('ambiguous barcode','/products/00059527070430',409,'ambiguous',extra=lambda o:'product' not in o)
    case('invalid barcode','/products/abc123',400,'invalid_barcode',extra=lambda o:'product' not in o)
    case('manual milk prediction','/predict',200,'predicted',{'ingredient_text':'Milk','source':'manual','reviewed':False},lambda o:o.get('predicted_nova')==1 and o.get('prediction_mode')=='original' and 'recorded_nova' not in o)
    case('unreviewed OCR','/predict',400,'invalid_ingredients',{'ingredient_text':'Milk','source':'ocr','reviewed':False},lambda o:'predicted_nova' not in o and 'class_probabilities' not in o)
    print('SUCCESS: serving API smoke checks verified (not a model accuracy test).',flush=True)


def self_test():
    print('OFFLINE MOCK TEST: no services contacted.',flush=True)
    replies={
      '/openapi.json':(200,{'info':{'version':'0.3.0'},'paths':{p:{} for p in ('/health','/products/{barcode}','/predict')}}),
      '/health':(200,{'status':'ok'}),
      '/products/00000105000011':(200,{'status':'found','gtin14':'00000105000011','product':{'recorded_nova':1}}),
      '/products/99999999990017':(404,{'status':'not_found'}),
      '/products/00059527070430':(409,{'status':'ambiguous'}),
      '/products/abc123':(400,{'status':'invalid_barcode'}),
    }
    def mock(path,body):
        if path!='/predict':return replies[path]
        if body['source']=='manual':return 200,{'status':'predicted','predicted_nova':1,'prediction_mode':'original'}
        return 400,{'status':'invalid_ingredients'}
    smoke(mock)
    for path,bad in [('/health',(503,{'status':'database_unavailable'})),('/products/00000105000011',(200,{'status':'found'})),('/openapi.json',(200,{'info':{'version':'0.0.0'}}))]:
        original=replies[path]; replies[path]=bad
        try:smoke(mock)
        except RuntimeError:pass
        else:raise RuntimeError('Negative smoke check accepted '+path)
        finally:replies[path]=original
    def bad_prediction(path,body):
        if path=='/predict' and body['source']=='ocr':return 400,{'status':'invalid_ingredients','predicted_nova':1}
        return mock(path,body)
    try:smoke(bad_prediction)
    except RuntimeError:pass
    else:raise RuntimeError('Withheld prediction accepted')
    with patch.object(sys,'argv',['local_demo','api']), patch(__name__+'.foreground') as launch:
        main()
        launch.assert_called_once_with(INTEGRATION,'-m','uvicorn','src.integration.food_api:app','--host','127.0.0.1','--port','8000')
    with patch.object(sys,'argv',['local_demo','dashboard']), patch(__name__+'.foreground') as launch:
        main()
        launch.assert_called_once_with(DASHBOARD,'-m','streamlit','run','src/streaming/analytics_dashboard.py','--server.address','127.0.0.1','--server.port','8501')
    with patch.object(sys,'argv',['local_demo','stream-demo']), patch(__name__+'.foreground') as launch, patch(__name__+'.spark_env',return_value={'JAVA_HOME':'mock'}) as java:
        main()
        java.assert_called_once_with()
        launch.assert_called_once_with(SPARK,'-m','src.streaming.streaming_worker','--demo',env={'JAVA_HOME':'mock'})
    print('PASS: mocked smoke contract, four negative checks and three launch commands; no live services contacted.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=('self-test','infra','check','api','smoke','dashboard','stream-demo'))
    a=p.parse_args()
    if a.command=='self-test':self_test()
    elif a.command=='infra':infra()
    elif a.command=='check':check()
    elif a.command=='api':foreground(INTEGRATION,'-m','uvicorn','src.integration.food_api:app','--host','127.0.0.1','--port','8000')
    elif a.command=='smoke':smoke()
    elif a.command=='dashboard':foreground(DASHBOARD,'-m','streamlit','run','src/streaming/analytics_dashboard.py','--server.address','127.0.0.1','--server.port','8501')
    elif a.command=='stream-demo':foreground(SPARK,'-m','src.streaming.streaming_worker','--demo',env=spark_env())


if __name__=='__main__':
    try:main()
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
        print('FAILED:',str(e),file=sys.stderr)
        sys.exit(1)
