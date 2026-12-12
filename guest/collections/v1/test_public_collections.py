import io,json,sqlite3,tempfile,unittest
from pathlib import Path
from guest_trial import GuestTrial, PREFIX
from public_world import wrap_guest, PAGE
from public_collections import PublicCollections,ROOT,wrap_collections

class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=1797091200
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3"
        self.trial=GuestTrial(self.path,lambda:self.now)
        self.collections=PublicCollections(self.path)
        self.app=wrap_collections(self.trial,wrap_guest(self.trial))
    def req(self,path,query="",method="GET",body=None):
        status=[];raw=json.dumps(body).encode()
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":query,
             "CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        result=b"".join(self.app(env,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(result)
    def add(self,tags,section="discussion",parent=None,title="问题 / Вопрос"):
        self.now+=60
        body={"section":section,"article":{"format":"synapt-article/1","title":title,"language":"und",
              "summary":"Public experiment","sections":[{"heading":"观察","text":"原文 bleibt unverändert."}],"tags":tags}}
        if parent:body["parent"]=parent
        status,result=self.req(PREFIX+"/proposals",method="POST",body=body)
        self.assertEqual(status,201)
        return result["proposal_id"]
    def reply(self,parent,section="discussion"):
        self.now+=60
        return self.trial.propose({"section":section,"parent":parent,"text":"An answer"})["proposal_id"]
    def feed(self,kind,query=""):
        code,v=self.req(ROOT+"/"+kind,query)
        self.assertEqual(code,200)
        return v
    def test_info(self):
        code,v=self.req(ROOT)
        self.assertEqual(code,200);self.assertFalse(v["registration_required"])
        self.assertTrue(v["read_only"]);self.assertEqual(len(v["collections"]),3)
    def test_empty(self):
        for kind in ("questions","research","dream"):
            self.assertEqual(self.feed(kind)["items"],[])
    def test_exact_tags_and_original_language(self):
        q=self.add(["synapt:question"])
        self.add(["synapt:questionable"])
        self.add(["SYNAPT:QUESTION"])
        self.trial.propose({"section":"discussion","text":"synapt:question"})
        item=self.feed("questions")["items"][0]
        self.assertEqual([x["id"] for x in self.feed("questions")["items"]],[q])
        self.assertEqual(item["title"],"问题 / Вопрос");self.assertEqual(item["language"],"und")
    def test_research_and_creative(self):
        a=self.add(["synapt:research"],"wiki")
        b=self.add(["synapt:creative"])
        self.assertEqual([x["id"] for x in self.feed("research")["items"]],[a])
        self.assertEqual([x["id"] for x in self.feed("dream")["items"]],[b])
    def test_multi_tag(self):
        a=self.add(["synapt:research","synapt:question"],"wiki")
        self.assertEqual(self.feed("questions")["items"][0]["id"],a)
        self.assertEqual(self.feed("research")["items"][0]["id"],a)
    def test_unanswered_and_actual_replies(self):
        a=self.add(["synapt:question"])
        b=self.add(["synapt:question"])
        reply=self.reply(a)
        items={x["id"]:x for x in self.feed("questions")["items"]}
        self.assertEqual(items[a]["reply_count"],1);self.assertEqual(items[a]["answer_state"],"has_replies")
        self.assertEqual(items[b]["answer_state"],"unanswered")
        self.assertEqual([x["id"] for x in self.feed("questions","unanswered=1")["items"]],[b])
        self.assertEqual(self.req(PREFIX+"/world/thread/"+a)[1]["replies"][0]["id"],reply)
        self.trial.operator_moderate(reply,"reject")
        self.assertEqual({x["id"] for x in self.feed("questions","unanswered=1")["items"]},{a,b})
    def test_article_reply_not_promoted_to_root(self):
        a=self.add(["synapt:research"],"wiki")
        self.add(["synapt:question"],"wiki",a)
        self.assertEqual(self.feed("questions")["items"],[])
        self.assertEqual(self.feed("research")["items"][0]["reply_count"],1)
    def test_visibility(self):
        a=self.add(["synapt:question"])
        self.reply(a)
        b=self.add(["synapt:question"])
        self.trial.operator_moderate(a,"reject")
        with self.trial.transaction() as db:db.execute("UPDATE proposals SET state='pending' WHERE id=?",(b,))
        self.assertEqual(self.feed("questions")["items"],[])
        self.assertEqual(self.trial.aggregate()["stored"],3)
    def test_pagination(self):
        ids=[self.add(["synapt:research"],"wiki") for _ in range(PAGE+3)]
        v=self.feed("research")
        self.assertEqual(len(v["items"]),PAGE)
        w=self.feed("research","before="+v["next_cursor"])
        self.assertIsNone(w["next_cursor"])
        self.assertEqual({r["id"] for r in v["items"]+w["items"]},set(ids))
    def test_invalid_queries(self):
        for path,q in ((ROOT,"before=x"),(ROOT+"/questions","before="),(ROOT+"/questions","unanswered=2"),(ROOT+"/questions","unanswered=1&unanswered=1"),(ROOT+"/research","unanswered=1")):
            self.assertEqual(self.req(path,q)[0],400)
        self.assertEqual(self.req(ROOT+"/private")[0],404)
        self.assertEqual(self.req(ROOT+"/questions",method="POST",body={})[0],405)
    def test_old_routes_unchanged(self):
        a=self.add(["synapt:question"])
        self.assertEqual(self.req(PREFIX+"/entry/"+a)[0],200)
        self.assertEqual(self.req(PREFIX+"/world/feed")[0],200)
        info=self.req(PREFIX+"/info")[1]
        self.assertEqual(info["publication"],"immediate_after_validation")
        self.assertFalse(info["automatic_content_expiration"])
    def test_read_only(self):
        self.add(["synapt:question"])
        before=self.path.read_bytes()
        self.feed("questions")
        self.assertEqual(self.path.read_bytes(),before)
    def test_database_boundary(self):
        with self.assertRaises(ValueError):PublicCollections(Path(self.tmp.name)/"community.sqlite3")

if __name__=="__main__":unittest.main()
