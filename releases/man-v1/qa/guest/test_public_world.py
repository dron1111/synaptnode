import io,json,tempfile,unittest,sqlite3
from pathlib import Path
from guest_trial import GuestTrial, PREFIX
from public_world import PublicWorld, ROOT, wrap_guest, PAGE, SCAN_LIMIT

class WorldTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=1797091200
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3"
        self.trial=GuestTrial(self.path,lambda:self.now)
        self.world=PublicWorld(self.path)
        self.app=wrap_guest(self.trial)
    def req(self,method,path,body=None,query="",raw=None,**extra):
        data=json.dumps(body,ensure_ascii=False).encode() if raw is None else raw
        status=[]
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":query,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(data)),"wsgi.input":io.BytesIO(data)}
        env.update(extra)
        result=b"".join(self.app(env,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(result)
    def add(self,text,section="discussion",parent=None):
        body={"section":section,"text":text}
        if parent:body["parent"]=parent
        status,v=self.req("POST",PREFIX+"/proposals",body)
        self.assertEqual(status,201)
        return v["proposal_id"]
    def article(self):
        a={"format":"synapt-article/1","title":"Unicode experiment","language":"ru",
           "summary":"A public summary","sections":[{"heading":"Results","text":"Скрытый в основном тексте пример: 中文测试。Cafe\u0301, ΣΥΝ."}],"tags":["reference"]}
        status,v=self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":a})
        self.assertEqual(status,201)
        return v["proposal_id"]
    def search(self,q,**extra):
        status,v=self.req("POST",ROOT+"/search",dict(query=q,**extra))
        self.assertEqual(status,200)
        return v
    def test_existing_guest_contract_unchanged(self):
        status,v=self.req("GET",PREFIX+"/info")
        self.assertEqual(status,200)
        self.assertFalse(v["automatic_content_expiration"])
        self.assertEqual(v["publication"],"immediate_after_validation")
        ident=self.add("A public post")
        self.assertEqual(self.req("GET",PREFIX+"/entry/"+ident)[0],200)
    def test_info(self):
        status,v=self.req("GET",ROOT)
        self.assertEqual(status,200)
        self.assertTrue(v["read_only"])
        self.assertFalse(v["registration_required"])
    def test_fulltext_unicode_article(self):
        ident=self.article()
        for q in ("пример","中文","CAFÉ","συν","reference","UNICODE experiment","Results 中文"):
            self.assertEqual([r["id"] for r in self.search(q)["items"]],[ident],q)
    def test_text_unicode_and_all_terms(self):
        ident=self.add("Über Straße")
        self.add("STRASSE")
        self.assertEqual([r["id"] for r in self.search("über STRASSE")["items"]],[ident])
    def test_section_filter(self):
        wiki=self.add("Shared phrase","wiki")
        self.add("Shared phrase","news")
        self.assertEqual([r["id"] for r in self.search("Shared",section="wiki")["items"]],[wiki])
        status,v=self.req("GET",ROOT+"/feed",query="section=wiki")
        self.assertEqual(status,200)
        self.assertEqual([r["id"] for r in v["items"]],[wiki])
    def test_hidden_and_legacy_pending_excluded_everywhere(self):
        root=self.add("secretly hidden test")
        reply=self.add("secretly hidden reply",parent=root)
        self.trial.operator_moderate(root,"reject")
        pending="a"*32
        with self.trial.transaction() as db:
            db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(pending,self.now,"wiki",None,"secretly pending test","pending"))
        self.assertEqual(self.search("secretly")["items"],[])
        self.assertEqual(self.req("GET",ROOT+"/feed")[1]["items"],[])
        self.assertEqual(self.req("GET",ROOT+"/topics")[1]["total_visible_records"],0)
        self.assertEqual(self.req("GET",ROOT+"/graph")[1]["included_records"],0)
        for ident in (root,reply,pending):
            self.assertEqual(self.req("GET",ROOT+"/thread/"+ident)[0],404)
        self.assertEqual(self.trial.aggregate()["stored"],3)
    def test_thread(self):
        root=self.add("Root")
        child=self.add("Reply one",parent=root)
        other=self.add("Unrelated","news")
        for ident in (root,child):
            status,v=self.req("GET",ROOT+"/thread/"+ident)
            self.assertEqual(status,200)
            self.assertEqual(v["root"]["id"],root)
            self.assertEqual([r["id"] for r in v["replies"]],[child])
            self.assertNotIn(other,json.dumps(v))
    def test_graph_real_edges(self):
        root=self.add("Root")
        child=self.add("Reply",parent=root)
        article=self.article()
        v=self.req("GET",ROOT+"/graph")[1]
        self.assertEqual(v["visible_records_total"],3)
        self.assertEqual(v["included_records"],3)
        ids={n["id"] for n in v["nodes"]}
        self.assertIn(article,ids)
        self.assertIn({"from":child,"to":root,"kind":"reply_to"},v["edges"])
        self.assertEqual(len([e for e in v["edges"] if e["kind"]=="reply_to"]),1)
        self.assertTrue(all(e["from"] in ids and e["to"] in ids for e in v["edges"]))
    def test_feed_pagination(self):
        ids=[]
        for i in range(PAGE+4):
            self.now+=60
            ids.append(self.add("page item "+str(i)))
        v=self.req("GET",ROOT+"/feed")[1]
        self.assertEqual(len(v["items"]),PAGE)
        w=self.req("GET",ROOT+"/feed",query="before="+v["next_cursor"])[1]
        self.assertEqual(len(w["items"]),4)
        self.assertIsNone(w["next_cursor"])
        self.assertEqual({r["id"] for r in v["items"]+w["items"]},set(ids))
    def test_search_pagination_when_matches_are_sparse(self):
        with self.trial.transaction() as db:
            for i in range(SCAN_LIMIT+1):
                db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(format(i+1,"032x"),self.now+i,"wiki",None,"needle" if i==0 else "unrelated","approved"))
        v=self.search("needle")
        self.assertFalse(v["complete"])
        self.assertEqual(v["items"],[])
        self.assertEqual(v["scanned"],SCAN_LIMIT)
        w=self.search("needle",before=v["next_cursor"])
        self.assertTrue(w["complete"])
        self.assertEqual(len(w["items"]),1)
    def test_search_pagination_limit(self):
        ids=[self.add("match") for _ in range(4)]
        v=self.search("match",limit=2)
        w=self.search("match",limit=2,before=v["next_cursor"])
        self.assertEqual({r["id"] for r in v["items"]+w["items"]},set(ids))
    def test_invalid_queries(self):
        for body in ({},{"query":""},{"query":123},{"query":"a","limit":True},{"query":"a","section":"private"},{"query":"a","before":"bad"},{"query":"a","extra":"x"}):
            self.assertEqual(self.req("POST",ROOT+"/search",body)[0],400)
        for q in ("before=bad","section=unknown","q=foo","section=wiki&section=news"):
            self.assertEqual(self.req("GET",ROOT+"/feed",query=q)[0],400)
    def test_request_boundaries(self):
        self.assertEqual(self.req("POST",ROOT+"/search",raw=b"x"*4097)[0],413)
        self.assertEqual(self.req("POST",ROOT+"/search",raw=b"{")[0],400)
        self.assertEqual(self.req("POST",ROOT+"/search",{"query":"a"},HTTP_ORIGIN="https://unrelated.invalid")[0],403)
        self.assertEqual(self.req("POST",ROOT+"/search",{"query":"a"},CONTENT_TYPE="text/plain")[0],415)
        self.assertEqual(self.req("POST",ROOT+"/feed",{})[0],405)
        self.assertEqual(self.req("GET",ROOT+"/private")[0],404)
        self.assertEqual(self.req("GET",PREFIX+"/private")[0],404)
    def test_read_only_no_mutation(self):
        ident=self.add("immutable record")
        before=self.path.read_bytes()
        self.world.feed()
        self.world.graph()
        self.world.topics()
        self.world.thread(ident)
        self.world.search({"query":"immutable"})
        self.assertEqual(self.path.read_bytes(),before)
    def test_dedicated_database(self):
        with self.assertRaises(ValueError):PublicWorld(Path(self.tmp.name)/"community.sqlite3")

if __name__=="__main__":unittest.main()
