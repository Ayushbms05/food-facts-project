"""P2.5d.3: bounded image cache foundation. No route, live transport or telemetry.
Only call with a trusted catalogue row after live identity/obsolete validation.
Injected opener is for offline fixtures until delivery policy is approved.
"""
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from datetime import timezone
from email.utils import parsedate_to_datetime
import math
import re
import time
import urllib.request
import urllib.error
from src.integration import prepare_p25d2_image_probe as d2

@dataclass(frozen=True)
class ImageResult:
    status: str
    body: bytes | None = None
    retry_after: int = 0  # -1 means block further misses for this process


def retry_delay(headers, *, now=None):
    """Valid HTTP delay-seconds or HTTP-date; malformed values use base cooldown."""
    if headers is None:
        return 0
    vals = headers.get_all('Retry-After', []) if hasattr(headers, 'get_all') else [headers.get('Retry-After')]
    delays = [0]
    for val in vals:
        if not isinstance(val, str):
            continue
        val = val.strip(' \t')
        if re.fullmatch(r'[0-9]+', val):
            digits = val.lstrip('0') or '0'
            if len(digits) > 12:
                return -1
            delays.append(int(digits))
            continue
        if len(val) > 128 or not val.isascii():
            continue
        try:
            date = parsedate_to_datetime(val)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            delays.append(max(0, math.ceil(date.timestamp() - (time.time() if now is None else now))))
        except (ValueError, TypeError, OverflowError, OSError):
            continue
    return max(delays)


def retrieve(row, opener):
    """One bounded response, no automatic retry. Caller supplies transport."""
    d2.validate(row)
    req = urllib.request.Request(row['candidate_url'], headers={
        'User-Agent': d2.UA, 'Accept': 'image/jpeg', 'Accept-Encoding': 'identity'}, method='GET')
    try:
        with opener.open(req, timeout=10) as resp:
            if resp.status != 200 or resp.geturl() != row['candidate_url']:
                return ImageResult('unexpected_response')
            if resp.headers.get_content_type() != 'image/jpeg' or resp.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                return ImageResult('invalid_response')
            size = resp.headers.get('Content-Length')
            if size is not None and (not size.isdecimal() or int(size) > d2.MAX_BYTES):
                return ImageResult('invalid_length')
            body = resp.read(d2.MAX_BYTES + 1)
            if size is not None and len(body) != int(size):
                return ImageResult('invalid_length')
            status = d2.check_body(body, row['width_400'], row['height_400'])
            return ImageResult(status, body if status == 'verified_jpeg' else None)
    except urllib.error.HTTPError as exc:
        code = exc.code
        delay = retry_delay(exc.headers)
        exc.close()
        if code in (401, 403, 429) or 500 <= code <= 599:
            return ImageResult('upstream_blocked', retry_after=delay)
        return ImageResult('not_found') if code in (404, 410) else ImageResult('upstream_error', retry_after=delay)
    except (urllib.error.URLError, OSError, TimeoutError):
        return ImageResult('network_error')


class ImageCache:
    """Process-local bounded LRU; one admitted fetch; no queue or persistent files.
    Call from a worker, never the Android UI or an asynchronous event loop.
    No default transport. Fresh live identity authorization is a caller contract.
    """
    def __init__(self, opener, *, clock=time.monotonic, max_entries=64,
                 max_bytes=16*1024*1024, ttl=3600, negative_ttl=60,
                 spacing=2, cooldown=300, fetcher=None):
        if not (1 <= max_entries <= 64 and 1 <= max_bytes <= 16*1024*1024
                and 0 < ttl <= 3600 and 0 < negative_ttl <= 60
                and spacing >= 2 and cooldown >= 300):
            raise ValueError('Invalid cache bounds')
        self._opener, self._clock = opener, clock
        self._fetcher = fetcher if fetcher is not None else lambda row: retrieve(row, self._opener)
        self._max_entries, self._max_bytes = max_entries, max_bytes
        self._ttl, self._negative_ttl, self._spacing, self._cooldown = ttl, negative_ttl, spacing, cooldown
        self._entries = OrderedDict()
        self._bytes = 0
        self._lock = Lock()
        self._busy = False
        self._next = self._blocked = float('-inf')

    def _remove(self, key):
        result, _ = self._entries.pop(key)
        self._bytes -= len(result.body or b'')

    def _prune(self, now):
        for key, (_, expiry) in list(self._entries.items()):
            if now >= expiry:
                self._remove(key)

    def get(self, row):
        # All fields validated before lookup, even on a cache hit.
        row = dict(row)
        d2.validate(row)
        if type(row.get('image_id')) is not int or row['image_id'] <= 0:
            raise RuntimeError('Invalid image identity')
        key = tuple(row[k] for k in ('record_id','gtin14','off_code','serving_projection_sha256',
                                    'image_key','image_id','revision','width_400','height_400','candidate_url'))
        with self._lock:
            now = self._clock()
            self._prune(now)
            if key in self._entries:
                result, _ = self._entries[key]
                self._entries.move_to_end(key)
                return ImageResult('cache_hit', result.body) if result.body else ImageResult('cached_unavailable')
            if now < self._blocked:
                return ImageResult('cooldown')
            if self._busy:
                return ImageResult('busy')
            if now < self._next:
                return ImageResult('throttled')
            self._busy = True
        result = None
        try:
            result = self._fetcher(row)
            return result
        finally:
            with self._lock:
                now = self._clock()
                self._next = now + self._spacing
                self._busy = False
                if result is None or result.status in ('upstream_blocked','network_error','upstream_error','transport_timeout','transport_error'):
                    delay = result.retry_after if result is not None else 0
                    self._blocked = float('inf') if delay == -1 else now + max(self._cooldown, delay)
                elif result.body is None or len(result.body) <= self._max_bytes:
                    self._prune(now)
                    self._entries[key] = (result, now + (self._ttl if result.body else self._negative_ttl))
                    self._bytes += len(result.body or b'')
                    while len(self._entries) > self._max_entries or self._bytes > self._max_bytes:
                        self._remove(next(iter(self._entries)))

    def usage(self):
        """Aggregate memory occupancy only; no access history or identifiers."""
        with self._lock:
            self._prune(self._clock())
            return len(self._entries), self._bytes
