import unittest
from datetime import datetime,timezone,timedelta
from report_mcp_telemetry import collect,parse,UNIT
NOW=datetime(2026,12,13,8,15,tzinfo=timezone.utc)
def row(msg):
    return {"_SYSTEMD_UNIT":UNIT,"__REALTIME_TIMESTAMP":str(int((NOW-timedelta(seconds=1)).timestamp()*1e6)),"MESSAGE":msg}
class Tests(unittest.TestCase):
    def test_aggregate(self):
        v=collect([row("SYNAPT_MCP_METRIC_V1 get_public_links ok test lt10ms"),
                   row("SYNAPT_MCP_METRIC_V1 get_public_links error unlabelled lt100ms"),
                   row("SYNAPT_MCP_METRIC_V1 unknown error unknown lt10ms"),
                   row("raw header or request")],NOW-timedelta(hours=1),NOW)
        self.assertEqual(v["events"],3);self.assertEqual(v["invalid_rows_ignored"],1)
        self.assertEqual((v["test_events"],v["unlabelled_events"],v["unknown_context_events"]),(1,1,1))
        self.assertEqual(v["tools"]["get_public_links"]["by_client"]["unlabelled"]["outcomes"],{"error":1})
    def test_invalid_labels(self):
        self.assertIsNone(parse("SYNAPT_MCP_METRIC_V1 arbitrary ok test lt10ms"))
        self.assertIsNone(parse("SYNAPT_MCP_METRIC_V1 get_public_links ok test lt10ms extra"))
    def test_wrong_unit_and_time(self):
        r=row("SYNAPT_MCP_METRIC_V1 get_public_links ok test lt10ms");r["_SYSTEMD_UNIT"]="unrelated.service"
        old=row("SYNAPT_MCP_METRIC_V1 get_public_links ok test lt10ms");old["__REALTIME_TIMESTAMP"]="0"
        v=collect([r,old],NOW-timedelta(hours=1),NOW)
        self.assertEqual(v["events"],0);self.assertEqual(v["invalid_rows_ignored"],2)
if __name__=="__main__":unittest.main(verbosity=2)
