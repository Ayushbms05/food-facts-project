"""Synthetic private HTTPS image rehearsal. No catalogue or upstream access."""
import hashlib
import io
import os
import re
import secrets

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from PIL import Image, ImageDraw

FLAG = 'FOOD_IMAGE_HTTPS_FIXTURE_ENABLED'
TOKEN_ENV = 'FOOD_IMAGE_HTTPS_FIXTURE_TOKEN'
HOST_ENV = 'FOOD_IMAGE_HTTPS_FIXTURE_HOST'
HEADER = 'X-IngrediScope-Image-Fixture-Token'
PATH = '/images/development-fixture'
HOST_RE = re.compile(r'[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*\.ts\.net')
TOKEN_RE = re.compile(r'[0-9a-f]{64}')
router = APIRouter()


def allowed(peer, headers, host, token):
    if peer not in ('127.0.0.1', '::1') or not HOST_RE.fullmatch(host or '') or not TOKEN_RE.fullmatch(token or ''):
        return False
    hosts = [v for k,v in headers if k.lower() == b'host']
    credentials = [v for k,v in headers if k.lower() == HEADER.lower().encode('ascii')]
    return (len(hosts) == 1 and hosts[0] in (host.encode(), (host+':443').encode())
            and len(credentials) == 1 and secrets.compare_digest(credentials[0], token.encode()))


def fixture_bytes():
    # Original programmatically generated graphic, not a product photograph.
    image = Image.new('RGB', (240, 160), '#e5eee6')
    draw = ImageDraw.Draw(image)
    draw.rectangle((78, 25, 162, 105), fill='#265540', outline='#143525', width=3)
    draw.line((78, 25, 120, 48, 162, 25), fill='white', width=3)
    draw.line((120, 48, 120, 105), fill='white', width=3)
    draw.text((15, 125), 'DEVELOPMENT FIXTURE', fill='#143525')
    out = io.BytesIO()
    image.save(out, format='JPEG', quality=85)
    return out.getvalue()


def reply(code, status):
    return JSONResponse({'status':status}, status_code=code, headers={'Cache-Control':'no-store'})


@router.get(PATH, include_in_schema=False)
def image_fixture(request: Request):
    if os.environ.get(FLAG) != '1':
        return reply(503,'image_fixture_disabled')
    if os.environ.get('FOOD_PRODUCT_IMAGES_ENABLED') != '0' or os.environ.get('FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED') != '0' or os.environ.get('FOOD_MOBILE_ANALYTICS_ENABLED') != '0':
        return reply(503,'image_fixture_disabled')
    if not allowed(request.client.host if request.client else None, request.scope.get('headers',()), os.environ.get(HOST_ENV), os.environ.get(TOKEN_ENV)):
        return reply(403,'image_fixture_forbidden')
    body = fixture_bytes()
    return Response(body,media_type='image/jpeg',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Image-Source':'development_fixture','X-Image-SHA256':hashlib.sha256(body).hexdigest()})
