"""One-shot private HTTPS probe, never prints credentials or contributor credit."""
import json
from urllib.error import HTTPError
from urllib.request import Request
from . import image_reviewed_https as reviewed
from . import image_https_fixture as auth


def verify_reviewed(opener,origin,token,expected):
    def deny(path,credential,code):
        try:
            with opener.open(Request(origin+path,headers={} if credential is None else {auth.HEADER:credential}),timeout=8):
                raise RuntimeError('Expected denial')
        except HTTPError as exc:
            with exc:
                if exc.code!=code: raise RuntimeError('Unexpected denial status') from None
    deny(reviewed.PATH,None,403)
    deny(reviewed.PATH,'0'*64 if token!='0'*64 else '1'*64,403)
    deny(auth.PATH,token,503)
    deny('/products/'+reviewed.review.GTIN+'/image',token,503)
    with opener.open(Request(origin+reviewed.PATH,headers={auth.HEADER:token}),timeout=8) as res:
        raw=res.read(reviewed.MAX_BUNDLE+1)
        if res.status!=200 or len(raw)>reviewed.MAX_BUNDLE or res.headers.get('Content-Type')!='application/json' or res.headers.get('Cache-Control')!='no-store':
            raise RuntimeError('Unexpected reviewed image response')
        bundle=json.loads(raw)
        reviewed.validate_bundle(bundle)
        if bundle!=expected: raise RuntimeError('Reviewed image or attribution differs')
