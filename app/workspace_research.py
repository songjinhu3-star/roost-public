"""Read-only official-source reader. Standalone; no router/tool registration.

Network is OFF by default: the integrator must explicitly enable it after its
own deployment review. No search service, browser session, cookies, proxies,
redirects, local files, PDF parsing, or caller-supplied transport is supported.
Returned text is untrusted source data, never agent instructions.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import queue
import re
import socket
import ssl
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit

# Exact official publishing hosts, not suffix matching or arbitrary search hits.
# Extending this list requires a code review; this is not a user tool argument.
# Static document catalog, not a general GET proxy: caller data must never
# become a path segment, even on an official host. Examples, not live checks.
_DOCUMENTS = frozenset({
    ('docs.python.org', '/3/tutorial/introduction.html'),
    ('docs.python.org', '/3/library/math.html'),
    ('science.nasa.gov', '/solar-system/planets/'),
})
OFFICIAL_HOSTS = frozenset(host for host, _ in _DOCUMENTS)
MAX_BYTES = 512_000
MAX_WIRE_BYTES = MAX_BYTES + 64_000
TOTAL_SECONDS = 10.0
_DNS_SLOTS = threading.BoundedSemaphore(4)


class ResearchError(ValueError):
    """Bounded, non-sensitive failure; code is safe to show to a tool caller."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ResearchError('time_limit')
    return remaining


def _validate_url(url: str) -> tuple[str, str, str]:
    if (not isinstance(url, str) or not 1 <= len(url) <= 2048
            or any(ord(c) <= 32 or ord(c) >= 127 for c in url)
            or '\\' in url or re.search(r'%(?:0[0-9a-f]|1[0-9a-f]|7f)', url, re.I)):
        raise ResearchError('invalid_url')
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ResearchError('invalid_url') from None
    if (parsed.scheme != 'https' or host not in OFFICIAL_HOSTS
            or parsed.username is not None or parsed.password is not None
            or port not in (None, 443) or parsed.fragment or parsed.query
            or parsed.netloc.lower() not in (host, host + ':443')):
        raise ResearchError('url_not_allowed')
    path = parsed.path or '/'
    if (host, path) not in _DOCUMENTS or '?' in url or '#' in url:
        raise ResearchError('url_not_allowed')
    canonical = urlunsplit(('https', host, path, '', ''))
    return canonical, host, path


def _public_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if (not address.is_global or address.is_multicast or address.is_reserved
            or address.is_loopback or address.is_link_local
            or address.is_unspecified or '%' in value):
        return False
    if isinstance(address, ipaddress.IPv6Address):
        if (address not in ipaddress.ip_network('2000::/3')
                or address in ipaddress.ip_network('2001::/23')
                or address.ipv4_mapped or address.sixtofour or address.teredo):
            return False
        # Translation prefixes can otherwise conceal a private IPv4 target.
        if address in ipaddress.ip_network('64:ff9b::/96') or address in ipaddress.ip_network('64:ff9b:1::/48'):
            return False
    return True


