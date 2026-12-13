import copy,json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from observatory_live import project,publish,render,WINDOWS

NOW=datetime(2026,12,13,7,45,tzinfo=timezone.utc)
def report():
    state={"total":8,"test_requests":2,"non_test_requests":6,
           "status":{"2xx":5,"4xx":1},"routes":{"mcp":4,"articles":2},
           "referrer_categories":{"none":6},"claimed_client_categories":{"other":3,"claudebot_claimed":3},
           "successful_non_test_routes":{"mcp":4,"articles":1}}
    return {"checked_utc":NOW.isoformat(),"coverage_first_hour_utc":"2026-12-12T18:00:00+00:00",
            "coverage_latest_hour_utc":"2026-12-13T07:00:00+00:00","invalid_lines_ignored":0,
            "windows":{k:copy.deepcopy(state) for k in WINDOWS},"raw_header":"DO_NOT_EXPORT"}

class Tests(unittest.TestCase):
    def test_projection(self):
        v=project(report(),NOW)
        self.assertEqual(v["windows"][WINDOWS[1]]["non_test_requests"],6)
        self.assertNotIn("DO_NOT_EXPORT",json.dumps(v))
        self.assertEqual(v["refresh_interval_seconds"],900)
    def test_reject_unknown_category(self):
        r=report();r["windows"][WINDOWS[0]]["claimed_client_categories"]={"raw-IP":6}
        with self.assertRaises(ValueError):project(r,NOW)
    def test_inconsistent_counts(self):
        r=report();r["windows"][WINDOWS[0]]["routes"]["mcp"]=5
        with self.assertRaises(ValueError):project(r,NOW)
    def test_bad_success(self):
        r=report();r["windows"][WINDOWS[0]]["successful_non_test_routes"]={"mcp":5}
        with self.assertRaises(ValueError):project(r,NOW)
    def test_bad_count(self):
        r=report();r["windows"][WINDOWS[0]]["total"]=True
        with self.assertRaises(ValueError):project(r,NOW)
    def test_stale_report(self):
        r=report();r["checked_utc"]="2026-12-13T07:30:00+00:00"
        with self.assertRaises(ValueError):project(r,NOW)
    def test_future_report(self):
        r=report();r["checked_utc"]="2026-12-13T08:30:00+00:00"
        with self.assertRaises(ValueError):project(r,NOW)
    def test_render(self):
        v=project(report(),NOW);h=render(v)
        self.assertIn(b"Measured UTC",h)
        self.assertIn(b"unverified",h)
        self.assertNotIn(b"<script",h.lower())
    def test_atomic_pair(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=project(report(),NOW)
            a=publish(root,v)
            self.assertEqual(json.loads((root/"current/live.json").read_bytes()),v)
            old=(root/a/"live.json").read_bytes()
            v2=copy.deepcopy(v);v2["measured_utc"]="2026-12-13T08:00:00+00:00"
            b=publish(root,v2)
            self.assertNotEqual(a,b);self.assertEqual((root/a/"live.json").read_bytes(),old)
            self.assertEqual(json.loads((root/"current/live.json").read_bytes()),v2)
    def test_unexpected_pointer(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"current").symlink_to("/tmp")
            with self.assertRaises(ValueError):publish(p,project(report(),NOW))
    def test_fail_without_changing_active_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);v=project(report(),NOW);slot=publish(p,v)
            bad=report();bad["windows"][WINDOWS[0]]["total"]=0
            with self.assertRaises(ValueError):publish(p,project(bad,NOW))
            self.assertEqual((p/"current").readlink().name,slot)
            self.assertEqual(json.loads((p/"current/live.json").read_bytes()),v)
if __name__=="__main__":unittest.main(verbosity=2)
