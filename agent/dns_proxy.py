"""Loopback DNS proxy with real UDP/TCP sockets; never changes OS DNS settings.

dnspython parses DNS records; socket code below handles transport/framing.
No domain history is retained. Counters contain only aggregate outcomes.
"""
import ipaddress
import secrets
import socket
import socketserver
import struct
import threading
import time

import dns.exception
import dns.flags
import dns.message
import dns.opcode
import dns.rcode
import dns.rdataclass
import dns.rdatatype
import dns.rrset

from shared.web import decision, safe_target


def read_exact(sock, length):
    data = bytearray()
    while len(data) < length:
        part = sock.recv(length-len(data))
        if not part:
            raise OSError("DNS TCP stream ended early")
        data.extend(part)
    return bytes(data)


def exchange(query, address, tcp=False, timeout=2):
    """Use a random ID and connected UDP source validation; TCP on truncation."""
    upstream = dns.message.from_wire(query.to_wire())
    upstream.id = secrets.randbelow(65536)
    payload = upstream.to_wire()
    family = socket.AF_INET6 if ipaddress.ip_address(address[0]).version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect(address)
        if tcp:
            sock.sendall(struct.pack("!H", len(payload))+payload)
            size = struct.unpack("!H", read_exact(sock, 2))[0]
            wire = read_exact(sock, size)
        else:
            sock.send(payload)
            wire = sock.recv(65535)
    response = dns.message.from_wire(wire)
    if not upstream.is_response(response):
        raise OSError("Invalid DNS upstream response identity")
    if not tcp and response.flags & dns.flags.TC:
        return exchange(query, address, tcp=True, timeout=timeout)
    response.id = query.id
    return response


class LimitedThreads(socketserver.ThreadingMixIn):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request, client_address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.capacity.release()

    def handle_error(self, request, client_address):
        pass  # Do not log queried domains or packet contents.


class UDPServer(LimitedThreads, socketserver.UDPServer):
    max_packet_size = 65535


class TCPServer(LimitedThreads, socketserver.TCPServer):
    pass


class UDPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        wire, sock = self.request
        response = self.server.proxy.answer(wire)
        if response:
            sock.sendto(response, self.client_address)


class TCPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        # Bounded persistent connection; TCP DNS uses a two-byte network-order length.
        for _ in range(16):
            try:
                size = struct.unpack("!H", read_exact(self.request, 2))[0]
                if size < 12:
                    return
                response = self.server.proxy.answer(read_exact(self.request, size), tcp=True)
                if not response:
                    return
                self.request.sendall(struct.pack("!H", len(response))+response)
            except (OSError, dns.exception.DNSException):
                return


class DNSProxy:
    def __init__(self, policy, port=53, upstream=("1.1.1.1", 53), on_block=None, on_query=None, local_datetime=None):
        self.policy, self.port, self.upstream = policy, int(port), upstream
        self.on_block = on_block
        self.on_query = on_query
        self.local_datetime = local_datetime
        ipaddress.ip_address(upstream[0])
        if upstream[0] in ("127.0.0.1", "::1") and upstream[1] == port and port != 0:
            raise ValueError("DNS upstream cannot point to this listener")
        self.servers, self.threads = [], []
        self.error, self.running = "", False
        self.guard = threading.Lock()
        self.counts = {"allowed": 0, "blocked": 0, "rewritten": 0, "errors": 0}

    def start(self):
        try:
            udp = UDPServer(("127.0.0.1", self.port), UDPHandler)
            self.servers.append(udp)
            self.port = udp.server_address[1]
            self.servers.append(TCPServer(("127.0.0.1", self.port), TCPHandler))
            capacity = threading.BoundedSemaphore(32)
            for server in self.servers:
                server.proxy, server.capacity = self, capacity
                thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
                thread.start()
                self.threads.append(thread)
            self.running = True
        except OSError:
            self.error = f"Không mở được DNS UDP/TCP 127.0.0.1:{self.port}; có thể cổng đã được dùng."
            for server in self.servers:
                server.server_close()
            self.servers = []
        return self.running

    def close(self):
        for server in self.servers:
            server.shutdown()
            server.server_close()
        for thread in self.threads:
            thread.join(timeout=2)
        self.running = False

    def status(self):
        with self.guard:
            return {"running": self.running, "port": self.port, "error": self.error, **self.counts,
                    "scope": "Chỉ lọc truy vấn gửi tới proxy; chưa tự đổi DNS của Windows."}

    def count(self, field):
        with self.guard:
            self.counts[field] += 1

    def answer(self, wire, tcp=False):
        try:
            query = dns.message.from_wire(wire)
        except (dns.exception.DNSException, ValueError):
            self.count("errors")
            return None
        if query.flags & dns.flags.QR:
            self.count("errors")
            return None
        response = dns.message.make_response(query)
        response.flags |= dns.flags.RA
        try:
            if query.flags & dns.flags.QR or query.opcode() != dns.opcode.QUERY or len(query.question) != 1:
                response.set_rcode(dns.rcode.FORMERR)
            else:
                question = query.question[0]
                if question.rdclass != dns.rdataclass.IN or question.rdtype in (dns.rdatatype.AXFR, dns.rdatatype.IXFR, dns.rdatatype.ANY):
                    response.set_rcode(dns.rcode.REFUSED)
                else:
                    name, policy = question.name.to_text().rstrip(".").lower(), self.policy()
                    if self.on_query:
                        try:
                            self.on_query(name)
                        except (ValueError, KeyError):
                            pass
                    at = self.local_datetime() if self.local_datetime else None
                    action, reason = decision(name, policy, at)
                    target = safe_target(name, policy)
                    if action == "block":
                        response.set_rcode(dns.rcode.NXDOMAIN)
                        self.count("blocked")
                        if self.on_block:
                            self.on_block(name, reason, policy.get('actor', 'Phụ huynh'))
                    elif target:
                        # Hide HTTPS/SVCB address hints which could bypass the rewritten A/AAAA.
                        if question.rdtype in (dns.rdatatype.A, dns.rdatatype.AAAA, dns.rdatatype.CNAME):
                            response.answer.append(dns.rrset.from_text(name+".", 30, "IN", "CNAME", target+"."))
                            if question.rdtype != dns.rdatatype.CNAME:
                                mapped = exchange(dns.message.make_query(target, question.rdtype), self.upstream)
                                if mapped.rcode() != dns.rcode.NOERROR:
                                    raise OSError("SafeSearch target unavailable")
                                response.answer.extend(mapped.answer)
                        self.count("rewritten")
                    else:
                        response = exchange(query, self.upstream, tcp=tcp)
                        # Block aliases pointing into a denied domain too.
                        if any(decision(item.target.to_text(), policy, at)[0] == "block"
                               for rrset in response.answer if rrset.rdtype == dns.rdatatype.CNAME for item in rrset):
                            response = dns.message.make_response(query)
                            response.set_rcode(dns.rcode.NXDOMAIN)
                            self.count("blocked")
                            if self.on_block:
                                self.on_block(name, 'alias', policy.get('actor', 'Phụ huynh'))
                        else:
                            self.count("allowed")
        except (OSError, ValueError, dns.exception.DNSException):
            response = dns.message.make_response(query)
            response.set_rcode(dns.rcode.SERVFAIL)
            self.count("errors")
        response.flags |= dns.flags.RA
        response.flags &= ~dns.flags.AD  # This proxy does not validate DNSSEC.
        if tcp:
            return response.to_wire(max_size=65535)
        size = max(512, min(1232, query.payload or 512))
        return response.to_wire(max_size=size, prefer_truncation=True)
