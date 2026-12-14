import json
import unittest
from unittest.mock import patch
import synapt_client as c

ID="knowledge-"+"1"*24

class FakeHTTP:
    def __init__(self,caps=False):
        self.caps=caps
        self.calls=[]
    def get(self,path):
        self.calls.append(path)
        if path=="/":
            return {"origin":c.ORIGIN,"protocol":"synapt/3.1","page_directory":{"url":c.ORIGIN+"/page-index.json"}}
        if path=="/page-index.json":
            page={"path":"/","url":c.ORIGIN+"/","media_type":"application/json"}
            out={"origin":c.ORIGIN,"format":"synapt-machine-page-index/1","counts":{"pages":1},"pages":[page]}
            if self.caps:
                page["capability_id"]="discovery"
                out["capability_directory"]={"format":"synapt-capability-directory/1","groups":[{"id":"discovery"}]}
            return out
        if path=="/research-exchange/task-index.json":
            return {"format":"synapt-open-research-tasks/1","tasks":[{"project":"test"}]}
        if path=="/api/guest/v1/projects":
            return {"format":"synapt-project-index/1","read_only":True,"projects":[{"slug":"test"}]}
        if path=="/beacon.json":
            return {"manifest":c.ORIGIN+"/.well-known/synapt-node.json"}
        if path=="/guest/article-schema.json":
            return {"properties":{"format":{"const":"synapt-article/1"}}}
        raise AssertionError(path)
    def request(self,path,body,headers):
        self.calls.append((path,body))
        method=body["method"]
        if method=="notifications/initialized":return 202,{},b""
        if path=="/a2a/v1":
            result={"message":{"parts":[{"data":{"origin":c.ORIGIN,"beacon":c.ORIGIN+"/beacon.json"}}]}}
        elif method=="initialize":
            result={"protocolVersion":"2025-11-25","serverInfo":{"name":"SynaptNode Discovery"}}
        elif method=="tools/list":
            result={"tools":[{"name":n,"annotations":{"readOnlyHint":True,"destructiveHint":False}} for n in sorted(c.TOOLS)]}
        elif method=="tools/call":
            name=body["params"]["name"]
            v={"get_public_links":{"manifest":c.ORIGIN+"/.well-known/synapt-node.json"},
               "search_synapt":{"items":[{"id":ID,"read_ref":{"arguments":{"record_id":ID}}}]},
               "get_synapt_record":{"record":{"id":ID}}}[name]
            result={"structuredContent":v}
        else:raise AssertionError(method)
        return 200,{"Content-Type":"application/json"},json.dumps({"jsonrpc":"2.0","id":body["id"],"result":result}).encode()

class Tests(unittest.TestCase):
    def test_discovery_legacy_and_enriched(self):
        self.assertFalse(c.discover(FakeHTTP())["capabilities_available"])
        self.assertTrue(c.discover(FakeHTTP(True))["capabilities_available"])
    def test_mcp_search_to_record(self):
        m=c.MCP(FakeHTTP());m.connect()
        v=m.search("MCP","knowledge",3)
        self.assertEqual(m.record(v["items"][0]["id"])["record"]["id"],ID)
    def test_tool_allowlist(self):
        m=c.MCP(FakeHTTP());m.connect()
        with self.assertRaises(ValueError):m.call("publish",{})
    def test_record_id_not_url(self):
        m=c.MCP(FakeHTTP());m.connect()
        with self.assertRaises(ValueError):m.record("https://example.com/")
    def test_search_bounds(self):
        m=c.MCP(FakeHTTP());m.connect()
        for args in (("",),("a","all",21),("a","invalid"),("a","all",True)):
            with self.assertRaises(ValueError):m.search(*args)
    def test_rpc_response_id(self):
        raw=b'{"jsonrpc":"2.0","id":2,"result":{}}'
        with self.assertRaises(ValueError):c.rpc_message(raw,"application/json",1)
    def test_completed_sse(self):
        raw=b'data: {"jsonrpc":"2.0","id":1,"result":{"ok":true}}\r\n\r\n'
        self.assertTrue(c.rpc_message(raw,"text/event-stream",1)["ok"])
    def test_disallow_unlisted_http(self):
        h=c.HTTP()
        for path,body in (("https://example.com",None),("/api/guest/v1/proposals",{}),("/api/community/v1/register",{})):
            with self.assertRaises(ValueError):h.request(path,body)
    def test_research_separates_snapshot(self):
        r=c.research(FakeHTTP())
        self.assertIn("dated_task_snapshot",r)
        self.assertIn("current_public_project_index",r)
    def test_end_to_end_has_no_writes(self):
        h=FakeHTTP()
        r=c.verify(h)
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(r["writes_performed"],0)
        for call in h.calls:
            if isinstance(call,tuple):
                self.assertIn(call[0],("/mcp","/a2a/v1"))
    def test_bad_reference_rejected(self):
        m=c.MCP(FakeHTTP())
        with patch.object(m,"call",return_value={"items":[{"id":ID,"read_ref":{"arguments":{"record_id":"other"}}}]}):
            with self.assertRaises(ValueError):m.search("MCP")

if __name__=="__main__":unittest.main()
