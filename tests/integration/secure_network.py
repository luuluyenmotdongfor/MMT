"""End-to-end TLS, WebSocket and DNS policy checks using temporary local services."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from urllib.request import (
    HTTPSHandler,
    HTTPCookieProcessor,
    ProxyHandler,
    Request,
    build_opener,
)
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import dns.message
import dns.rcode
import dns.rrset
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
from agent.core import Agent
from agent.dns_proxy import DNSProxy, exchange
from agent.push import watch
from agent.main import sync_loop
from scripts.create_certificate import ensure_certificate
from tests.integration.pairing import Client, Lab, eventually
from tests.integration.enforcement import FakeActivity


class SecureLab(Lab):
    def __init__(self, directory):
        super().__init__(directory)
        self.ca, self.cert, self.key = ensure_certificate(
            self.directory / "tls", "192.168.1.20"
        )
        self.context = ssl.create_default_context(cafile=str(self.ca))
        self.environment['MMT_SERVER_CERT_SHA256'] = hashlib.sha256(
            x509.load_pem_x509_certificate(self.cert.read_bytes()).public_bytes(serialization.Encoding.DER)).hexdigest()
        os.environ['MMT_SERVER_CERT_SHA256'] = self.environment['MMT_SERVER_CERT_SHA256']
        self.parent = Client(f"https://127.0.0.1:{self.server_port}")
        self.parent.opener = build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=self.context),
            HTTPCookieProcessor(CookieJar()),
        )

    def start(self, name):
        assert name == "server"
        log = open(self.directory / "server.log", "ab")
        self.logs.append(log)
        self.processes[name] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "server.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.server_port),
                "--ssl-keyfile",
                str(self.key),
                "--ssl-certfile",
                str(self.cert),
                "--no-access-log",
            ],
            cwd=ROOT,
            env=self.environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        eventually(lambda: self.parent.call("/health"))


async def sockets(lab, token):
    uri = f"wss://127.0.0.1:{lab.server_port}/ws/agent"
    for headers in (
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer " + token, "Origin": "https://evil.test"},
    ):
        try:
            async with connect(
                uri, additional_headers=headers, ssl=lab.context, proxy=None
            ):
                raise AssertionError("Unauthorized websocket accepted")
        except InvalidStatus:
            pass
    async with connect(
        uri,
        additional_headers={"Authorization": "Bearer " + token},
        ssl=lab.context,
        proxy=None,
    ) as ws:
        assert json.loads(await asyncio.wait_for(ws.recv(), 2))["type"] == "sync"
        overview = lab.parent.call("/api/parent/overview")
        device = overview["devices"][0]["id"]
        lab.parent.call(
            f"/api/parent/devices/{device}/policy", "PUT", {"daily_minutes": 33}
        )
        assert json.loads(await asyncio.wait_for(ws.recv(), 2))["type"] == "sync"


async def live_agent_channel(lab, agent, device):
    wake = asyncio.Event()
    tasks = [
        asyncio.create_task(watch(agent, wake)),
        asyncio.create_task(sync_loop(agent, wake)),
    ]

    async def wait_for(predicate):
        for _ in range(80):
            if predicate():
                return
            await asyncio.sleep(0.05)
        raise AssertionError("Live agent channel timed out")

    try:
        await wait_for(lambda: agent.transport == "websocket")
        await asyncio.sleep(0.25)
        await asyncio.to_thread(
            lab.parent.call,
            f"/api/parent/devices/{device}/policy",
            "PUT",
            {"daily_minutes": 34},
        )
        await wait_for(lambda: agent.snapshot()["daily_seconds"] == 34 * 60)
        await asyncio.to_thread(lab.stop, "server")
        await wait_for(lambda: agent.transport == "heartbeat")
        await asyncio.to_thread(lab.start, "server")
        await wait_for(lambda: agent.transport == "websocket")
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def run(lab):
    lab.start("server")
    p = lab.parent
    p.csrf = p.call("/api/setup", "POST", {"password": "tls-test-password"})["csrf"]
    assert any(
        cookie.secure and cookie.has_nonstandard_attr("HttpOnly")
        for h in p.opener.handlers
        if isinstance(h, HTTPCookieProcessor)
        for cookie in h.cookiejar
    )
    try:
        Client(p.url).call("/health")
        raise AssertionError("Untrusted TLS certificate accepted")
    except OSError:
        pass
    with socket.create_connection(("127.0.0.1", lab.server_port), timeout=3) as sock:
        try:
            lab.context.wrap_socket(sock, server_hostname="wrong-host.test")
            raise AssertionError("TLS hostname mismatch accepted")
        except ssl.SSLCertVerificationError:
            pass
    try:
        p.opener.open(Request(p.url + "/health", headers={"Host": "evil.test"}))
        raise AssertionError("Untrusted Host accepted")
    except HTTPError as error:
        assert error.code == 400
    print(
        "PASS real HTTPS, trusted CA, hostname validation, Secure/HttpOnly cookie",
        flush=True,
    )

    code = p.pair_code("TLS Windows fixture")["code"]
    with patch.dict(os.environ, {"MMT_SERVER_CA": str(lab.ca)}):
        agent = Agent(
            lab.directory / "agent.sqlite3",
            p.url,
            mode="windows",
            activity=FakeActivity(),
        )
    agent.pair(code, True)
    with agent.db.connect() as c:
        identity = agent.get(c, "identity")
    token, device = identity["access_token"], identity["device_id"]
    asyncio.run(sockets(lab, token))
    agent.sync()
    assert agent.snapshot()["daily_seconds"] == 33 * 60
    print(
        "PASS authenticated WSS rejects wrong token/origin and pushes policy-change notification",
        flush=True,
    )
    asyncio.run(live_agent_channel(lab, agent, device))
    print(
        "PASS actual agent WebSocket watch wakes HTTP sync and reconnects after server restart",
        flush=True,
    )

    endpoint = f"/api/parent/devices/{device}/web-policy"
    p.call(
        endpoint,
        "PUT",
        {"enabled": True, "block_domains": ["denied.test"], "safe_search": True},
    )
    p.call(
        endpoint,
        "PUT",
        {"enabled": True, "block_domains": ["https://wrong.test"]},
        status=422,
    )
    p.call(
        endpoint,
        "PUT",
        {"enabled": True},
        headers={"X-CSRF-Token": "wrong"},
        status=403,
    )
    agent.sync()
    assert agent.web_policy()["block_domains"] == ["denied.test"]
    upstream = DNSProxy(lambda: {}, port=0)

    def answer(wire, tcp=False):
        q = dns.message.from_wire(wire)
        r = dns.message.make_response(q)
        r.answer.append(
            dns.rrset.from_text(q.question[0].name, 30, "IN", "A", "203.0.113.9")
        )
        return r.to_wire()

    upstream.answer = answer
    assert upstream.start()
    proxy = DNSProxy(agent.web_policy, port=0, upstream=("127.0.0.1", upstream.port))
    assert proxy.start()
    agent.dns = proxy
    try:
        for tcp in (False, True):
            r = exchange(
                dns.message.make_query("denied.test", "A"),
                ("127.0.0.1", proxy.port),
                tcp=tcp,
            )
            assert r.rcode() == dns.rcode.NXDOMAIN
        agent.sync()
        state = p.call("/api/parent/overview")["devices"][0]
        assert (
            state["dns_status"]["running"] and state["dns_status"]["port"] == proxy.port
        )
        lab.stop("server")
        assert (
            exchange(
                dns.message.make_query("denied.test", "A"), ("127.0.0.1", proxy.port)
            ).rcode()
            == dns.rcode.NXDOMAIN
        )
        assert (
            exchange(
                dns.message.make_query("allowed.test", "A"), ("127.0.0.1", proxy.port)
            )
            .answer[0][0]
            .address
            == "203.0.113.9"
        )
        lab.start("server")
        agent.sync()
        assert not agent.error, agent.error
    finally:
        proxy.close()
        upstream.close()
    print(
        "PASS HTTPS DNS-policy validation/sync, real UDP/TCP filtering, status, offline cache and restart",
        flush=True,
    )
    print(
        "0.6 network checks passed (4 groups; local fixture upstream, no OS DNS changes).",
        flush=True,
    )


def main():
    with tempfile.TemporaryDirectory(prefix="mmt-v06-") as directory:
        lab = SecureLab(directory)
        try:
            run(lab)
            return 0
        except Exception as error:
            print(f"FAIL: {type(error).__name__}: {error}", file=sys.stderr)
            # Show bounded server diagnostics; fixtures contain no user data.
            log = lab.directory / "server.log"
            if log.exists():
                print(log.read_text(errors="replace")[-3000:], file=sys.stderr)
            return 1
        finally:
            lab.close()


if __name__ == "__main__":
    raise SystemExit(main())
