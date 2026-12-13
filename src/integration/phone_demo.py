"""I12.4: supervised, private macOS phone demonstration. Standard library only."""
import argparse
import fcntl
import getpass
import warnings
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / '.venv-integration/bin/python'
RUNTIME = ROOT / 'data/backend/phone_demo_runtime'
LOCAL = 'http://127.0.0.1:8000'
COMPOSE = ('docker', 'compose', '-f', 'infra/compose.yaml')
APP_CLI = Path('/Applications/Tailscale.app/Contents/MacOS/Tailscale')
STOP = False
ANDROID_IMAGE_SECONDS = 600
ANDROID_IMAGE_DEADLINE_ENV = "FOOD_IMAGE_REVIEWED_HTTPS_DEADLINE_NS"

class DemoError(RuntimeError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())

def require(ok, msg):
    if not ok:
        raise DemoError(msg)

def say(*args):
    print(*args, flush=True)

def run(*args, timeout=15, capture=True, check=True):
    return subprocess.run([str(a) for a in args], cwd=ROOT, text=True,
                          capture_output=capture, check=check, timeout=timeout)

def cli():
    path = APP_CLI if APP_CLI.is_file() else shutil.which('tailscale')
    require(path is not None, 'Tailscale CLI not found; open/install Tailscale first.')
    return str(path)

def ts(*args, **kw):
    return run(cli(), *args, **kw)

def config():
    raw = ts('serve', 'status', '--json').stdout.strip()
    obj = None if raw == 'No serve config' else json.loads(raw)
    require(obj is None or isinstance(obj, dict), 'Unexpected Serve configuration format.')
    return obj or {}

def empty_config(obj):
    return isinstance(obj, dict) and all(k in {'TCP','Web','AllowFunnel','Foreground','Services'} and not v for k,v in obj.items())

def own_serve_config(obj, host):
    # Deliberately accept only one private foreground HTTPS root proxy and nothing else.
    if not isinstance(obj, dict) or set(obj)-{'TCP','Web','AllowFunnel','Foreground','Services'}:
        return False
    if any(obj.get(k) for k in ('TCP','Web','AllowFunnel','Services')):
        return False
    fg = obj.get('Foreground')
    if not isinstance(fg, dict) or len(fg)!=1:
        return False
    x = next(iter(fg.values()))
    if not isinstance(x, dict) or set(x)-{'TCP','Web','AllowFunnel','Foreground','Services'}:
        return False
    if any(x.get(k) for k in ('AllowFunnel','Foreground','Services')):
        return False
    return (x.get('TCP') == {'443': {'HTTPS': True}} and
            x.get('Web') == {host+':443': {'Handlers': {'/': {'Proxy': LOCAL}}}})

def tailnet_host():
    obj=json.loads(ts('status','--json').stdout)
    require(obj.get('BackendState')=='Running' and obj.get('Self',{}).get('Online') is True,
            'Mac Tailscale is not connected. Open the app and connect first.')
    host=obj.get('Self',{}).get('DNSName','').rstrip('.').lower()
    require(re.fullmatch(r'[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*\.ts\.net',host),
            'Expected a machine.tailnet.ts.net HTTPS hostname.')
    return host

def fetch(base, path, body=None, timeout=8):
    data=None if body is None else json.dumps(body).encode()
    req=Request(base+path,data=data,headers={'Content-Type':'application/json'} if data is not None else {})
    with OPENER.open(req,timeout=timeout) as response:
        require(response.status==200,'Expected HTTP 200')
        value=json.loads(response.read(1024*1024+1))
    require(isinstance(value,dict),'Unexpected API response')
    return value

def health(base):
    value=fetch(base,'/health')
    require(value.get('status')=='ok' and value.get('database')=='ready','Catalogue not ready')

def fixture_ready(base):
    obj=fetch(base,'/insights/fixture')
    require(obj.get('status')=='ok' and obj.get('schema_version')==1 and
            obj.get('data_source')=='development_fixture' and
            isinstance(obj.get('topic'),str) and
            re.fullmatch(r'food-mobile-test-p22a-[0-9a-f]{12}',obj['topic']) is not None and
            type(obj.get('revision')) is int and obj['revision']>0 and
            obj.get('window_minutes')==5 and isinstance(obj.get('totals'),dict),
            'Verified development fixture Insights not ready')
    return True


