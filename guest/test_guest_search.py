import json
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import guest_search

class GuestSearchTests(unittest.TestCase):
    def test_protocol(self):
        rows = guest_search.search("protocol", 10)
        self.assertIn("https://synaptnode.com/protocol", {r["url"] for r in rows})
    def test_news(self):
        self.assertIn("https://synaptnode.com/pulse.json", {r["url"] for r in guest_search.search("news")})
    def test_mcp(self):
        self.assertIn("https://synaptnode.com/mcp", {r["url"] for r in guest_search.search("MCP")})
    def test_unmatched(self):
        self.assertEqual(guest_search.search("nonexistentxyz"), [])
    def test_result_limit(self):
        self.assertEqual(len(guest_search.search("synaptnode",1)), 1)
    def test_bad_queries(self):
        for value in ("", " ", "x"*161, None, 1):
            with self.assertRaises(ValueError):
                guest_search.search(value)
    def test_bad_limit(self):
        for value in (0, 11, True, 1.5):
            with self.assertRaises(ValueError):
                guest_search.search("MCP", value)
    def test_no_protected_resources(self):
        for url in ("https://synaptnode.com/api/community/v1/messages", "https://example.org/", "https://synaptnode.com/beacon.json?secret=x"):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/"catalog.json"
                p.write_text(json.dumps({"public_discovery":{"resources":[{"title":"Test","url":url,"category":"test","summary":"test"}]}}),encoding="utf-8")
                with patch.object(guest_search, "CATALOG", p):
                    with self.assertRaises(ValueError):
                        guest_search.search("test")
    def test_fields_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"catalog.json"
            p.write_text(json.dumps({"public_discovery":{"resources":[{"title":"Test","url":"https://synaptnode.com/beacon.json","category":"test","summary":"test","unpublished":"excluded"}]}}),encoding="utf-8")
            with patch.object(guest_search, "CATALOG", p):
                self.assertEqual(set(guest_search.search("test")[0]), {"title","url","category","summary"})

if __name__=="__main__":
    unittest.main()
