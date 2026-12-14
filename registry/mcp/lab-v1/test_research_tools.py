"""Run against the exact published snapshot directory, never a private workspace."""
import argparse, copy, hashlib, shutil, tempfile, unittest
from pathlib import Path
from research_tools import ResearchSnapshot, HASHES, ROOT, VERSION, ORIGIN, read_pinned

SNAPSHOT = ROOT
class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = ResearchSnapshot(SNAPSHOT)
    def test_hash_manifest(self):
        for name,digest in HASHES.items():
            self.assertEqual(hashlib.sha256(read_pinned(SNAPSHOT,name)).hexdigest(),digest)
    def test_all_benchmarks(self):
        v=self.s.benchmark()
        self.assertEqual(v["matches"],4)
        self.assertEqual({r["suite"]:r["checks_passed"] for r in v["items"]},{"world":44,"a2a":15,"collections":57,"mcp":11})
        self.assertTrue(v["snapshot_only"])
        self.assertTrue(v["limitations"])
    def test_benchmark_query(self):
        v=self.s.benchmark("ＭＣＰ knowledge")
        self.assertEqual([x["suite"] for x in v["items"]],["mcp"])
        self.assertEqual(self.s.benchmark("absent-unique-term")["matches"],0)
        self.assertEqual(len(self.s.benchmark("",1)["items"]),1)
    def test_invalid_queries(self):
        for query,limit in (("x"*201,4),(" ".join(str(i) for i in range(13)),4),("",0),("",5),("",True)):
            with self.assertRaises(ValueError):self.s.benchmark(query,limit)
    def test_protocol_selection(self):
        self.assertEqual({x["interface"] for x in self.s.protocols()["record"]["interfaces"]},{"MCP","A2A","OpenAPI"})
        self.assertEqual(self.s.protocols("a2a")["record"]["interfaces"][0]["interface"],"A2A")
        self.assertEqual(len(self.s.protocols("MCP")["record"]["interfaces"]),1)
        self.assertIn("historical",self.s.protocols()["scope_note"])
    def test_unknown_protocol(self):
        with self.assertRaises(ValueError):self.s.protocols("https://example.org/")
    def test_dataset_manifest(self):
        v=self.s.dataset_view()
        self.assertNotIn("data",v)
        self.assertTrue(v["integrity_verified"])
        self.assertEqual(v["manifest"]["editorial_records"],21)
        self.assertEqual(v["manifest"]["version"],VERSION)
        self.assertIn("no additional redistribution license",v["manifest"]["license_status"])
    def test_dataset_data(self):
        v=self.s.dataset_view(True)
        self.assertEqual(len(v["data"]["editorial_metadata"]),21)
        self.assertEqual(len(v["data"]["benchmark"]["runs"]),4)
        self.assertEqual(v["data"]["observatory"]["non_test_requests"],1972)
        with self.assertRaises(ValueError):self.s.dataset_view(1)
    def test_observatory_snapshot(self):
        v=self.s.section("observatory")
        self.assertTrue(v["snapshot_only"])
        self.assertIn("not real-time analytics",v["record"]["limitations"])
        self.assertEqual(v["record"]["measured_utc"],"2026-12-13T07:21:46.177170+00:00")
        self.assertEqual(v["record"]["mcp_requests"],1403)
    def test_compatibility_limits(self):
        v=self.s.section("compatibility")
        self.assertEqual(len(v["record"]["results"]),3)
        self.assertIn("Specific hosted model products",v["record"]["not_verified"])
    def test_copy_isolation(self):
        v=self.s.dataset_view(True)
        v["data"]["editorial_metadata"].clear()
        self.assertEqual(len(self.s.dataset_view(True)["data"]["editorial_metadata"]),21)
        self.s.protocols("MCP")
        self.assertEqual(len(self.s.protocols()["record"]["interfaces"]),3)
    def test_fixed_file_allowlist(self):
        with self.assertRaises(ValueError):read_pinned(SNAPSHOT,"../home.json")
    def test_modified_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in HASHES:shutil.copyfile(SNAPSHOT/name,root/name)
            (root/"benchmark.json").write_bytes(b"{}")
            with self.assertRaises(ValueError):ResearchSnapshot(root)
    def test_missing_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):ResearchSnapshot(Path(d))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--snapshot",type=Path,default=ROOT)
    args=p.parse_args()
    SNAPSHOT=args.snapshot
    unittest.main(argv=["test_research_tools"],verbosity=2)