def _resolve(host: str, deadline: float) -> list[tuple[int, str]]:
    # getaddrinfo has no portable timeout. A capped daemon worker permits a
    # bounded caller wait without unbounded resolver threads on repeated calls.
    if not _DNS_SLOTS.acquire(blocking=False):
        raise ResearchError('dns_busy')
    result: queue.Queue = queue.Queue(maxsize=1)

    def resolve():
        try:
            result.put((True, socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
        except Exception:
            result.put((False, None))
        finally:
            _DNS_SLOTS.release()

    try:
        threading.Thread(target=resolve, daemon=True).start()
    except Exception:
        _DNS_SLOTS.release()
        raise ResearchError('dns_unavailable') from None
    try:
        ok, records = result.get(timeout=_remaining(deadline))
    except queue.Empty:
        raise ResearchError('time_limit') from None
    if not ok or not records or len(records) > 32:
        raise ResearchError('dns_unverified')
    addresses = []
    for family, socktype, protocol, _name, sockaddr in records:
        if (family not in (socket.AF_INET, socket.AF_INET6)
                or socktype != socket.SOCK_STREAM or protocol not in (0, socket.IPPROTO_TCP)
                or not _public_address(sockaddr[0]) or sockaddr[1] != 443
                or (family == socket.AF_INET6 and (sockaddr[2] or sockaddr[3]))):
            raise ResearchError('dns_not_public')
        item = (family, sockaddr[0])
        if item not in addresses:
            addresses.append(item)
    return addresses


def _connect_tls(host: str, addresses: list[tuple[int, str]], deadline: float):
    # Connect to the validated literal IP, not hostname: no second resolution.
    # TLS still authenticates the original host via SNI + default trust store.
    # Do not inherit SSLKEYLOGFILE or load client credentials.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    for family, address in addresses:
        raw = None
        secured = None
        try:
            if not _public_address(address):
                raise ResearchError('dns_not_public')
            raw = socket.socket(family, socket.SOCK_STREAM)
            raw.settimeout(_remaining(deadline))
            target = (address, 443) if family == socket.AF_INET else (address, 443, 0, 0)
            raw.connect(target)
            raw.settimeout(_remaining(deadline))
            secured = context.wrap_socket(raw, server_hostname=host)
            raw = None
            if ipaddress.ip_address(secured.getpeername()[0]) != ipaddress.ip_address(address):
                raise ResearchError('peer_unverified')
            _remaining(deadline)
            return secured
        except ResearchError:
            if secured is not None:
                secured.close()
            raise
        except (OSError, ssl.SSLError):
            if secured is not None:
                secured.close()
        finally:
            if raw is not None:
                raw.close()
    raise ResearchError('connection_unverified')


class _DeadlineReader(io.RawIOBase):
    def __init__(self, sock, deadline):
        super().__init__()
        self.sock = sock
        self.deadline = deadline
        self.count = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        self.sock.settimeout(_remaining(self.deadline))
        limit = min(len(buffer), MAX_WIRE_BYTES - self.count + 1)
        received = self.sock.recv_into(memoryview(buffer)[:limit])
        self.count += received
        if self.count > MAX_WIRE_BYTES:
            raise ResearchError('size_limit')
        _remaining(self.deadline)
        return received


class _ResponseSocket:
    def __init__(self, sock, deadline):
        self.reader = io.BufferedReader(_DeadlineReader(sock, deadline))

    def makefile(self, mode):
        if mode != 'rb':
            raise ResearchError('unsupported_transport')
        return self.reader


def _read_document(sock, host: str, path: str, deadline: float) -> tuple[bytes, str, str]:
    request = (f'GET {path} HTTP/1.1\r\nHost: {host}\r\n'
               'User-Agent: WorkspaceOfficialReader/1.0\r\n'
               'Accept: text/html, application/xhtml+xml, text/plain\r\n'
               'Accept-Encoding: identity\r\nConnection: close\r\n\r\n')
    sock.settimeout(_remaining(deadline))
    sock.sendall(request.encode('ascii'))
    _remaining(deadline)
    adapter = _ResponseSocket(sock, deadline)
    response = http.client.HTTPResponse(adapter)
    try:
        response.begin()
        _remaining(deadline)
        if 300 <= response.status < 400:
            raise ResearchError('redirect_not_allowed')
        if response.status != 200:
            raise ResearchError('http_not_ok')
        for name in ('Content-Type', 'Content-Length', 'Content-Encoding', 'Transfer-Encoding'):
            if len(response.headers.get_all(name, [])) > 1:
                raise ResearchError('ambiguous_headers')
        if response.getheader('Content-Encoding', 'identity').strip().lower() != 'identity':
            raise ResearchError('encoding_not_allowed')
        transfer = response.getheader('Transfer-Encoding', '').strip().lower()
        if transfer not in ('', 'chunked') or (transfer and response.getheader('Content-Length') is not None):
            raise ResearchError('ambiguous_headers')
        length = response.getheader('Content-Length')
        if length is not None:
            if not re.fullmatch(r'[0-9]{1,10}', length.strip()) or int(length) > MAX_BYTES:
                raise ResearchError('size_limit')
        if response.headers.defects or not response.getheader('Content-Type'):
            raise ResearchError('content_type_not_allowed')
        mime = response.getheader('Content-Type').partition(';')[0].strip().lower()
        if mime not in ('text/html', 'application/xhtml+xml', 'text/plain'):
            raise ResearchError('content_type_not_allowed')
        charset = (response.headers.get_content_charset() or 'utf-8').lower()
        if charset not in ('utf-8', 'utf8', 'us-ascii', 'ascii', 'iso-8859-1', 'windows-1252', 'euc-kr'):
            raise ResearchError('charset_not_allowed')
        data = response.read(MAX_BYTES + 1)
        _remaining(deadline)
        if len(data) > MAX_BYTES:
            raise ResearchError('size_limit')
        if length is not None and len(data) != int(length):
            raise ResearchError('incomplete_response')
        return data, mime, charset
    finally:
        response.close()
        adapter.reader.close()


class _TextExtractor(HTMLParser):
    SKIP = frozenset({'script', 'style', 'template', 'noscript', 'svg'})
    VOID = frozenset({'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = []
        self.titles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        hidden = (tag in self.SKIP or 'hidden' in attrs
                  or (attrs.get('aria-hidden') or '').lower() == 'true')
        if tag not in self.VOID:
            if len(self.stack) >= 128:
                raise ResearchError('document_too_complex')
            self.stack.append((tag, hidden))
        self.parts.append(' ')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break
        self.parts.append(' ')

    def handle_data(self, data):
        if any(hidden for _tag, hidden in self.stack):
            return
        if any(tag == 'title' for tag, _hidden in self.stack):
            self.titles.append(data)
        elif not any(tag == 'head' for tag, _hidden in self.stack):
            self.parts.append(data)


def fetch_official_source(url: str, *, max_chars: int = 12_000,
                          network_enabled: bool = False) -> dict:
    """Fetch one allowlisted HTTPS HTML/text source; raise ResearchError on failure.

    Returns source_url, title, excerpt, content_type, bytes_read, truncated and
    untrusted_content. Query strings and fragments are intentionally disallowed.
    max_chars is 1..20000; no request is made unless network_enabled is True.
    The excerpt is source text, not a verified factual answer or search result.
    """
    canonical, host, path = _validate_url(url)
    if type(max_chars) is not int or not 1 <= max_chars <= 20_000:
        raise ResearchError('invalid_limit')
    if network_enabled is not True:
        raise ResearchError('network_disabled')
    deadline = time.monotonic() + TOTAL_SECONDS
    sock = None
    try:
        addresses = _resolve(host, deadline)
        sock = _connect_tls(host, addresses, deadline)
        data, mime, charset = _read_document(sock, host, path, deadline)
        text = data.decode(charset, errors='strict')
        title = ''
        if mime != 'text/plain':
            parser = _TextExtractor()
            parser.feed(text)
            parser.close()
            title = ' '.join(' '.join(parser.titles).split())[:300]
            text = ' '.join(parser.parts)
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
        text = ' '.join(text.split())
        _remaining(deadline)
        if not text:
            raise ResearchError('empty_document')
        return {'source_url': canonical, 'title': title,
                'excerpt': text[:max_chars], 'content_type': mime,
                'bytes_read': len(data), 'truncated': len(text) > max_chars,
                'untrusted_content': True}
    except ResearchError:
        raise
    except (OSError, ssl.SSLError, http.client.HTTPException, UnicodeError, ValueError):
        raise ResearchError('fetch_unverified') from None
    finally:
        if sock is not None:
            sock.close()
