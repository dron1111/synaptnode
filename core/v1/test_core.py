"""Offline regression and static view acceptance for SynaptCore v1."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from synapt_core import CoreIndex, register_core_tools, ARCHIVE

ROOT=Path(__file__).parent
CAT=ROOT/"public/unified-search/catalog"
PUB=ROOT/"public"
class FakeServer:
    def __init__(self):self.tools={}
    def tool(self,annotations):
        def register(fn):
            self.tools[fn.__name__]=(fn,annotations);return fn
        return register
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.index=CoreIndex(CAT)
    def test_exact_counts(self):
        self.assertEqual(self.index.manifest["counts"],{"venue":127,"service":1000,"knowledge":25,"directory":9,"proof":3})
        self.assertEqual(len(self.index.records),1164)
    def test_archive_excluded(self):
        self.assertEqual(self.index.search()["matches"],1141)
        self.assertEqual(self.index.search(kind="venue")["matches"],104)
        a=self.index.search(kind="archive",limit=20)
        self.assertEqual(a["matches"],23)
        self.assertTrue(all(x["url"] is None and x["status"] in ARCHIVE for x in a["items"]))
    def test_mcp_metadata_only(self):
        rows=[r for r in self.index.records.values() if r["kind"]=="service"]
        self.assertEqual(len({r["registry_name"] for r in rows}),1000)
        self.assertTrue(all(r["status"]=="registry_listed" and r["url"].startswith("https://registry.modelcontextprotocol.io/v0.1/servers/") for r in rows))
        self.assertTrue(all(not {"remotes","packages","headers","command","args","credentials"}&set(r) for r in rows))
    def test_kind_filter(self):
        for kind,n in (("service",1000),("knowledge",25),("directory",9),("proof",3)):
            out=self.index.search(kind=kind,limit=20)
            self.assertEqual(out["matches"],n)
            self.assertTrue(all(x["kind"]==kind for x in out["items"]))
    def test_existing_guides_found(self):
        self.assertTrue(self.index.search("MCP quickstart","knowledge")["matches"])
        self.assertTrue(self.index.search("A2A Agent Card","knowledge")["matches"])
        self.assertTrue(self.index.search("observatory","knowledge")["matches"])
        self.assertTrue(self.index.search("citation","knowledge")["matches"])
    def test_proof_search(self):
        self.assertTrue(self.index.search("citation","proof")["matches"])
        self.assertTrue(self.index.search("atlas","proof")["matches"])
    def test_unicode_normalization(self):
        self.assertEqual(self.index.search("ｍｃｐ"),self.index.search("MCP"))
    def test_stable_ranking(self):
        a=self.index.search("MCP",limit=20);self.assertEqual(a,self.index.search("mcp",limit=20))
        self.assertGreater(a["matches"],20)
    def test_pagination(self):
        a=self.index.search(kind="service",limit=20)
        b=self.index.search(kind="service",limit=20,offset=a["next_offset"])
        self.assertFalse(set(x["id"] for x in a["items"])&set(x["id"] for x in b["items"]))
        self.assertEqual(self.index.search(kind="service",offset=1000)["items"],[])
    def test_invalid_queries(self):
        for q in (None,[],True,"x"*201," ".join(str(i) for i in range(13))):
            with self.assertRaises((ValueError,UnicodeError)):self.index.search(q)
        for kwargs in ({"limit":0},{"limit":21},{"limit":True},{"offset":-1},{"offset":True},{"kind":"external"}):
            with self.assertRaises(ValueError):self.index.search(**kwargs)
    def test_unknown_ids(self):
        for i in (None,[], "../manifest.json","https://example.com", "service-"+"0"*24):
            with self.assertRaises(ValueError):self.index.detail(i)
    def test_detail_copy(self):
        item=next(iter(self.index.records.values()))
        d=self.index.detail(item["id"]);d["record"]["title"]="modified"
        self.assertEqual(self.index.detail(item["id"])["record"]["title"],item["title"])
    def test_every_proof_has_evidence(self):
        for r in self.index.records.values():
            if r["kind"]!="proof":continue
            p=r["proof"];self.assertTrue(p["claim"] and p["method"] and p["result"] and p["limitations"] and p["evidence"])
            self.assertTrue(all(e["url"].startswith("https://") for e in p["evidence"]))
    def test_no_network_for_search(self):
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("urllib.request.urlopen",side_effect=AssertionError("network disabled")):
            i=CoreIndex(CAT);self.assertTrue(i.search("MCP")["items"])
            i.detail(i.search()["items"][0]["id"])
    def test_registration(self):
        s=FakeServer();annotations={"readOnlyHint":True,"destructiveHint":False}
        register_core_tools(s,annotations,CAT)
        self.assertEqual(set(s.tools),{"search_synapt","get_synapt_record"})
        self.assertTrue(all(a==annotations for _,a in s.tools.values()))
        r=s.tools["search_synapt"][0]("citation","proof")
        self.assertTrue(r["items"])
        self.assertEqual(s.tools["get_synapt_record"][0](r["items"][0]["id"])["record"]["kind"],"proof")
    def test_manifest_and_shard_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"catalog";shutil.copytree(CAT,p)
            name=next(iter(self.index.manifest["files"]))
            raw=(p/name).read_bytes();(p/name).write_bytes(raw[:-1]+b" ")
            with self.assertRaises(ValueError):CoreIndex(p)
    def test_manifest_path_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"catalog";shutil.copytree(CAT,p);m=json.loads((p/"manifest.json").read_text())
            m["files"]["../manifest.json"]=next(iter(m["files"].values()))
            (p/"manifest.json").write_text(json.dumps(m))
            with self.assertRaises(ValueError):CoreIndex(p)
    def test_missing_shard_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"catalog";shutil.copytree(CAT,p);(p/next(iter(self.index.manifest["files"]))).unlink()
            with self.assertRaises(ValueError):CoreIndex(p)
    def test_count_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"catalog";shutil.copytree(CAT,p);m=json.loads((p/"manifest.json").read_text());m["counts"]["service"]+=1
            (p/"manifest.json").write_text(json.dumps(m))
            with self.assertRaises(ValueError):CoreIndex(p)
    def test_public_views(self):
        for name in ("atlas","proof","unified-search"):
            h=(PUB/name/"index.html").read_text();d=json.loads((PUB/name/"index.json").read_text())
            self.assertIn('rel="canonical" href="'+d["canonical"]+'"',h)
            self.assertNotIn("<iframe",h.lower())
        p=CoreIndex(PUB/"unified-search/catalog")
        self.assertEqual(p.manifest_sha256,self.index.manifest_sha256)
        self.assertEqual(p.records,self.index.records)
    def test_proof_permalink_views(self):
        for r in self.index.records.values():
            if r["kind"]=="proof":
                p=PUB/"proof"/r["proof"]["slug"]
                self.assertEqual(json.loads((p/"index.json").read_text())["record"],r)
                self.assertIn(r["proof"]["slug"],(p/"index.html").read_text())
if __name__=="__main__":unittest.main(verbosity=2)
