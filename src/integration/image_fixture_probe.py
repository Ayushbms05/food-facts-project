"""Launcher-side checks via certificate-verified HTTPS, no credential logging."""
import hashlib
import io
from urllib.error import HTTPError
from urllib.request import Request
from PIL import Image
from .image_https_fixture import HEADER, PATH, fixture_bytes


def verify_fixture(opener, origin, token):
    # origin is the existing launcher-validated tailnet hostname.
    for supplied in (None, '0'*64 if token != '0'*64 else '1'*64):
        req = Request(origin+PATH, headers={} if supplied is None else {HEADER:supplied})
        try:
            with opener.open(req, timeout=8):
                raise RuntimeError('Unauthenticated fixture request succeeded')
        except HTTPError as exc:
            with exc:
                if exc.code != 403:
                    raise RuntimeError('Expected fixture authorization denial') from None
    with opener.open(Request(origin+PATH, headers={HEADER:token}),timeout=8) as res:
        body=res.read(65537)
        if (res.status!=200 or res.headers.get('Content-Type')!='image/jpeg' or
                res.headers.get('Cache-Control')!='no-store' or res.headers.get('X-Image-Source')!='development_fixture' or
                len(body)>65536 or body!=fixture_bytes() or
                res.headers.get('X-Image-SHA256')!=hashlib.sha256(body).hexdigest()):
            raise RuntimeError('Fixture content or response headers differ')
        with Image.open(io.BytesIO(body)) as image:
            if image.format!='JPEG' or image.size!=(240,160):
                raise RuntimeError('Fixture dimensions or format differ')
            image.load()
    # Existing product image endpoint must remain disabled even in fixture mode.
    try:
        with opener.open(Request(origin+'/products/05000169015285/image',headers={HEADER:token}),timeout=8):
            raise RuntimeError('Real product image route was not disabled')
    except HTTPError as exc:
        with exc:
            if exc.code!=503 or exc.read(4096)!=b'{"status":"product_images_disabled"}':
                raise RuntimeError('Expected disabled product image route') from None
