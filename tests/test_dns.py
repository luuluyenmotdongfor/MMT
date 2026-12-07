import socket
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
import dns.flags
import dns.message
import dns.rcode
import dns.rrset
from pydantic import ValidationError
from shared.web import WebPolicy, decision, default_web_policy, domain_name, safe_target
from agent.dns_proxy import DNSProxy, exchange


class DomainTests(unittest.TestCase):
    def test_domain_normalization(self):
        self.assertEqual(domain_name(" WWW.Example.COM. "), "www.example.com")
        self.assertTrue(domain_name("tiếngviệt.vn").startswith("xn--"))
        for bad in ("https://example.com", "*.example.com", "127.0.0.1", "example.com/path", "localhost", "x..com"):
            with self.assertRaises(ValueError): domain_name(bad)

    def test_suffix_boundary_and_allowlist_precedence(self):
        policy=WebPolicy(enabled=True,block_domains=["example.com"],allow_domains=["learn.example.com"]).model_dump()
        self.assertEqual(decision("child.example.com",policy)[0],"block")
        self.assertEqual(decision("badexample.com",policy)[0],"allow")
        self.assertEqual(decision("learn.example.com",policy)[0],"allow")

    def test_allowlist_mode_and_category_schedule(self):
        policy=WebPolicy(enabled=True,default_action="block",categories=[{"category":"education","action":"allow","domains":["school.test"]},
            {"category":"social","action":"schedule","domains":["social.test"]}],
            limited_schedule={"enabled":True,"windows":[{"days":[0],"start":600,"end":660}]}).model_dump()
        self.assertEqual(decision("school.test",policy)[0],"allow")
        self.assertEqual(decision("other.test",policy)[0],"block")
        self.assertEqual(decision("social.test",policy,datetime(2026,11,2,3,30,tzinfo=timezone.utc))[0],"allow")
        self.assertEqual(decision("social.test",policy,datetime(2026,11,2,4,0,tzinfo=timezone.utc))[0],"block")

    def test_category_duplicate_and_nonbool_refused(self):
        with self.assertRaises(ValidationError): WebPolicy(enabled="true")
        with self.assertRaises(ValidationError): WebPolicy(categories=[{"category":"adult"},{"category":"adult"}])
        with self.assertRaises(ValidationError): WebPolicy(categories=[{"category":"social","action":"schedule"}])

    def test_safe_targets_exact_hosts_only(self):
        p={"enabled":True,"safe_search":True,"youtube_restricted":True}
        self.assertEqual(safe_target("www.google.com",p),"forcesafesearch.google.com")
        self.assertEqual(safe_target("m.youtube.com",p),"restrict.youtube.com")
        for host in ("youtube.com","s.ytimg.com","www.google.com.evil.test"):
            self.assertIsNone(safe_target(host,p))


