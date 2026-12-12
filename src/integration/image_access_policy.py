"""Local development image-test gate; never authorizes phone delivery."""
import re
import secrets

TOKEN_ENV = 'FOOD_LOCAL_IMAGE_TEST_TOKEN'
TOKEN_HEADER = b'x-ingrediscope-local-image-token'


def local_test_allowed(client_host, headers, configured_token):
    """Fail closed before DB/cache access. Raw ASGI headers preserve duplicates.

    The token is independent of analytics and is not an Android credential.
    Forwarding-header rejection is defense in depth, not proof of direct access.
    The local test listener must not be proxied or publicly exposed.
    """
    if client_host not in ('127.0.0.1', '::1'):
        return False
    if not isinstance(configured_token, str) or re.fullmatch(r'[0-9a-f]{64}', configured_token) is None:
        return False
    supplied = []
    for name, value in headers:
        name = name.lower()
        if name in (b'forwarded', b'x-real-ip', b'via') or name.startswith((b'x-forwarded-', b'tailscale-')):
            return False
        if name == TOKEN_HEADER:
            supplied.append(value)
    return len(supplied) == 1 and secrets.compare_digest(supplied[0], configured_token.encode('ascii'))
