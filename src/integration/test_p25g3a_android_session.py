"""Offline Android rehearsal lifecycle tests. No actual photograph or network."""
import os
import unittest
from unittest.mock import Mock, patch
from . import phone_demo as demo, image_reviewed_https as r

class SessionTests(unittest.TestCase):
    def test_deadline(self):
        now=100_000_000_000
        self.assertTrue(r.within_session_deadline(None,now))
        self.assertTrue(r.within_session_deadline(str(now+1),now))
        self.assertTrue(r.within_session_deadline(str(now+r.MAX_SESSION_NS),now))
        for x in ('', '0', '-1', 'nan','1e12','9'*21,str(now),str(now-1),str(now+r.MAX_SESSION_NS+1)):
            self.assertFalse(r.within_session_deadline(x,now))
    def test_normal_env_strips_deadline(self):
        with patch.dict(os.environ,{r.DEADLINE_ENV:'123'}):
            self.assertNotIn(r.DEADLINE_ENV,demo.demo_env())
            self.assertNotIn(r.DEADLINE_ENV,demo.demo_env('mac.example.ts.net','a'*64))
    def test_masked_credential(self):
        with patch.object(demo.sys.stdin,'isatty',return_value=True),patch.object(demo.sys.stderr,'isatty',return_value=True),patch.object(demo.getpass,'getpass',return_value='ab'*32):
            self.assertEqual(demo.android_credential(),'ab'*32)
    def test_credential_rejected(self):
        with patch.object(demo.sys.stdin,'isatty',return_value=False),patch.object(demo.getpass,'getpass') as prompt:
            with self.assertRaises(demo.DemoError):demo.android_credential()
            prompt.assert_not_called()
        with patch.object(demo.sys.stdin,'isatty',return_value=True),patch.object(demo.sys.stderr,'isatty',return_value=True),patch.object(demo.getpass,'getpass',return_value='a'*64):
            with self.assertRaises(demo.DemoError):demo.android_credential()
    def test_expired_loop(self):
        api=Mock();serve=Mock()
        with patch.object(demo,'stop_requested',return_value=False),patch.object(demo.time,'monotonic_ns',return_value=100),patch.object(demo,'config') as config:
            demo.android_session_wait('session','mac.example.ts.net',api,serve,100)
            config.assert_not_called()
    def test_stop_loop(self):
        with patch.object(demo,'stop_requested',return_value=True),patch.object(demo,'config') as config:
            demo.android_session_wait('session','mac.example.ts.net',Mock(),Mock(),100)
            config.assert_not_called()
    def test_changed_proxy_or_child(self):
        host='mac.example.ts.net';api=Mock();serve=Mock();api.poll.return_value=None;serve.poll.return_value=None
        with patch.object(demo,'stop_requested',return_value=False),patch.object(demo.time,'monotonic_ns',return_value=10),patch.object(demo,'tailnet_host',return_value=host),patch.object(demo,'config',return_value={}):
            with self.assertRaises(demo.DemoError):demo.android_session_wait('session',host,api,serve,100)
        api.poll.return_value=1
        with patch.object(demo,'stop_requested',return_value=False),patch.object(demo.time,'monotonic_ns',return_value=10):
            with self.assertRaises(demo.DemoError):demo.android_session_wait('session',host,api,serve,100)
    def test_cli_dispatch(self):
        with patch.object(demo.sys,'argv',['phone_demo','start-android-reviewed-image','--metadata','/tmp/sample.json','--reviewed-source-notices']),patch.object(demo,'launch') as launch:
            self.assertEqual(demo.main(),0)
            launch.assert_called_once_with(image_fixture=True,review_metadata=demo.Path('/tmp/sample.json'),android_review=True)

if __name__=='__main__':unittest.main()
