import os
import unittest
from email.message import Message
from unittest.mock import patch

from app import Handler


class TrustedProxyTests(unittest.TestCase):
    def test_headers_not_initialized(self):
        handler = Handler.__new__(Handler)
        handler.client_address = ('172.17.0.1', 12345)

        with patch.dict(os.environ, {
            'SKILLPULSE_ENV': 'azure',
            'SKILLPULSE_TRUSTED_PROXY_IP': '172.17.0.1',
        }):
            self.assertEqual(
                handler.client_ip(),
                '172.17.0.1'
            )

    def resolve_ip(self, peer, values, mode='azure',
                   trusted='172.17.0.1'):

        handler = Handler.__new__(Handler)
        handler.client_address = (peer, 12345)
        handler.headers = Message()

        for value in values:
            handler.headers.add_header('X-Real-IP', value)

        with patch.dict(os.environ, {
            'SKILLPULSE_ENV': mode,
            'SKILLPULSE_TRUSTED_PROXY_IP': trusted,
        }):
            return handler.client_ip()

    def test_trusted_proxy(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.1', ['203.0.113.10']
            ),
            '203.0.113.10'
        )

    def test_untrusted_proxy(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.50', ['203.0.113.10']
            ),
            '172.17.0.50'
        )

    def test_missing_header(self):
        self.assertEqual(
            self.resolve_ip('172.17.0.1', []),
            '172.17.0.1'
        )

    def test_invalid_header(self):
        self.assertEqual(
            self.resolve_ip('172.17.0.1', ['invalid']),
            '172.17.0.1'
        )

    def test_duplicate_headers(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.1',
                ['203.0.113.10', '203.0.113.20']
            ),
            '172.17.0.1'
        )

    def test_multiple_addresses(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.1',
                ['203.0.113.10, 203.0.113.20']
            ),
            '172.17.0.1'
        )

    def test_local_mode_ignores_header(self):
        self.assertEqual(
            self.resolve_ip(
                '127.0.0.1',
                ['203.0.113.10'],
                mode='local'
            ),
            '127.0.0.1'
        )

    def test_missing_proxy_configuration(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.1',
                ['203.0.113.10'],
                trusted=''
            ),
            '172.17.0.1'
        )

    def test_ipv6_client(self):
        self.assertEqual(
            self.resolve_ip(
                '172.17.0.1', ['2001:db8::10']
            ),
            '2001:db8::10'
        )


if __name__ == '__main__':
    unittest.main()
