import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from wsgiref.simple_server import make_server, WSGIRequestHandler
import threading
import urllib.request
import gateway
from adapter import application, CARD
from navigation import GROUPS

ORIGIN = gateway.ORIGIN


def fixture(live=False):
    by_path = {p:ident for ident,_,_,entries,_,_,_ in GROUPS for p in entries}
    by_path["/knowledge/openapi-contracts/"]="knowledge"
    pages = [{"path":p, "url":ORIGIN+p,"media_type":"application/json",
              "data_format":"synapt-example/1", **({"capability_id":ident} if live else {})}
             for p,ident in sorted(by_path.items())]
    data = {"format":"synapt-machine-page-index/1","origin":ORIGIN,
            "counts":{"pages":len(pages)}, "pages":pages}
    if live:
        data["capability_directory"] = {"format":"synapt-capability-directory/1",
            "groups":[{"id":ident,"entry_pages":[ORIGIN+p for p in entries],
                       "mcp_tools":list(tools)}
                      for ident,_,_,entries,_,tools,_ in GROUPS]}
    return data


def req(text):
    return {"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{
        "messageId":"gateway-test","role":"ROLE_USER","parts":[{"text":text}]}}}


def data(value):
    return value["result"]["message"]["parts"][0]["data"]


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.index = Path(self.temp.name)/"page-index.json"
        self.index.write_text(json.dumps(fixture()),encoding="utf-8")
        self.addCleanup(patch.stopall)
        patch.object(gateway,"INDEX",self.index).start()

    def dispatch(self,text):
        body = json.dumps(req(text)).encode()
        env={"PATH_INFO":"/a2a/v1","REQUEST_METHOD":"POST",
             "CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(body)),
             "HTTP_A2A_VERSION":"1.0","wsgi.input":io.BytesIO(body)}
        status=[]
        raw=b"".join(application(env,lambda s,h:status.append(s)))
        self.assertEqual(status[0],"200 OK")
        return json.loads(raw)

    def test_bilingual_legacy_and_live(self):
        for live in (False,True):
            self.index.write_text(json.dumps(fixture(live)),encoding="utf-8")
            for q,want in (("найти инструменты","search"),("research tasks","collaboration"),
                           ("статистика трафика","research_data"),("опубликовать статью","publication")):
                with self.subTest(live=live,q=q):
                    v=data(self.dispatch("route "+q))
                    self.assertEqual(v["matches"][0]["id"],want)
                    self.assertEqual(v["capabilities_available"],live)
                    self.assertEqual(v["source"],"server_capability_directory" if live else "client_navigation_hints")
                    self.assertFalse(v["automatic_execution"])
                    self.assertEqual(v["writes_performed"],0)

    def test_exact_page_and_no_match(self):
        self.assertEqual(data(self.dispatch("route /knowledge/openapi-contracts/"))["matches"][0]["url"],
                         ORIGIN+"/knowledge/openapi-contracts/")
        self.assertEqual(data(self.dispatch("route zzzz-unknown"))["status"],"no_match")

    def test_query_limits(self):
        for q in ("route","route "+"a"*201,"route "+" ".join(["a"]*33)):
            self.assertEqual(self.dispatch(q)["error"]["code"],-32602)

    def test_missing_corrupt_oversized_and_symlink(self):
        self.index.unlink()
        self.assertEqual(self.dispatch("route research tasks")["error"]["code"],-32006)
        for raw in (b"{",b"x"*(gateway.MAX_BYTES+1)):
            self.index.write_bytes(raw)
            self.assertEqual(self.dispatch("route research tasks")["error"]["code"],-32006)
        self.index.unlink()
        target=Path(self.temp.name)/"other.json"
        target.write_text(json.dumps(fixture()),encoding="utf-8")
        self.index.symlink_to(target)
        self.assertEqual(self.dispatch("route research tasks")["error"]["code"],-32006)

    def test_bad_directory_links_and_memberships_rejected(self):
        for scenario in ("external","traversal","duplicate","cross_group","wrong_count"):
            x=fixture(True)
            if scenario=="external":x["pages"][0]["url"]="https://example.invalid/"
            if scenario=="traversal":x["pages"][0].update(path="/../secret",url=ORIGIN+"/../secret")
            if scenario=="duplicate":x["pages"][1]=x["pages"][0]
            if scenario=="cross_group":
                x["capability_directory"]["groups"][0]["entry_pages"].append(ORIGIN+"/publish/")
            if scenario=="wrong_count":x["counts"]["pages"]=999
            self.index.write_text(json.dumps(x),encoding="utf-8")
            self.assertEqual(self.dispatch("route research tasks")["error"]["code"],-32006)

    def test_read_only_no_file_modification(self):
        before=self.index.read_bytes()
        with patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            v=data(self.dispatch("route publish"))
        self.assertEqual(v["writes_performed"],0)
        self.assertEqual(self.index.read_bytes(),before)
        self.assertEqual(self.dispatch("create an account")["error"]["code"],-32004)

    def test_existing_discovery_and_card(self):
        v=data(self.dispatch("describe"))
        self.assertEqual(v["page_directory"],ORIGIN+"/page-index.json")
        self.assertFalse(v["navigation"]["automatic_execution"])
        self.assertTrue(any(s["id"]=="public-capability-navigation" for s in CARD["skills"]))

    def test_actual_http_wsgi_exchange(self):
        class Quiet(WSGIRequestHandler):
            def log_message(self,*args):pass
        with make_server("127.0.0.1",0,application,handler_class=Quiet) as server:
            thread=threading.Thread(target=server.handle_request)
            thread.start()
            try:
                url="http://127.0.0.1:%d/a2a/v1"%server.server_port
                request=urllib.request.Request(url,data=json.dumps(req("route research tasks")).encode(),
                    headers={"Content-Type":"application/json","A2A-Version":"1.0"},method="POST")
                with urllib.request.urlopen(request,timeout=5) as response:
                    self.assertEqual(response.status,200)
                    self.assertEqual(response.headers.get_content_type(),"application/json")
                    self.assertEqual(data(json.loads(response.read()))["matches"][0]["id"],"collaboration")
            finally:
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())