class SocketDNSTests(unittest.TestCase):
    def setUp(self):
        self.requests=[]
        upstream=DNSProxy(lambda:{},port=0)
        def answer(wire,tcp=False):
            q=dns.message.from_wire(wire);self.requests.append((q.question[0].name.to_text(),tcp))
            r=dns.message.make_response(q);r.flags|=dns.flags.RA
            name=q.question[0].name.to_text()
            if name=="truncated.test." and not tcp:r.flags|=dns.flags.TC
            elif name=="wrong-id.test.":r.id=(r.id+1)%65536
            elif name=="alias.test.":r.answer.append(dns.rrset.from_text(name,30,"IN","CNAME","denied.test."))
            elif q.question[0].rdtype==28:r.answer.append(dns.rrset.from_text(name,30,"IN","AAAA","2001:db8::1"))
            else:r.answer.append(dns.rrset.from_text(name,30,"IN","A","203.0.113.8"))
            return r.to_wire()
        upstream.answer=answer;self.assertTrue(upstream.start());self.addCleanup(upstream.close)
        self.policy={"enabled":True,"block_domains":["denied.test"]}
        self.proxy=DNSProxy(lambda:self.policy,port=0,upstream=("127.0.0.1",upstream.port))
        self.assertTrue(self.proxy.start());self.addCleanup(self.proxy.close)

    def ask(self,name,tcp=False,rdtype="A"):
        return exchange(dns.message.make_query(name,rdtype),("127.0.0.1",self.proxy.port),tcp=tcp)

    def test_real_udp_and_tcp_allow_and_block(self):
        for tcp in (False,True):
            self.assertEqual(self.ask("ok.test",tcp).answer[0][0].address,"203.0.113.8")
            self.assertEqual(self.ask("denied.test",tcp).rcode(),dns.rcode.NXDOMAIN)
        self.assertFalse(any(name=="denied.test." for name,_ in self.requests))

    def test_udp_truncation_retries_tcp(self):
        self.assertEqual(self.ask("truncated.test").rcode(),dns.rcode.NOERROR)
        self.assertIn(("truncated.test.",False),self.requests)
        self.assertIn(("truncated.test.",True),self.requests)

    def test_default_catalog_over_udp_and_tcp(self):
        self.policy = default_web_policy("7-11")
        schools = "mit.edu stanford.edu harvard.edu yale.edu princeton.edu columbia.edu cornell.edu berkeley.edu caltech.edu cmu.edu ox.ac.uk cam.ac.uk ed.ac.uk ucl.ac.uk imperial.ac.uk toronto.edu ubc.ca mcgill.ca nus.edu.sg ntu.edu.sg".split()
        blocked = [f"games-{i:03d}.example" for i in range(1, 26)]
        blocked += [f"sub.age-inappropriate-{i:03d}.example" for i in range(1, 26)]
        for tcp in (False, True):
            for name in schools:
                with self.subTest(name=name, tcp=tcp):
                    self.assertEqual(self.ask(name, tcp).answer[0][0].address, "203.0.113.8")
            for name in blocked:
                with self.subTest(name=name, tcp=tcp):
                    self.assertEqual(self.ask(name, tcp).rcode(), dns.rcode.NXDOMAIN)
        self.assertEqual({name.rstrip(".") for name, _ in self.requests}, set(schools))

    def test_mismatching_upstream_response_fails(self):
        self.assertEqual(self.ask("wrong-id.test").rcode(),dns.rcode.SERVFAIL)

    def test_blocked_alias_and_ipv6(self):
        self.assertEqual(self.ask("alias.test").rcode(),dns.rcode.NXDOMAIN)
        self.assertEqual(self.ask("ok.test",rdtype="AAAA").answer[0][0].address,"2001:db8::1")

    def test_safesearch_and_youtube_return_cname_and_target_address(self):
        self.policy.update(safe_search=True,youtube_restricted=True)
        r=self.ask("www.google.com")
        self.assertEqual(r.answer[0][0].target.to_text(),"forcesafesearch.google.com.")
        self.assertEqual(r.answer[1][0].address,"203.0.113.8")
        self.assertEqual(self.ask("m.youtube.com",rdtype="AAAA").answer[0][0].target.to_text(),"restrict.youtube.com.")
        self.assertEqual(self.ask("www.google.com",rdtype="HTTPS").answer,[])

    def test_policy_change_takes_effect_without_proxy_restart(self):
        self.policy["block_domains"]=["ok.test"]
        self.assertEqual(self.ask("ok.test").rcode(),dns.rcode.NXDOMAIN)
        self.policy["enabled"]=False
        self.assertEqual(self.ask("ok.test").rcode(),dns.rcode.NOERROR)

    def test_bad_wire_refused_queries_and_no_domain_history(self):
        self.assertIsNone(self.proxy.answer(b"invalid"))
        reply = dns.message.make_response(dns.message.make_query("ok.test", "A"))
        self.assertIsNone(self.proxy.answer(reply.to_wire()))
        self.assertEqual(self.ask("ok.test",rdtype="AXFR").rcode(),dns.rcode.REFUSED)
        self.assertNotIn("domains",self.proxy.status())
        self.assertNotIn("ok.test",str(self.proxy.status()))

    def test_port_conflict_keeps_existing_proxy_alive(self):
        occupied=DNSProxy(lambda:{},port=self.proxy.port)
        self.assertFalse(occupied.start())
        self.assertTrue(occupied.error)
        self.assertEqual(self.ask("ok.test").rcode(),dns.rcode.NOERROR)
