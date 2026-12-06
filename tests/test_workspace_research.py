"""Offline contract tests; URL examples identify catalog entries, not live probes."""
import io
import socket
import unittest
from unittest.mock import patch

from app import workspace_research as r

URL = 'https://docs.python.org/3/tutorial/introduction.html'


class Wire:
    def __init__(self, response):
        self.stream = io.BytesIO(response)
        self.request = b''
        self.closed = False

    def recv_into(self, buf):
        return self.stream.readinto(buf)

    def sendall(self, data):
        self.request += data

    def settimeout(self, seconds):
        assert 0 < seconds <= r.TOTAL_SECONDS

    def close(self):
        self.closed = True


class ReaderTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket', 'getaddrinfo'):
            self.enterContext(patch.object(socket, name, side_effect=AssertionError('offline only')))

    def fetch(self, headers, body=b'', status=b'200 OK', **kwargs):
        wire = Wire(b'HTTP/1.1 ' + status + b'\r\n' + headers + b'\r\n\r\n' + body)
        self.wire = wire
        with patch.object(r, '_resolve', return_value=[]), patch.object(r, '_connect_tls', return_value=wire):
            try:
                return r.fetch_official_source(URL, network_enabled=True, **kwargs)
            finally:
                self.assertTrue(wire.closed)

    def test_no_implicit_enable(self):
        for kwargs in ({}, {'network_enabled': 1}, {'max_chars': True}, {'max_chars': 20001}):
            with self.subTest(kwargs=kwargs), self.assertRaises(r.ResearchError):
                r.fetch_official_source(URL, **kwargs)

    def test_catalog_only(self):
        for url in (URL.replace('https:', 'http:'), URL.replace('docs.', 'x.docs.'),
                    URL.replace('docs.', 'user@docs.'), URL.replace('.org/', '.org:444/'),
                    URL+'?', URL+'#', URL+'?q=value', URL+'/other', 'file:///example', 'x'*2049):
            with self.subTest(url=url), self.assertRaises(r.ResearchError):
                r.fetch_official_source(url, network_enabled=True)
        for host, path in r._DOCUMENTS:
            self.assertEqual(r._validate_url('https://' + host + path)[1:], (host, path))

    def test_dns_rejects_mixed_answer(self):
        records = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (ip, 443))
                   for ip in ('1.1.1.1', '127.0.0.1')]
        with patch.object(socket, 'getaddrinfo', return_value=records), self.assertRaisesRegex(r.ResearchError, 'dns_not_public'):
            r._resolve('docs.python.org', r.time.monotonic()+1)
        for ip in ('10.0.0.1', '::1', '169.254.1.1', '64:ff9b::1', 'ff02::1'):
            self.assertFalse(r._public_address(ip))

    def test_excerpt_and_request(self):
        html = b'<head><title> Guide </title></head><p>One <b>two</b></p><script>skip</script><i hidden>skip</i>'
        result = self.fetch(b'Content-Type: text/html', html, max_chars=5)
        self.assertEqual(result, dict(source_url=URL, title='Guide', excerpt='One t', content_type='text/html', bytes_read=len(html), truncated=True, untrusted_content=True))
        self.assertTrue(self.wire.request.startswith(b'GET /3/tutorial/introduction.html HTTP/1.1\r\n'))
        self.assertTrue(self.wire.request.endswith(b'\r\n\r\n'))
        self.assertNotRegex(self.wire.request, b'(?i)cookie|authorization|referer')

    def test_chunked_plain_text(self):
        self.assertEqual(self.fetch(b'Content-Type: text/plain\r\nTransfer-Encoding: chunked', b'3\r\nabc\r\n0\r\n\r\n')['excerpt'], 'abc')

    def test_redirect_not_followed(self):
        with self.assertRaisesRegex(r.ResearchError, 'redirect_not_allowed'):
            self.fetch(b'Location: '+URL.encode(), status=b'302 Found')

    def test_representation_guards(self):
        for header, body, error in ((b'', b'text', 'content_type_not_allowed'), (b'Content-Type: application/pdf', b'', 'content_type_not_allowed'),
                (b'Content-Type: text/plain\r\nContent-Encoding: gzip', b'', 'encoding_not_allowed'),
                (b'Content-Type: text/plain\r\nContent-Length: 8', b'short', 'incomplete_response'),
                (b'Content-Type: text/plain\r\nContent-Length: 1\r\nTransfer-Encoding: chunked', b'', 'ambiguous_headers'),
                (b'Content-Type: text/plain', b'x'*(r.MAX_BYTES+1), 'size_limit')):
            with self.subTest(header=header), self.assertRaisesRegex(r.ResearchError, error):
                self.fetch(header, body)

    def test_wire_and_deadline(self):
        with patch.object(r, 'MAX_WIRE_BYTES', 40), self.assertRaisesRegex(r.ResearchError, 'size_limit'):
            self.fetch(b'Content-Type: text/plain', b'abc')
        with patch.object(r.time, 'monotonic', side_effect=[0, 11]), self.assertRaisesRegex(r.ResearchError, 'time_limit'):
            self.fetch(b'Content-Type: text/plain', b'abc')
        self.assertEqual(self.wire.request, b'')