def catalogue_features_ready(base):
    shortcuts=fetch(base,'/browse/categories')
    rows=shortcuts.get('items')
    require(shortcuts.get('status')=='ok' and type(shortcuts.get('schema_version')) is int and
            shortcuts['schema_version']==1 and shortcuts.get('count_basis')=='snapshot_before_live_filters' and
            isinstance(rows,list) and len(rows)==8, 'Category shortcuts not ready')
    for order,row in enumerate(rows,1):
        require(isinstance(row,dict) and type(row.get('display_order')) is int and row['display_order']==order and
                row.get('namespace')=='off_food_group' and isinstance(row.get('category_hash'),str) and
                re.fullmatch('[0-9a-f]{64}',row['category_hash']) is not None and
                isinstance(row.get('display_name'),str) and bool(row['display_name'].strip()) and
                isinstance(row.get('category_value'),str) and bool(row['category_value'].strip()) and
                type(row.get('snapshot_product_count')) is int and row['snapshot_product_count']>=0,
                'Invalid category shortcut')
    require(len({row['category_hash'] for row in rows})==8,'Duplicate category shortcut')
    details=fetch(base,'/products/05607047021262/extended')
    require(details.get('status')=='found' and type(details.get('schema_version')) is int and
            details['schema_version']==1 and details.get('gtin14')=='05607047021262' and
            type(details.get('record_id')) is int and details['record_id']==27 and
            isinstance(details.get('off_metadata'),dict) and isinstance(details.get('usda_metadata'),dict) and
            details.get('has_image_candidate') is True,'Known extended catalogue fixture not ready')
    return True


def demo_env(fixture_host=None, fixture_token=None, reviewed_bundle=None):
    env=os.environ.copy()
    for key in list(env):
        if key.startswith(('FOOD_DEMO_CATALOGUE_IMAGE','FOOD_GENERAL_CATALOGUE_IMAGE','FOOD_PRODUCT_CHAT')):
            env.pop(key)
    env['FOOD_DEMO_CATALOGUE_IMAGES_ENABLED']='0'
    env['FOOD_GENERAL_CATALOGUE_IMAGES_ENABLED']='0'
    env['FOOD_PRODUCT_CHAT_ENABLED']='0'
    env.pop('FOOD_MOBILE_PILOT_TOKEN',None)
    env.pop('FOOD_LOCAL_IMAGE_TEST_TOKEN',None)
    env.pop('FOOD_IMAGE_HTTPS_FIXTURE_TOKEN',None)
    env.pop('FOOD_IMAGE_HTTPS_FIXTURE_HOST',None)
    env['FOOD_IMAGE_HTTPS_FIXTURE_ENABLED']='0'
    env['FOOD_IMAGE_REVIEWED_HTTPS_ENABLED']='0'
    env.pop('FOOD_IMAGE_REVIEWED_HTTPS_BUNDLE',None)
    env.pop(ANDROID_IMAGE_DEADLINE_ENV,None)
    if fixture_host is not None and fixture_token is not None:
        require(re.fullmatch(r'[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*\.ts\.net',fixture_host) and re.fullmatch(r'[0-9a-f]{64}',fixture_token),'Invalid image fixture session')
        env.update(FOOD_IMAGE_HTTPS_FIXTURE_ENABLED='1', FOOD_IMAGE_HTTPS_FIXTURE_HOST=fixture_host, FOOD_IMAGE_HTTPS_FIXTURE_TOKEN=fixture_token)
    else:
        require(fixture_host is None and fixture_token is None,'Incomplete image fixture session')
    if reviewed_bundle is not None:
        require(fixture_host is not None and fixture_token is not None,'Reviewed image requires a session')
        from .image_reviewed_https import encode_bundle
        env['FOOD_IMAGE_REVIEWED_HTTPS_BUNDLE']=encode_bundle(reviewed_bundle)
        env['FOOD_IMAGE_REVIEWED_HTTPS_ENABLED']='1'
        env['FOOD_IMAGE_HTTPS_FIXTURE_ENABLED']='0'
    env['FOOD_PRODUCT_IMAGES_ENABLED']='0'
    env['FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED']='0'
    env['FOOD_MOBILE_ANALYTICS_ENABLED']='0'
    env['FOOD_FIXTURE_INSIGHTS_ENABLED']='1'
    # Verified read-only catalogue features are part of every supervised demo.
    env['FOOD_CATEGORY_BROWSE_ENABLED']='1'
    env['FOOD_EXTENDED_DETAILS_ENABLED']='1'
    return env


