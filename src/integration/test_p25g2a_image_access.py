"""Offline policy checks; no real credentials or services."""
import unittest
from .image_access_policy import TOKEN_HEADER, local_test_allowed

TOKEN = 'a'*64  # synthetic only
HEADERS = [(TOKEN_HEADER, TOKEN.encode())]

class TestLocalGate(unittest.TestCase):
    def test_direct_loopback(self):
        for host in ('127.0.0.1','::1'):
            self.assertTrue(local_test_allowed(host,HEADERS,TOKEN))
    def test_non_loopback(self):
        for host in (None,'localhost','100.64.0.1','192.168.1.2'):
            self.assertFalse(local_test_allowed(host,HEADERS,TOKEN))
    def test_disabled_or_invalid_config(self):
        for token in (None,'','A'*64,'a'*63,'a'*64+'\n'):
            self.assertFalse(local_test_allowed('127.0.0.1',HEADERS,token))
    def test_missing_and_wrong(self):
        for headers in ([],[(TOKEN_HEADER,b'b'*64)],[(TOKEN_HEADER,b' a'*32)],[(TOKEN_HEADER,b'\xff'*64)]):
            self.assertFalse(local_test_allowed('127.0.0.1',headers,TOKEN))
    def test_duplicate(self):
        self.assertFalse(local_test_allowed('127.0.0.1',HEADERS+HEADERS,TOKEN))
    def test_forwarding_headers(self):
        for name in (b'Forwarded',b'x-forwarded-for',b'x-forwarded-proto',b'x-real-ip',b'via',b'tailscale-user-login'):
            self.assertFalse(local_test_allowed('127.0.0.1',HEADERS+[(name,b'fixture')],TOKEN))
    def test_other_headers(self):
        self.assertTrue(local_test_allowed('127.0.0.1',HEADERS+[(b'accept',b'image/jpeg')],TOKEN))

if __name__=='__main__': unittest.main()
