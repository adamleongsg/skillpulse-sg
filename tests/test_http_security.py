
import io
import unittest

from email.message import Message
from unittest.mock import Mock, patch

import app


class HTTPBodySecurityTests(unittest.TestCase):

    def make_handler(
        self,
        raw=b'{}',
        lengths=None,
        security=('1',),
        content_type='application/json',
        transfer=(),
    ):
        handler = app.Handler.__new__(app.Handler)
        handler.headers = Message()
        handler.rfile = io.BytesIO(raw)
        handler.connection = Mock()
        handler.connection.gettimeout.return_value = None
        handler.close_connection = False

        if lengths is None:
            lengths = (str(len(raw)),)

        for value in lengths:
            handler.headers.add_header(
                'Content-Length', value
            )

        for value in security:
            handler.headers.add_header(
                'X-SkillPulse-Request', value
            )

        for value in transfer:
            handler.headers.add_header(
                'Transfer-Encoding', value
            )

        if content_type is not None:
            handler.headers.add_header(
                'Content-Type', content_type
            )

        return handler

    def assert_rejected(self, handler, status):
        with self.assertRaises(app.APIError) as error:
            handler.body()

        self.assertEqual(
            error.exception.status, status
        )

        self.assertTrue(handler.close_connection)

    def test_valid_json_body(self):
        handler = self.make_handler(
            raw=b'{"skills":"Python"}'
        )

        self.assertEqual(
            handler.body(),
            {'skills': 'Python'},
        )

        self.assertTrue(handler.close_connection)
        handler.connection.settimeout.assert_called_with(None)

    def test_maximum_allowed_body(self):
        raw = b'{}' + b' ' * 1_999_998
        handler = self.make_handler(raw=raw)

        self.assertEqual(handler.body(), {})
        handler.connection.settimeout.assert_called_with(None)

    def test_missing_or_duplicate_content_length(self):
        for lengths in ((), ('2', '2'), ('2', '3')):
            with self.subTest(lengths=lengths):
                handler = self.make_handler(
                    lengths=lengths
                )

                self.assert_rejected(handler, 400)

    def test_invalid_content_length(self):
        for value in (
            '0',
            '-1',
            '+2',
            'abc',
            '2, 2',
            '2000001',
            '99999999',
        ):
            with self.subTest(length=value):
                handler = self.make_handler(
                    lengths=(value,)
                )

                self.assert_rejected(handler, 413)

    def test_transfer_encoding_rejected(self):
        for encoding in ('chunked', 'gzip', 'identity'):
            with self.subTest(encoding=encoding):
                handler = self.make_handler(
                    transfer=(encoding,)
                )

                self.assert_rejected(handler, 400)

    def test_missing_or_invalid_security_header(self):
        for security in (
            (),
            ('0',),
            ('1', '1'),
            ('1', '0'),
        ):
            with self.subTest(security=security):
                handler = self.make_handler(
                    security=security
                )

                self.assert_rejected(handler, 403)

                self.assertEqual(
                    handler.rfile.tell(), 2
                )

    def test_invalid_content_type(self):
        for content_type in (
            None,
            'text/plain',
            'application/xml',
        ):
            with self.subTest(content_type=content_type):
                handler = self.make_handler(
                    content_type=content_type
                )

                self.assert_rejected(handler, 415)

    def test_invalid_json_body(self):
        handler = self.make_handler(
            raw=b'{"invalid":'
        )

        with self.assertRaises(ValueError):
            handler.body()

    def test_non_object_json_rejected(self):
        for raw in (
            b'[]',
            b'null',
            b'123',
            b'"Python"',
        ):
            with self.subTest(raw=raw):
                handler = self.make_handler(raw=raw)
                self.assert_rejected(handler, 400)

    def test_incomplete_request_body(self):
        handler = self.make_handler(
            raw=b'{}',
            lengths=('20',),
        )

        self.assert_rejected(handler, 400)
        handler.connection.settimeout.assert_called_with(None)

    def test_socket_read_timeout(self):
        handler = self.make_handler()
        handler.rfile = Mock()
        handler.rfile.read1.side_effect = TimeoutError

        self.assert_rejected(handler, 408)
        handler.connection.settimeout.assert_called_with(None)

    def test_absolute_body_deadline(self):
        handler = self.make_handler()
        handler.rfile = Mock()
        handler.rfile.read1.return_value = b'{'

        with patch(
            'app.time.monotonic',
            side_effect=[100.0, 100.0, 111.0],
        ):
            self.assert_rejected(handler, 408)

        handler.rfile.read1.assert_called_once_with(2)
        handler.connection.settimeout.assert_called_with(None)


if __name__ == '__main__':
    unittest.main()
