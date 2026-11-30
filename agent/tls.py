"""TLS 1.2+, CA/hostname verification and exact peer certificate pinning."""
import hashlib
import hmac
import http.client
import os
import re
import ssl
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler


def normalize_pin(pin):
    value = pin.strip().lower().removeprefix('sha256:').replace(':', '')
    if not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ValueError('MMT_SERVER_CERT_SHA256 must be 64 hex characters')
    return value


def require_pin(url, pin=None):
    if urlsplit(url).scheme != 'https':
        return None
    raw = pin if pin is not None else os.getenv('MMT_SERVER_CERT_SHA256', '')
    if not raw:
        raise ValueError('HTTPS agent requires MMT_SERVER_CERT_SHA256')
    return normalize_pin(raw)


def pinned_context(cafile=None):
    context = ssl.create_default_context(cafile=cafile)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def verify_socket(sock, pin):
    actual = hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest()
    if not hmac.compare_digest(actual, pin):
        raise ssl.SSLCertVerificationError('OGK TLS certificate pin mismatch')


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, *, pin, context, **kwargs):
        self.expected_pin = pin
        super().__init__(host, context=context, **kwargs)

    def connect(self):
        super().connect()
        try:
            verify_socket(self.sock, self.expected_pin)
        except BaseException:
            self.close()
            raise


class PinnedHandler(HTTPSHandler):
    def __init__(self, context, pin):
        super().__init__(context=context)
        self.context, self.pin = context, pin

    def https_open(self, request):
        def create(host, **kwargs):
            return PinnedHTTPSConnection(host, pin=self.pin, context=self.context, **kwargs)
        return self.do_open(create, request)


def pinned_handler(context, pin):
    return PinnedHandler(context, pin) if pin else HTTPSHandler(context=context)


def pinned_websocket_connection(pin):
    from websockets.asyncio.client import ClientConnection

    class PinnedConnection(ClientConnection):
        async def handshake(self, *args, **kwargs):
            peer = self.transport.get_extra_info('ssl_object')
            if peer is None:
                raise ssl.SSLCertVerificationError('WSS transport is not TLS')
            try:
                verify_socket(peer, pin)
            except BaseException:
                self.transport.close()
                raise
            return await super().handshake(*args, **kwargs)

    return PinnedConnection
