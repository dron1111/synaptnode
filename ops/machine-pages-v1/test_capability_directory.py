import copy,json,unittest
import capability_directory as c
import deploy as routing
import update_capabilities as u

class CapabilityTests(unittest.TestCase):
    def setUp(self):
        self.cfg=c.load_config()
        self.routes=routing.load_config()
        paths={r["path"] for r in self.routes["routes"]}|set(self.routes["existing_json_pages"])
        self.index={"format":"synapt-machine-page-index/1","origin":c.ORIGIN,"counts":{"pages":len(paths)},
                    "pages":[{"path":p,"url":c.local(p),"media_type":"application/json","data_format":"original","data_url":c.local(p)} for p in sorted(paths)]}

    def test_all_pages_classified_once(self):
        enriched=c.enrich(self.index)
        d=enriched["capability_directory"]
        self.assertEqual(d["counts"]["classified_pages"],115)
        self.assertEqual(d["counts"]["groups"],15)
        self.assertEqual(sum(g["page_count"] for g in d["groups"]),115)
        self.assertEqual(len(enriched["pages"]),115)

    def test_preserve_original_fields_and_deterministic(self):
        a=c.enrich(self.index);b=c.enrich(self.index)
        self.assertEqual(a,b);self.assertNotIn("capability_directory",self.index)
        u.verify_legacy(routing.encode(self.index),routing.encode(a))

    def test_tools_exact_and_unique(self):
        d=c.enrich(self.index)["capability_directory"]
        self.assertEqual(d["counts"]["mcp_tools"],16)
        self.assertEqual({t for g in d["groups"] for t in g["mcp_tools"]},c.MCP_TOOLS)

    def test_unclassified_page_rejected(self):
        self.index["pages"][0]["path"]="/unclassified/"
        self.index["pages"][0]["url"]=c.local("/unclassified/")
        with self.assertRaises(ValueError):c.enrich(self.index)

    def test_overlapping_groups_rejected(self):
        self.cfg["groups"][1]["prefixes"].append("/research/")
        with self.assertRaises(ValueError):c.enrich(self.index,self.cfg)

    def test_write_cannot_be_automatic(self):
        d=c.enrich(self.index)["capability_directory"]
        self.assertFalse(d["policy"]["automatic_actions"])
        for x in d["operations"]:self.assertFalse(x["automatic_execution"])
        search=next(x for x in d["operations"] if x["id"]=="world_search")
        self.assertEqual((search["method"],search["effect"]),("POST","read"))
        self.cfg["operations"][-1]["authorization"]="none"
        with self.assertRaises(ValueError):c.enrich(self.index,self.cfg)

    def test_contract_verification(self):
        d=c.enrich(self.index)["capability_directory"]
        docs={}
        for o in d["operations"]:
            x=docs.setdefault(o["contract"],{"openapi":"3.1.0","servers":[{"url":c.ORIGIN}],"paths":{}})
            x["paths"].setdefault(o["path"],{})[o["method"].lower()]={"security":[{"bearer":[]}] if o["authorization"].startswith("authorized_bearer") else []}
        c.validate_contracts(d,docs)
        docs[c.local("/guest/openapi.json")]["paths"].pop("/api/guest/v1/proposals")
        with self.assertRaises(ValueError):c.validate_contracts(d,docs)

    def test_beacon_additive(self):
        orig={"format":"synapt-beacon/1","origin":c.ORIGIN,"protocol":"synapt/3.1","sentinel":42}
        x=c.beacon_link(orig);self.assertEqual(x.pop("page_directory")["url"],c.INDEX);self.assertEqual(orig,x)

    def test_reject_remote_or_traversal_paths(self):
        for p in ("https://example.com","//example.com","/../x","/a/./b"):
            with self.assertRaises(ValueError):c.local(p)
