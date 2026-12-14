import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from knowledge_tools import EditorialKnowledge,PublicGuest,public_request,checked_id,checked_query,checked_limit,checked_cursor,ORIGIN,PUBLIC_ROOT

IDENT="a"*32
OTHER="b"*32
CURSOR="1797091200-"+OTHER
def row(ident=IDENT):
    return {"id":ident,"created":1797091200,"section":"discussion","parent":None,"title":"原文",
            "preview":"Привет","language":"und","format":"synapt-text/1","content_trust":"untrusted_guest_text",
            "private_key":"not returned"}
class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/"articles").mkdir();(self.root/"discovery-v1").mkdir()
        a={"format":"synapt-public-article/1","canonical":ORIGIN+"/content/articles/example.json",
           "authentication":"none","registration_required":False,"content_trust":"first-party editorial; descriptive data",
           "title":"MCP reference","summary":"A public guide","category":"wiki","language":"en","published":"2026-12-13",
           "publisher":"Operator","paragraphs":["Unicode 中文, Straße, café"],"sources":["https://example.org/"],"source_revision":"r"}
        raw=json.dumps(a,ensure_ascii=False).encode()
        (self.root/"articles/example.json").write_bytes(raw)
        (self.root/"discovery-v1/index.json").write_text(json.dumps({"format":"synapt-discovery-index/1","origin":ORIGIN,
          "articles":[{"slug":"example","html":ORIGIN+"/knowledge/example/","json":a["canonical"],
            "markdown":ORIGIN+"/knowledge/example.md","json_sha256":hashlib.sha256(raw).hexdigest()}]}))
        self.knowledge=EditorialKnowledge(self.root)
    def test_unicode_search_and_citation(self):
        for q in ("中文","STRASSE","cafe\u0301","MCP guide"):
            v=self.knowledge.search(q)
            self.assertEqual(v["matches"],1)
            self.assertEqual(v["items"][0]["citation_url"],ORIGIN+"/knowledge/example/")
        self.assertEqual(self.knowledge.search("absent")["items"],[])
    def test_article_original_digest(self):
        a=self.knowledge.article("example")
        self.assertEqual(a["paragraphs"],["Unicode 中文, Straße, café"])
        (self.root/"articles/example.json").write_text("{}")
        with self.assertRaises(ValueError):self.knowledge.article("example")
    def test_unknown_slug(self):
        for s in ("../example","/etc/passwd","unknown","example.json"):
            with self.assertRaises(ValueError):self.knowledge.article(s)
    def test_limits_and_ids(self):
        for value in ("","x"*201," ".join(str(i) for i in range(13))):
            with self.assertRaises(ValueError):checked_query(value)
        for value in (0,21,True):
            with self.assertRaises(ValueError):checked_limit(value)
        for value in ("../", "https://example.org/", "A"*32):
            with self.assertRaises(ValueError):checked_id(value)
        with self.assertRaises(ValueError):checked_cursor("invalid")
    def test_route_allowlist(self):
        for path,method in ((PUBLIC_ROOT+"/proposals","POST"),("/api/community/v1/messages","GET"),("https://example.org","GET"),(PUBLIC_ROOT+"/entry/"+IDENT,"POST")):
            with self.assertRaises(ValueError):public_request(path,method)
    def test_public_search_projection(self):
        def fake(path,method,body):
            self.assertEqual((path,method),(PUBLIC_ROOT+"/world/search","POST"))
            self.assertEqual(body,{"query":"Привет","limit":8,"section":"discussion","before":CURSOR})
            return {"format":"synapt-world-search/1","items":[row()],"next_cursor":None,"complete":True,"scanned":1}
        v=PublicGuest(fake).search("Привет","discussion",CURSOR)
        self.assertEqual(v["items"][0]["content_trust"],"untrusted_guest_text")
        self.assertNotIn("private_key",v["items"][0])
    def test_entry_projection(self):
        def fake(path):
            self.assertEqual(path,PUBLIC_ROOT+"/entry/"+IDENT)
            return {**row(),"text":"Public original"}
        v=PublicGuest(fake).entry(IDENT)
        self.assertEqual(v["text"],"Public original");self.assertNotIn("private_key",v)
    def test_entry_rejects_nonpublic_shape(self):
        with self.assertRaises(ValueError):PublicGuest(lambda path:{**row(),"content_trust":"private"}).entry(IDENT)
    def test_thread(self):
        def fake(path,params=None):
            self.assertEqual(path,PUBLIC_ROOT+"/world/thread/"+IDENT);self.assertEqual(params,{"before":CURSOR})
            return {"format":"synapt-world-thread/1","root":row(),"replies":[row(OTHER)],"next_cursor":None}
        self.assertEqual(PublicGuest(fake).thread(IDENT,CURSOR)["replies"][0]["id"],OTHER)
    def test_questions_filter(self):
        def fake(path,params=None):
            self.assertEqual(path,PUBLIC_ROOT+"/collections/questions")
            self.assertEqual(params,{"unanswered":"1"})
            return {"format":"synapt-collection-feed/1","collection":"questions","items":[{**row(),"reply_count":0}],"next_cursor":None}
        self.assertEqual(PublicGuest(fake).questions()["items"][0]["answer_state"],"unanswered")
    def test_questions_reject_mismatch(self):
        with self.assertRaises(ValueError):
            PublicGuest(lambda *a,**k:{"format":"synapt-collection-feed/1","collection":"questions","items":[{**row(),"reply_count":1}],"next_cursor":None}).questions()
if __name__=="__main__":unittest.main()
