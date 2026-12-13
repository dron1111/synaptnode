import copy,json,unittest
from datetime import datetime,timezone
from observatory_engagement import crawler_projection,mcp_projection,collect_extras,render_extra,SOURCES,TOOLS,CRAWLER_CMD
NOW=datetime(2026,12,13,9,0,tzinfo=timezone.utc)
def crawler():
    return {"format":"synapt-crawler-verification-report/1","measured_utc":NOW.isoformat(),
            "coverage_first_hour_utc":"2026-12-13T08:00:00+00:00","coverage_latest_hour_utc":"2026-12-13T09:00:00+00:00",
            "by_claim":{"claudebot_claimed":{"provider_range_match":30},"test":{"test":8}},
            "by_outcome":{"provider_range_match":30,"test":8,"no_match":0,"range_match":0,"source_unavailable":0,"unsupported":0},
            "source_state":{"format":"synapt-crawler-source-state/1","generated_utc":"2026-12-13T08:33:41+00:00","expires_utc":"2026-12-15T00:00:00+00:00",
            "sources":{k:{"available":True,"ranges":["PRIVATE_PLACEHOLDER"]} for k in SOURCES}},
            "invalid_lines_ignored":0,"raw":"PRIVATE_PLACEHOLDER"}
def mcp():
    return {"format":"synapt-mcp-tool-metrics/1","measured_utc":NOW.isoformat(),"requested_from_utc":"2026-12-12T09:00:00+00:00",
            "observed_first_utc":"2026-12-13T08:19:33+00:00","observed_last_utc":"2026-12-13T08:19:39+00:00",
            "events":3,"test_events":1,"unlabelled_events":2,"unknown_context_events":0,"invalid_rows_ignored":0,"row_cap_reached":False,
            "tools":{"get_public_links":{"total":3,"by_outcome":{"ok":2,"error":1},"by_client":{"test":{"total":1,"outcomes":{"ok":1}},
                "unlabelled":{"total":2,"outcomes":{"ok":1,"error":1}}},"raw_arguments":"PRIVATE_PLACEHOLDER"}}}
class Tests(unittest.TestCase):
    def test_crawler_projection(self):
        v=crawler_projection(crawler(),NOW)
        self.assertEqual(v["non_test_requests"],30);self.assertEqual(v["test_requests"],8)
        self.assertEqual(v["source_lists"]["available_at_fetch"],8)
        self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
    def test_crawler_claim_validation(self):
        r=crawler();r["by_claim"]["unlisted-client"]={"no_match":1}
        with self.assertRaises(ValueError):crawler_projection(r,NOW)
    def test_crawler_wrong_scope(self):
        r=crawler();r["by_claim"]["claudebot_claimed"]={"range_match":30}
        with self.assertRaises(ValueError):crawler_projection(r,NOW)
    def test_crawler_mismatch(self):
        r=crawler();r["by_outcome"]["provider_range_match"]=31
        with self.assertRaises(ValueError):crawler_projection(r,NOW)
    def test_source_expiry(self):
        r=crawler();r["source_state"]["expires_utc"]="2026-12-13T08:55:00+00:00"
        self.assertTrue(crawler_projection(r,NOW)["source_lists"]["expired"])
    def test_mcp_projection(self):
        v=mcp_projection(mcp(),NOW)
        self.assertEqual(v["known_tools"],14);self.assertEqual(len(v["by_tool"]),14)
        self.assertEqual(v["by_tool"]["get_public_links"]["unlabelled_calls"],2)
        self.assertEqual(v["by_tool"]["get_public_links"]["error"],1)
        self.assertEqual(v["by_tool"]["compare_protocols"]["unlabelled_calls"],0)
        self.assertEqual(v["coverage_first_hour_utc"],"2026-12-13T08:00:00+00:00")
        self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
    def test_mcp_unknown_name(self):
        r=mcp();r["tools"]["private-name"]=r["tools"].pop("get_public_links")
        with self.assertRaises(ValueError):mcp_projection(r,NOW)
    def test_mcp_inconsistent_counts(self):
        r=mcp();r["tools"]["get_public_links"]["by_client"]["unlabelled"]["total"]=1
        with self.assertRaises(ValueError):mcp_projection(r,NOW)
    def test_mcp_unknown_context_separate(self):
        r=mcp();r["tools"]["get_public_links"]["by_client"]["unknown"]=r["tools"]["get_public_links"]["by_client"].pop("unlabelled")
        r["unknown_context_events"]=2;r["unlabelled_events"]=0
        v=mcp_projection(r,NOW);self.assertEqual(v["unknown_context_calls"],2)
        self.assertEqual(v["by_tool"]["get_public_links"]["unlabelled_calls"],0)
    def test_empty_observation(self):
        r=mcp();r.update(events=0,test_events=0,unlabelled_events=0,tools={},observed_first_utc=None,observed_last_utc=None)
        v=mcp_projection(r,NOW);self.assertEqual(v["unlabelled_calls"],0);self.assertIsNone(v["coverage_first_hour_utc"])
    def test_stale_report(self):
        r=mcp();r["measured_utc"]="2026-12-13T08:30:00+00:00"
        with self.assertRaises(ValueError):mcp_projection(r,NOW)
    def test_failure_unavailable(self):
        def reader(cmd):raise RuntimeError("PRIVATE_PLACEHOLDER")
        v=collect_extras(reader)
        self.assertEqual(v["crawler_verification"]["status"],"unavailable")
        self.assertEqual(v["mcp_tool_usage"]["status"],"unavailable")
        self.assertNotIn("PRIVATE_PLACEHOLDER",json.dumps(v))
        self.assertIn("not a zero count",render_extra(v))
    def test_render(self):
        v={"crawler_verification":crawler_projection(crawler(),NOW),"mcp_tool_usage":mcp_projection(mcp(),NOW)}
        h=render_extra(v)
        self.assertIn("Crawler origin range matching",h);self.assertIn("MCP tool handler usage",h)
        self.assertIn("different coverage",h);self.assertNotIn("<script",h.lower())
if __name__=="__main__":unittest.main(verbosity=2)