def probe(base):
    health(base)
    obj=fetch(base,'/products/00000105000011')
    require(obj.get('status')=='found' and obj.get('gtin14')=='00000105000011' and
            obj.get('product',{}).get('recorded_nova')==1,'Known catalogue fixture failed')
    say('PASS: known catalogue fixture')
    obj=fetch(base,'/predict',{'ingredient_text':'Milk','source':'manual','reviewed':True},timeout=30)
    require(obj.get('status')=='predicted' and obj.get('predicted_nova')==1 and
            obj.get('prediction_mode')=='original','Known model fixture failed')
    say('PASS: synthetic Milk inference (NOVA 1)')

def port_in_use():
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(('127.0.0.1',8000))==0

def docker_ready():
    try:
        return run('docker','info','--format','{{.ServerVersion}}',timeout=8,check=False).returncode==0
    except subprocess.TimeoutExpired:
        return False

def docker_local():
    # Avoid accidentally operating a remote Docker context.
    require(not os.environ.get('DOCKER_HOST') and not os.environ.get('DOCKER_CONTEXT'),
            'Unset DOCKER_HOST/DOCKER_CONTEXT after checking your local Docker configuration.')
    endpoint=run('docker','context','inspect','--format','{{.Endpoints.docker.Host}}').stdout.strip()
    require(endpoint.startswith('unix://'),'Expected local Docker Unix socket, not a remote context.')

def database():
    ids=run(*COMPOSE,'ps','-aq','postgres').stdout.split()
    require(len(ids)==1,'Expected exactly one existing PostgreSQL container. No container will be created.')
    info=json.loads(run('docker','inspect',ids[0]).stdout)[0]
    ports=info.get('HostConfig',{}).get('PortBindings',{})
    require(ports=={'5432/tcp':[{'HostIp':'127.0.0.1','HostPort':'5432'}]},
            'PostgreSQL is not configured with the expected loopback-only port.')
    return info['Id'],info['State']

def runtime_dir():
    require(run('git','check-ignore','-q','data/backend/phone_demo_runtime/session',check=False).returncode==0,
            'Runtime directory must be Git-ignored.')
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(not RUNTIME.is_symlink() and RUNTIME.stat().st_uid==os.getuid(),'Unexpected runtime directory.')
    RUNTIME.chmod(0o700)

def atomic_text(path, text):
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex)
    try:
        with temp.open('x') as out:
            os.chmod(temp,0o600)
            out.write(text)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def stop_requested(token):
    return STOP or (RUNTIME/('stop-'+token)).exists()

def on_signal(*_):
    global STOP
    STOP=True

def wait_for(fn,token,seconds,description,children=()):
    deadline=time.monotonic()+seconds
    last='not ready'
    while time.monotonic()<deadline:
        if stop_requested(token):
            raise InterruptedError('Stop requested')
        for child in children:
            require(child.poll() is None, 'A required child process exited; inspect the preceding logs.')
        try:
            if fn(): return
        except (OSError,ValueError,DemoError,subprocess.SubprocessError) as exc:
            last=str(exc)
        time.sleep(1)
    raise DemoError(f'{description} timed out: {last}')

def stop_child(child,name):
    if child is None or child.poll() is not None:return
    say('Stopping',name)
    try:
        child.send_signal(signal.SIGINT)
        child.wait(timeout=20)
    except subprocess.TimeoutExpired:
        child.terminate()
        try: child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill();child.wait(timeout=5)

