import copy,json,unittest
from datetime import datetime,timezone,timedelta
from observatory_sources import project_crawler,project_mcp,augment_html,collect_sources,CLAIMS,TOOLS,SOURCE_NAMES
NOW=datetime.now(timezone.utc)
T=NOW.isoformat()
H=NOW.replace(minute=0,second=0,microsecond=0).isoformat()
def crawler():
    return {"format":"synapt-crawler-verification-report/1","measured_utc":T,"coverage_first_hour_utc":H,"coverage_latest_hour_utc":H,
      "by_claim":{"claudebot_claimed":{"provider_range_match":3},"test":{"test":1}},
      "by_outcome":{"provider_range_match":3,"test":1},"source_state":{"sources":{k:{"available":True,"ranges":["PRIVATE_PLACEHOLDER"]} for k in SOURCE_NAMES},"expires_utc":(NOW+timedelta(days=1)).isoformat()},
      "invalid_lines_ignored":0,"raw_header":"PRIVATE_PLACEHOLDER"}
def mcp():
    return {"format":"synapt-mcp-tool-metrics/1","measured_utc":T,"observed_first_utc":T,"observed_last_utc":T,
      "requested_from_utc":(NOW-timedelta(days=1)).isoformat(),"tools":{"get_public_links":{"total":3,"by_client":{"test":{"total":1,"outcomes":{"ok":1}},"unlabelled":{"total":2,"outcomes":{"ok":1,"error":1}}}}},
      "events":3,"test_events":1,"unlabelled_events":2,"unknown_context_events":0,"row_cap_reached":False,"invalid_rows_ignored":0,"raw_arguments":"PRIVATE_PLACEHOLDER"}
class Tests(unittest.TestCase):
    def test_crawler_projection(self):
        v=project_crawler(crawler(),NOW)
        self.assertEqual(v["by_outcome"]["provider_range_match"],3)
        self.assertEqual(v["test_requests"],1);self.assertEqual(v["sources_available"],8)
        self.assertEqual(set(v["by_claim"]),set(CLAIMS));self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
    def test_crawler_totals(self):
        r=crawler();r["by_outcome"]["test"]=2
        with self.assertRaises(ValueError):project_crawler(r,NOW)
    def test_wrong_range_scope(self):
        r=crawler();r["by_claim"]["claudebot_claimed"]={"range_match":3}
        with self.assertRaises(ValueError):project_crawler(r,NOW)
    def test_expired_sources(self):
        r=crawler();r["source_state"]["expires_utc"]=(NOW-timedelta(days=1)).isoformat()
        self.assertEqual(project_crawler(r,NOW)["sources_available"],0)
    def test_mcp_projection(self):
        v=project_mcp(mcp(),NOW)
        self.assertEqual(v["unlabelled_events"],2);self.assertEqual(v["test_events"],1)
        self.assertEqual(v["tools"]["get_public_links"]["unlabelled"]["outcomes"]["error"],1)
        self.assertEqual(set(v["tools"]),set(TOOLS));self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
        self.assertEqual(v["observed_first_hour_utc"],H)
    def test_mcp_counts_mismatch(self):
        r=mcp();r["events"]=4
        with self.assertRaises(ValueError):project_mcp(r,NOW)
    def test_unknown_tool_rejected(self):
        r=mcp();r["tools"]["PRIVATE_PLACEHOLDER"]=r["tools"].pop("get_public_links")
        with self.assertRaises(ValueError):project_mcp(r,NOW)
    def test_stale_report(self):
        r=mcp();r["measured_utc"]=(NOW-timedelta(hours=1)).isoformat()
        with self.assertRaises(ValueError):project_mcp(r,NOW)
    def test_empty_coverage(self):
        r=mcp();r["tools"]={};r.update(events=0,test_events=0,unlabelled_events=0,observed_first_utc=None,observed_last_utc=None)
        self.assertEqual(project_mcp(r,NOW)["events"],0)
    def test_independent_failures(self):
        def fake(cmd):
            if "--report" in cmd:return crawler()
            raise OSError("PRIVATE_PLACEHOLDER")
        v=collect_sources(fake)
        self.assertTrue(v["crawler_verification"]["available"]);self.assertFalse(v["mcp_tool_usage"]["available"])
        self.assertNotIn("events",v["mcp_tool_usage"]);self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
    def test_html(self):
        v=collect_sources(lambda c:crawler() if "--report" in c else mcp())
        h=augment_html(b"<main><h2>Measurement limitations</h2></main>",v)
        self.assertIn(b"Crawler origin-range evidence",h);self.assertIn(b"MCP tool usage",h)
        self.assertIn(b"get_public_links",h);self.assertNotIn(b"PRIVATE_PLACEHOLDER",h)
    def test_no_additions(self):
        b=b"original";self.assertEqual(augment_html(b,{}),b)
if __name__=="__main__":unittest.main(verbosity=2)
