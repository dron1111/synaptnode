"""Tests run with exact sibling gateway.py and navigation.py copies from A2A."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gateway
from navigation import GROUPS
from navigation_contract import patch_source, navigation_discovery, route_for_mcp

BASE = b'''READ_ONLY=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
@server.tool(annotations=READ_ONLY)
def get_public_links() -> dict:
    """List public documentation and discovery URLs."""
    return {"origin":ORIGIN,"protocol":ORIGIN+"/protocol","legacy":42}

@server.tool(annotations=READ_ONLY)
def other() -> dict:
    return {"unchanged":True}
'''

def fixture(enriched=False):
    by_path={p:g[0] for g in GROUPS for p in g[3]}
    by_path["/knowledge/openapi-contracts/"]="knowledge"
    rows=[{"path":p,"url":gateway.ORIGIN+p,"media_type":"application/json","data_format":"synapt-example/1",
           **({"capability_id":ident} if enriched else {})} for p,ident in sorted(by_path.items())]
    data={"format":"synapt-machine-page-index/1","origin":gateway.ORIGIN,"counts":{"pages":len(rows)},"pages":rows}
    if enriched:
        data["capability_directory"]={"format":"synapt-capability-directory/1",
            "groups":[{"id":g[0],"entry_pages":[gateway.ORIGIN+p for p in g[3]],"mcp_tools":list(g[5])} for g in GROUPS]}
    return data

class Stub:
    def __init__(self):self.tools={}
    def tool(self,annotations):
        def register(fn):
            self.tools[fn.__name__]=fn
            return fn
        return register

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.index=Path(self.temp.name)/"page-index.json"
        self.index.write_text(json.dumps(fixture()),encoding="utf-8")
        self.addCleanup(patch.stopall)
        patch.object(gateway,"INDEX",self.index).start()

    def test_patch_preserves_old_default_and_other_tool(self):
        server=Stub()
        scope={"server":server,"ToolAnnotations":lambda **kw:kw,"ORIGIN":gateway.ORIGIN}
        exec(compile(patch_source(BASE),"fixture","exec"),scope)
        self.assertEqual(set(server.tools),{"get_public_links","other"})
        v=server.tools["get_public_links"]()
        self.assertEqual(v["legacy"],42)
        self.assertEqual(v["origin"],gateway.ORIGIN)
        self.assertEqual(v["page_directory"],gateway.ORIGIN+"/page-index.json")
        self.assertFalse(v["navigation"]["automatic_execution"])
        self.assertEqual(server.tools["other"](),{"unchanged":True})
        self.assertEqual(server.tools["get_public_links"]("research tasks")["matches"][0]["id"],"collaboration")

    def test_patch_refuses_drift_and_duplicate(self):
        for raw in (b"",BASE.replace(b"List public",b"Read public"),patch_source(BASE)):
            with self.assertRaises(ValueError):patch_source(raw)

    def test_shared_results_both_directory_versions(self):
        for enriched in (False,True):
            self.index.write_text(json.dumps(fixture(enriched)),encoding="utf-8")
            for query in ("research tasks","найти инструменты","статистика трафика",
                          "проверка доказательств","уроки","опубликовать статью",
                          "/knowledge/openapi-contracts/","zzzz-unrecognized"):
                with self.subTest(enriched=enriched,query=query):
                    a=gateway.route_public(query);b=route_for_mcp(query)
                    self.assertEqual(a["gateway"]["transport"],"a2a/1.0")
                    self.assertEqual(b["gateway"]["transport"],"mcp")
                    a["gateway"]["transport"]="mcp"
                    self.assertEqual(a,b)
                    self.assertEqual(b["capabilities_available"],enriched)
                    self.assertFalse(b["automatic_execution"])
                    self.assertEqual(b["writes_performed"],0)

    def test_query_limits(self):
        for q in (""," ","x"*201," ".join(["a"]*33),None,17):
            with self.subTest(q=q):
                with self.assertRaisesRegex(ValueError,"Route query"):route_for_mcp(q)

    def test_directory_error_does_not_leak_path(self):
        self.index.unlink()
        with self.assertRaisesRegex(ValueError,"temporarily unavailable"):route_for_mcp("research tasks")

    def test_read_only(self):
        before=self.index.read_bytes()
        with patch("urllib.request.urlopen",side_effect=AssertionError("network not allowed")), \
             patch("subprocess.run",side_effect=AssertionError("process not allowed")):
            v=route_for_mcp("опубликовать статью")
        self.assertEqual(self.index.read_bytes(),before)
        self.assertFalse(v["automatic_execution"])
        self.assertEqual(v["writes_performed"],0)

    def test_discovery_points_to_both_protocols(self):
        d=navigation_discovery()
        self.assertEqual(d["navigation"]["mcp"]["argument"],"route_query")
        self.assertEqual(d["navigation"]["a2a"]["text_prefix"],"route ")
        self.assertTrue(d["navigation"]["read_only"])
