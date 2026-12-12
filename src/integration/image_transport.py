"""P2.5g.2b: isolated, deadline-bounded OFF image fetch. Local test only."""
import base64
import binascii
import json
import os
import subprocess
import sys
import urllib.request
from . import prepare_p25d2_image_probe as d2
from .product_image_cache import ImageResult, retrieve

DEADLINE = 15
FIELDS = ('record_id','gtin14','off_code','serving_projection_sha256',
          'image_key','image_id','revision','width_400','height_400','candidate_url')
MAX_INPUT = 4096
MAX_OUTPUT = 4 * ((d2.MAX_BYTES + 2) // 3) + 1024
STATUSES = {'verified_jpeg','unexpected_response','invalid_response','invalid_length',
            'oversize','not_jpeg','dimension_mismatch','invalid_jpeg','upstream_blocked',
            'not_found','upstream_error','network_error','transport_error'}


def checked_row(row):
    row = {k: row[k] for k in FIELDS}
    d2.validate(row)
    if type(row['image_id']) is not int or row['image_id'] <= 0:
        raise ValueError('Invalid image ID')
    return row


def encode(result):
    return json.dumps({'status':result.status,'retry_after':result.retry_after,
                       'body':base64.b64encode(result.body).decode('ascii') if result.body is not None else None},
                      separators=(',',':')).encode('ascii')


def decode(raw, row):
    """Fail closed on worker failure or an invalid internal message."""
    if len(raw) > MAX_OUTPUT:
        return ImageResult('transport_error')
    try:
        obj = json.loads(raw)
        if not isinstance(obj,dict) or set(obj) != {'status','retry_after','body'}:
            raise ValueError('Invalid result')
        status, delay, body = obj['status'], obj['retry_after'], obj['body']
        if status not in STATUSES or type(delay) is not int or not -1 <= delay <= 999999999999:
            raise ValueError('Invalid status/delay')
        if delay and status not in ('upstream_blocked','upstream_error'):
            raise ValueError('Unexpected delay')
        if status == 'verified_jpeg':
            if not isinstance(body,str): raise ValueError('Missing body')
            body = base64.b64decode(body,validate=True)
            if d2.check_body(body,row['width_400'],row['height_400']) != 'verified_jpeg':
                raise ValueError('Invalid body')
        elif body is not None:
            raise ValueError('Unexpected body')
        return ImageResult(status,body,delay)
    except (ValueError, TypeError, KeyError, binascii.Error, RecursionError):
        return ImageResult('transport_error')


def run_child(payload, *, timeout=DEADLINE, command=None):
    # Only the fixed trusted worker is used in production. Test command injection
    # is internal, not connected to HTTP input. No inherited pilot tokens/proxies.
    if command is None:
        command = [sys.executable,'-E','-s','-m','src.integration.image_transport','--worker']
    try:
        completed = subprocess.run(command,input=payload,stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL,timeout=timeout,
                                   cwd=d2.ROOT,env={'PATH':os.defpath},check=False)
    except subprocess.TimeoutExpired:
        # subprocess.run kills and waits for the child before returning/raising.
        return 'transport_timeout', b''
    except OSError:
        return 'transport_error', b''
    if completed.returncode != 0 or len(completed.stdout) > MAX_OUTPUT:
        return 'transport_error', b''
    return 'ok', completed.stdout


def bounded_fetch(row):
    row = checked_row(row)
    payload = json.dumps(row,separators=(',',':')).encode('ascii')
    if len(payload) > MAX_INPUT:
        return ImageResult('transport_error')
    status, raw = run_child(payload)
    return decode(raw,row) if status == 'ok' else ImageResult(status)


def worker(raw, opener_factory=None):
    try:
        if len(raw)>MAX_INPUT: raise ValueError('Oversize input')
        obj = json.loads(raw)
        if not isinstance(obj,dict) or set(obj) != set(FIELDS):
            raise ValueError('Invalid input shape')
        row = checked_row(obj)
        if opener_factory is None:
            opener_factory = lambda: urllib.request.build_opener(urllib.request.ProxyHandler({}), d2.NoRedirect())
        return encode(retrieve(row,opener_factory()))
    except Exception:
        return encode(ImageResult('transport_error'))


if __name__ == '__main__':
    if sys.argv[1:] != ['--worker']:
        raise SystemExit('Internal worker only')
    sys.stdout.buffer.write(worker(sys.stdin.buffer.read(MAX_INPUT+1)))
