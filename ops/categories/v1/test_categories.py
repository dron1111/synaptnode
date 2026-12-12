import tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from report_categories import parse,collect
class CategoryTests(unittest.TestCase):
    def test_strict_format(self):
        for v in ("2026-12-12T18 guest_entry GET 200 none test",
                  "2026-12-12T18 mcp POST 200 mcp_registry mcp_claimed"):
            self.assertIsNotNone(parse(v))
        for v in ("2026-12-12T18 /api/guest/v1/entry/abc GET 200 none other",
                  "2026-12-12T18 mcp GET 200 https://example.com/ other",
                  "2026-12-12T18 mcp GET 200 none UserAgent",
                  "2026-12-12T18 protected_or_unknown_api GET 200 none other",
                  "2026-12-12T18 mcp GET 999 none other"):
            self.assertIsNone(parse(v))
    def test_report_excludes_own_tests(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"synaptnode-categories.log"
            p.write_text("2026-12-12T18 mcp POST 200 none test\n2026-12-12T18 world_search POST 200 chatgpt browser_like\n2026-12-12T17 other GET 404 none other\nbad\n")
            v=collect([p],datetime(2026,12,12,18,30,tzinfo=timezone.utc))
            s=v["windows"]["today_utc"]
            self.assertEqual(s["total"],3)
            self.assertEqual(s["test_requests"],1)
            self.assertEqual(s["non_test_requests"],2)
            self.assertEqual(s["referrer_categories"]["chatgpt"],1)
            self.assertNotIn("mcp",s["routes"])
            self.assertEqual(v["invalid_lines_ignored"],1)
if __name__=="__main__":unittest.main()