def android_credential():
    # Fail closed rather than fall back to an echoed or redirected prompt.
    require(sys.stdin.isatty() and sys.stderr.isatty(), 'Android image rehearsal requires an interactive terminal.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            value = getpass.getpass('Temporary Android image credential (64 lowercase hex characters, hidden): ')
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        raise DemoError('Credential input cancelled or unavailable.') from None
    require(re.fullmatch(r'[0-9a-f]{64}', value) is not None and len(set(value)) > 1, 'Invalid temporary image credential.')
    return value


def android_session_wait(token, host, api, serve, deadline):
    next_check = 0
    while not stop_requested(token):
        now = time.monotonic_ns()
        if now >= deadline:
            say('PASS: Android image rehearsal expired; closing owned services')
            return
        require(api.poll() is None and serve.poll() is None,'API or Serve stopped unexpectedly.')
        if now >= next_check:
            require(tailnet_host() == host and own_serve_config(config(),host), 'Private Serve configuration or host changed; closing rehearsal.')
            next_check = now + 5_000_000_000
        time.sleep(min(1, max(0,(deadline-time.monotonic_ns())/1_000_000_000)))
    say('Stop requested; closing Android image rehearsal.')


def launch(image_fixture=False, review_metadata=None, android_review=False, catalogue_images=False, general_images=False, product_chat=False):
    require(not product_chat or general_images,'Product chat requires general images mode')
    require(not general_images or not (catalogue_images or image_fixture),'Conflicting general image mode')
    require(not catalogue_images or not image_fixture,'Conflicting image modes')
    require(review_metadata is None or image_fixture,'Reviewed image requires image fixture mode')
    require(not android_review or (image_fixture and review_metadata is not None),'Android rehearsal requires reviewed metadata')
    require(sys.platform=='darwin','This demonstration launcher targets macOS.')
    require(PYTHON.is_file() and (ROOT/'src/integration/local_demo.py').is_file(), 'Existing integration environment/helper missing.')
    runtime_dir()
    with (RUNTIME/'lock').open('a+') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise DemoError('A launcher session is already running. Use status or stop.')
        token=uuid.uuid4().hex
        atomic_text(RUNTIME/'session',token)
        signal.signal(signal.SIGINT,on_signal);signal.signal(signal.SIGTERM,on_signal)
        api=serve=awake=None; owned_db=None; cleanup_ok=True
        try:
            host=tailnet_host();origin='https://'+host
            require(empty_config(config()),'Existing Serve/Funnel configuration found. Inspect it; stop only your previous demo proxy first.')
            require(not port_in_use(),'Port 8000 is occupied. Stop the earlier FastAPI terminal before starting.')
            docker_local()
            if not docker_ready():
                say('Opening Docker Desktop…');run('open','-a','Docker')
                wait_for(docker_ready,token,180,'Docker Desktop startup')
            ident,state=database()
            if not state.get('Running'):
                # Record before start, so a partially successful start can still be cleaned up.
                owned_db=ident
                run(*COMPOSE,'start','--wait','--wait-timeout','180','postgres',timeout=200,capture=False)
            else:say('PostgreSQL already running; will leave it running at shutdown.')
            wait_for(lambda: database()[0]==ident and database()[1].get('Health',{}).get('Status')=='healthy',token,180,'PostgreSQL readiness')
            say('PASS: PostgreSQL healthy')
            if stop_requested(token):raise InterruptedError('Stop requested')
            awake=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],cwd=ROOT,start_new_session=True)
            fixture_token=android_credential() if android_review else (secrets.token_hex(32) if image_fixture else None)
            if stop_requested(token):raise InterruptedError('Stop requested')
            reviewed_bundle=None
            if review_metadata is not None:
                from .image_reviewed_https import build_bundle
                from . import image_attribution_audit as audit, image_transport as transport
                try:
                    reviewed_bundle=build_bundle(audit.read_metadata(review_metadata),fetch=transport.bounded_fetch,lookup=audit.candidate_for)
                except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
                    raise DemoError('Reviewed photograph preparation failed; do not automatically retry: '+type(exc).__name__) from None
                say('PASS: single real JPEG and attribution match reviewed candidate and digest')
            child_env=demo_env(host if image_fixture else None,fixture_token,reviewed_bundle)
            if catalogue_images:
                from . import catalogue_demo_images as images
                try:
                    child_env.update(images.prepare())
                except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                    raise DemoError('Reviewed catalogue image preparation failed; no automatic retry: '+type(exc).__name__) from None
                say('PASS: two reviewed photographs prepared with matching attribution and digests')
                child_env.update({images.FLAG:'1',images.HOST:host})
                child_env[images.DEADLINE]=str(time.monotonic_ns()+images.MAX_SECONDS*1_000_000_000)
            if general_images:
                from . import general_catalogue_images as general
                child_env.update({general.FLAG:'1',general.HOST:host,general.DEADLINE:str(time.monotonic_ns()+general.MAX_SECONDS*1_000_000_000)})
            if product_chat:
                child_env['FOOD_PRODUCT_CHAT_ENABLED']='1'
            deadline=time.monotonic_ns()+ANDROID_IMAGE_SECONDS*1_000_000_000 if android_review else None
            if deadline is not None:child_env[ANDROID_IMAGE_DEADLINE_ENV]=str(deadline)
            api=subprocess.Popen([str(PYTHON),'-m','uvicorn','src.integration.food_api:app',
                                  '--host','127.0.0.1','--port','8000','--workers','1','--no-access-log'] + (['--no-proxy-headers'] if image_fixture or catalogue_images or general_images else []),
                                 cwd=ROOT,start_new_session=True,env=child_env)
            def local_ready():health(LOCAL);return True
            wait_for(local_ready,token,180,'FastAPI readiness',(api,))
            say('PASS: local API and catalogue ready')
            wait_for(lambda:catalogue_features_ready(LOCAL),token,60,'Local category and extended details readiness',(api,))
            say('PASS: local category browsing and extended details ready')
            wait_for(lambda:fixture_ready(LOCAL),token,60,'Local fixture Insights readiness',(api,))
            say('PASS: local fixture Insights ready; research analytics disabled')
            require(empty_config(config()),'Serve configuration changed during startup. Refusing to overwrite.')
            # No --bg: lifecycle belongs to this child process and not a persistent global proxy.
            serve=subprocess.Popen([cli(),'serve','8000'],cwd=ROOT,start_new_session=True)
            wait_for(lambda:own_serve_config(config(),host),token,90,'Private foreground HTTPS Serve configuration',(api,serve))
            def remote_ready():health(origin);return True
            wait_for(remote_ready,token,90,'HTTPS readiness',(api,serve))
            probe(origin)
            wait_for(lambda:fixture_ready(origin),token,60,'Private HTTPS fixture Insights readiness',(api,serve))
            say('PASS: private HTTPS fixture Insights ready')
            wait_for(lambda:catalogue_features_ready(origin),token,60,'Private HTTPS category and extended details readiness',(api,serve))
            say('PASS: private HTTPS category browsing and extended details ready')
            if image_fixture:
                from .image_fixture_probe import verify_fixture
                require(own_serve_config(config(),host),'Serve configuration changed before image fixture probe.')
                try:
                    if reviewed_bundle is None:
                        verify_fixture(OPENER,origin,fixture_token)
                    else:
                        from .image_reviewed_probe import verify_reviewed
                        verify_reviewed(OPENER,origin,fixture_token,reviewed_bundle)
                except (OSError,ValueError,RuntimeError) as exc:
                    raise DemoError('Private HTTPS image fixture probe failed: '+type(exc).__name__) from None
                if reviewed_bundle is None:
                    say('PASS: private HTTPS synthetic JPEG, denied credentials and disabled real image route')
                else:
                    say('PASS: private HTTPS reviewed JPEG with attribution, denied credentials and disabled general image route')
            require(own_serve_config(config(),host),'Serve configuration changed during verification.')
            if catalogue_images:
                from . import catalogue_demo_images as images
                for gtin in images.SPECS:
                    value=fetch(origin,'/images/catalogue-demo/'+gtin)
                    images.validate(gtin,value)
                    require(value==json.loads(child_env[images.PREFIX+gtin]),'Catalogue image bundle mismatch')
                say('PASS: both reviewed catalogue images over private HTTPS')
                say('READY: private catalogue image demo (two reviewed products; no manual keys)')
                say('Server:',origin)
                say('Maximum 30 minutes from API startup. Ctrl+C or stop ends the session.')
                android_session_wait(token,host,api,serve,int(child_env[images.DEADLINE]))
            elif general_images:
                from . import general_catalogue_images as general
                require(fetch(origin,'/images/general/status').get('status')=='general_catalogue_images_ready','General image readiness failed')
                say('PASS: private HTTPS general catalogue image mode ready; no upstream fetch at startup')
                if product_chat:
                    require(fetch(origin,'/chat/products/status').get('status')=='product_chat_ready','Product chat gate readiness failed')
                    say('PASS: private product chat gate ready; local model checked on first question')
                    say('READY: private product chat and general catalogue images')
                else:
                    say('READY: private general catalogue images (on demand; no manual keys)')
                say('Server:',origin)
                say('Maximum 30 minutes from API startup. Ctrl+C or stop ends the session.')
                android_session_wait(token,host,api,serve,int(child_env[general.DEADLINE]))
            elif android_review:
                require(time.monotonic_ns()<deadline,'Android rehearsal expired during startup.')
                say('READY: restricted Android reviewed-image rehearsal (single product)')
                say('Server:',origin)
                say('Maximum 10 minutes from API startup. Ctrl+C or stop ends the session.')
                android_session_wait(token,host,api,serve,deadline)
            elif image_fixture:
                say('PASS: one-shot fixture rehearsal complete; closing owned services')
            else:
                say('\nREADY: IngrediScope demonstration')
                say('Server:',origin)
                say('Keep this terminal open. Ctrl+C or the stop command ends this session.')
                while not stop_requested(token):
                    require(api.poll() is None and serve.poll() is None,'API or Serve stopped unexpectedly.')
                    time.sleep(1)
        except InterruptedError:
            say('Stop requested.')
        finally:
            for child,name in ((serve,'private Serve session'),(api,'FastAPI'),(awake,'idle-sleep assertion')):
                try:stop_child(child,name)
                except (OSError,subprocess.SubprocessError) as exc:
                    cleanup_ok=False;say('WARNING: cleanup:',name,str(exc))
            if owned_db:
                try:
                    require(database()[0]==owned_db,'Container identity changed; refusing to stop it.')
                    run(*COMPOSE,'stop','postgres',timeout=45,capture=False)
                except (OSError,ValueError,DemoError,subprocess.SubprocessError) as exc:
                    cleanup_ok=False;say('WARNING: PostgreSQL cleanup:',str(exc))
            if serve is not None:
                try:
                    require(empty_config(config()),'Serve configuration remains; inspect tailscale serve status manually.')
                except (OSError,ValueError,DemoError,subprocess.SubprocessError) as exc:
                    cleanup_ok=False;say('WARNING:',str(exc))
            (RUNTIME/'session').unlink(missing_ok=True)
            (RUNTIME/('stop-'+token)).unlink(missing_ok=True)
            say('Session ended. Docker Desktop and Tailscale remain available. No data deleted.')
            if not cleanup_ok:say('WARNING: manual cleanup required; see warnings above.')
        require(cleanup_ok,'Cleanup incomplete.')

