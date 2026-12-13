import json,unittest
from datetime import datetime,timezone
from crawler_verify import SOURCES,CLAIMS,UNSUPPORTED,parse_prefixes,render,parse_line,summary
NOW=datetime(2026,12,13,8,30,tzinfo=timezone.utc)
STAMP="20261213T083000Z"
def document(*prefixes):
    return json.dumps({"creationTime":"2026-12-13T00:00:00Z","prefixes":[{("ipv6Prefix" if ":" in p else "ipv4Prefix"):p} for p in prefixes]}).encode()
def fixture():
    # Synthetic test fixture, never used for deployment or any network request.
    return {k:{"available":True,"ranges":("192.0.2.0/24","2001:db8::/32"),"source_url":url,"scope":scope} for k,(url,scope) in SOURCES.items()}
class Tests(unittest.TestCase):
    def test_strict_prefixes(self):
        ranges,n,created=parse_prefixes(document("8.8.8.0/25","8.8.8.128/25","2001:4860:4801:10::/64"))
        self.assertEqual(n,3)
        self.assertEqual(ranges,("8.8.8.0/24","2001:4860:4801:10::/64"))
        self.assertEqual(created,"2026-12-13T00:00:00Z")
    def test_reject_invalid_ranges(self):
        for p in ("0.0.0.0/0","10.0.0.0/8","192.0.2.0/24","8.8.8.1/24","8.8.8.8","8.8.8.0/24; include x"):
            with self.assertRaises((ValueError,TypeError)):parse_prefixes(document(p))
    def test_wrong_family(self):
        with self.assertRaises(ValueError):parse_prefixes(b'{"prefixes":[{"ipv6Prefix":"8.8.8.0/24"}]}')
    def test_empty_and_schema(self):
        for v in (b"{}",b'{"prefixes":[]}',b'{"prefixes":[{"a":"8.8.8.0/24"}]}',b'{"prefixes":[{"ipv4Prefix":"8.8.8.0/24","x":"y"}]}'):
            with self.assertRaises(ValueError):parse_prefixes(v)
    def test_freshness_and_failed_source(self):
        s=fixture();s["google"]={"available":False,"ranges":(),"source_url":SOURCES["google"][0],"scope":"provider_range_match"}
        c=render(s,NOW).decode()
        self.assertIn("2026-12-13 1;",c);self.assertIn("2026-12-14 1;",c)
        self.assertNotIn("2026-12-15 1;",c)
        self.assertIn("map $synapt_cv_day $synapt_cv_fresh_google {\n    default 0;\n}",c)
        self.assertIn("default source_unavailable;",c)
    def test_no_access_control_or_raw_ip_log(self):
        c=render(fixture(),NOW).decode()
        self.assertIn("geo $realip_remote_addr",c)
        line=next(l for l in c.splitlines() if l.startswith("log_format"))
        self.assertNotIn("$remote_addr",line);self.assertNotIn("$realip_remote_addr",line);self.assertNotIn("$http_user_agent",line)
        self.assertNotIn("deny ",c);self.assertNotIn("allow ",c)
        self.assertNotIn("proxy_set_header",c)
    def test_scope_and_claims(self):
        c=render(fixture(),NOW).decode()
        self.assertIn('"1:1" provider_range_match;',c)
        self.assertIn('"1:1" range_match;',c)
        for claim,src in CLAIMS.items():self.assertIn(claim+" $synapt_cv_result_"+src+";",c)
        for claim in UNSUPPORTED:self.assertNotIn(claim+" $synapt_cv_result_",c)
    def test_metadata_no_ranges(self):
        s=fixture();c=render(s,NOW);m=summary(s,NOW,c)
        self.assertNotIn("192.0.2.0",json.dumps(m))
        self.assertEqual(m["expires_utc"],"2026-12-15T00:00:00+00:00")
    def test_log_parse(self):
        for claim,source in CLAIMS.items():
            label=SOURCES[source][1]
            self.assertIsNotNone(parse_line(f"2026-12-13T08 mcp {claim} {label} 200 {STAMP}"))
        self.assertIsNotNone(parse_line(f"2026-12-13T08 articles test test 200 {STAMP}"))
        self.assertIsNotNone(parse_line(f"2026-12-13T08 articles bingbot_claimed unsupported 200 {STAMP}"))
    def test_log_reject_wrong_scope(self):
        for claim,label in (("claudebot_claimed","range_match"),("gptbot_claimed","provider_range_match"),("bingbot_claimed","range_match"),("test","range_match")):
            self.assertIsNone(parse_line(f"2026-12-13T08 articles {claim} {label} 200 {STAMP}"))
        self.assertIsNone(parse_line(f"2026-12-13T08 /private gptbot_claimed range_match 200 {STAMP}"))
        self.assertIsNone(parse_line(f"2026-12-13T08 articles gptbot_claimed range_match 200 {STAMP} extra"))
if __name__=="__main__":unittest.main(verbosity=2)