def request_stop():
    runtime_dir()
    with (RUNTIME/'lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            try:token=(RUNTIME/'session').read_text().strip()
            except FileNotFoundError:raise DemoError('Session is starting/stopping; retry or use Ctrl+C in its terminal.')
            require(re.fullmatch('[0-9a-f]{32}',token),'Invalid session marker.')
            atomic_text(RUNTIME/('stop-'+token),'stop\n')
            say('Stop requested. Watch the launcher terminal for completed shutdown; startup operations may need to finish first.')
            return
        say('No active launcher session. Manually started services were not changed.')

def status():
    # Read-only: never auto-start anything from status.
    failed=False
    for name,fn in [('PostgreSQL',check_database),
                    ('Local API',lambda:health(LOCAL)),
                    ('Local fixture Insights',lambda:fixture_ready(LOCAL)),
                    ('Local category and extended details',lambda:catalogue_features_ready(LOCAL)),
                    ('Private HTTPS',lambda: check_private())]:
        try:fn();say('PASS:',name)
        except (OSError,ValueError,DemoError,subprocess.SubprocessError) as exc:
            failed=True;say('NOT READY:',name,str(exc))
    return 1 if failed else 0

def check_database():
    docker_local()
    require(database()[1].get('Health',{}).get('Status')=='healthy','Not healthy')

def check_private():
    host=tailnet_host()
    require(own_serve_config(config(),host),'Expected single private foreground demo proxy; inspect tailscale serve status.')
    health('https://'+host)
    fixture_ready('https://'+host)
    catalogue_features_ready('https://'+host)
    say('Server: https://'+host)

def self_test():
    from unittest.mock import patch, Mock
    host='mac.example.ts.net'
    entry={'TCP':{'443':{'HTTPS':True}},'Web':{host+':443':{'Handlers':{'/':{'Proxy':LOCAL}}}}}
    good={'Foreground':{'session-id':entry}}
    assert own_serve_config(good,host)
    assert not own_serve_config(entry,host)
    assert not own_serve_config({'Foreground':{'x':dict(entry,AllowFunnel={host+':443':True})}},host)
    assert not own_serve_config({'Foreground':{'x':entry},'Services':{'other':{}}},host)
    assert not own_serve_config(good,'other.example.ts.net')
    assert empty_config({}) and empty_config({'Web':None,'TCP':{}}) and not empty_config(good)
    replies={'/health':{'status':'ok','database':'ready'},'/products/00000105000011':{'status':'found','gtin14':'00000105000011','product':{'recorded_nova':1}},'/predict':{'status':'predicted','predicted_nova':1,'prediction_mode':'original'}}
    def fake(base,path,body=None,timeout=8):
        if path=='/predict':assert body=={'ingredient_text':'Milk','source':'manual','reviewed':True}
        return replies[path]
    with patch(__name__+'.fetch',side_effect=fake):
        probe('https://'+host)
        replies['/health']['database']='unavailable'
        try:health(LOCAL)
        except DemoError:pass
        else:raise AssertionError('Bad health accepted')
    sample={'status':'ok','schema_version':1,'data_source':'development_fixture',
            'topic':'food-mobile-test-p22a-0123456789ab','revision':2,
            'window_minutes':5,'totals':{'requests':4}}
    with patch(__name__+'.fetch',return_value=sample) as fake_fetch:
        assert fixture_ready(LOCAL)
        fake_fetch.assert_called_once_with(LOCAL,'/insights/fixture')
    for bad in (dict(sample,data_source='live'),dict(sample,topic='food-mobile-serving-v2'),
                dict(sample,revision=0),{'status':'fixture_disabled'}):
        with patch(__name__+'.fetch',return_value=bad):
            try: fixture_ready(LOCAL)
            except DemoError: pass
            else: raise AssertionError('Invalid fixture response accepted')
    with patch.dict(os.environ,{'FOOD_MOBILE_ANALYTICS_ENABLED':'1',
                               'FOOD_FIXTURE_INSIGHTS_ENABLED':'0',
                               'FOOD_MOBILE_PILOT_TOKEN':'mock-only',
                               'FOOD_LOCAL_IMAGE_TEST_TOKEN':'a'*64,
                               'FOOD_PRODUCT_IMAGES_ENABLED':'1',
                               'FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED':'1'},clear=False):
        env=demo_env()
        assert env['FOOD_MOBILE_ANALYTICS_ENABLED']=='0'
        assert env['FOOD_FIXTURE_INSIGHTS_ENABLED']=='1'
        assert 'FOOD_MOBILE_PILOT_TOKEN' not in env
        assert 'FOOD_LOCAL_IMAGE_TEST_TOKEN' not in env
        assert env['FOOD_PRODUCT_IMAGES_ENABLED']=='0'
        assert env['FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED']=='0'
        assert os.environ['FOOD_PRODUCT_IMAGES_ENABLED']=='1'
        assert os.environ['FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED']=='1'
        assert os.environ['FOOD_LOCAL_IMAGE_TEST_TOKEN']=='a'*64
        assert os.environ['FOOD_MOBILE_ANALYTICS_ENABLED']=='1'
    say('PASS: fixture readiness and isolated child environment; real analytics and images forced off')
    child=Mock();child.poll.return_value=None
    stop_child(child,'mock process');child.send_signal.assert_called_once_with(signal.SIGINT)
    say('PASS: private-proxy configuration, public/foreign proxy rejection, health/model fixtures and child shutdown; no live services contacted.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('start','start-catalogue-images','start-general-images','start-product-chat','start-image-fixture','start-reviewed-image','start-android-reviewed-image','status','stop','self-test'))
    p.add_argument('--metadata',type=Path)
    p.add_argument('--reviewed-source-notices',action='store_true')
    a=p.parse_args()
    if a.command in ('start-reviewed-image','start-android-reviewed-image'):
        require(a.metadata is not None and a.reviewed_source_notices,'Review source notices and licence first; explicit metadata and review acknowledgement required.')
        launch(image_fixture=True,review_metadata=a.metadata,android_review=a.command=='start-android-reviewed-image')
        return 0
    require(a.metadata is None and not a.reviewed_source_notices,'Review arguments require a reviewed-image command')
    if a.command=='start':launch()
    elif a.command=='start-catalogue-images':launch(catalogue_images=True)
    elif a.command=='start-general-images':launch(general_images=True)
    elif a.command=='start-product-chat':launch(general_images=True,product_chat=True)
    elif a.command=='start-image-fixture':launch(image_fixture=True)
    elif a.command=='status':return status()
    elif a.command=='stop':request_stop()
    else:self_test()
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (DemoError,OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        say('FAILED:',str(exc));sys.exit(1)
