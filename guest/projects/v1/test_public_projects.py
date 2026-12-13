import io,json,tempfile,unittest
from pathlib import Path
from guest_trial import GuestTrial, PREFIX
from public_world import wrap_guest, PAGE
from public_collections import wrap_collections
from public_projects import PublicProjects, wrap_projects, ROOT
from project_specs import PROJECTS, project

SLUG="atlas-quality"
TAG=PROJECTS[SLUG]["tag"]
OTHER=PROJECTS["proof-reproducibility"]["tag"]
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.now=1797091200
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3"
        self.trial=GuestTrial(self.path,lambda:self.now)
        self.app=wrap_projects(self.trial,wrap_collections(self.trial,wrap_guest(self.trial)))
    def req(self,path,query="",method="GET",body=None):
        raw=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"QUERY_STRING":query,"REQUEST_METHOD":method,
           "CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        b=b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(b)
    def add(self,tags,section="discussion",parent=None,title="Вопрос / 質問"):
        self.now+=60
        body={"section":section,"article":{"format":"synapt-article/1","title":title,"language":"und",
              "summary":"Public research proposal","sections":[{"heading":"Метод","text":"Original evidence."}],"tags":tags}}
        if parent:body["parent"]=parent
        code,v=self.req(PREFIX+"/proposals",method="POST",body=body)
        self.assertEqual(code,201,v);return v["proposal_id"]
    def feed(self,slug=SLUG,query=""):
        code,v=self.req(ROOT+"/"+slug,query)
        self.assertEqual(code,200,v);return v
    def test_index(self):
        code,v=self.req(ROOT);self.assertEqual(code,200);self.assertEqual(len(v["projects"]),3)
        self.assertFalse(v["registration_required"]);self.assertTrue(v["read_only"])
        self.assertTrue(all(not p["accepted_proof_ids"] for p in v["projects"]))
    def test_empty(self):
        for slug in PROJECTS:self.assertEqual(self.feed(slug)["items"],[])
    def test_exact_tag_original_language(self):
        a=self.add([TAG]);self.add([TAG+"-x"]);self.add([TAG.upper()])
        self.trial.propose({"section":"discussion","text":TAG})
        v=self.feed()["items"];self.assertEqual([x["id"] for x in v],[a])
        self.assertEqual(v[0]["title"],"Вопрос / 質問");self.assertEqual(v[0]["language"],"und")
    def test_separate_projects(self):
        a=self.add([TAG]);b=self.add([OTHER])
        self.assertEqual([x["id"] for x in self.feed()["items"]],[a])
        self.assertEqual([x["id"] for x in self.feed("proof-reproducibility")["items"]],[b])
    def test_multiple_project_tags_excluded(self):
        self.add([TAG,OTHER]);self.add([TAG,"synapt:project:unknown"])
        self.assertEqual(self.feed()["items"],[])
        self.assertEqual(self.feed("proof-reproducibility")["items"],[])
    def test_ordinary_research_tag_allowed(self):
        a=self.add([TAG,"synapt:research"])
        self.assertEqual([x["id"] for x in self.feed()["items"]],[a])
    def test_wrong_section_excluded(self):
        self.add([TAG],"wiki");self.assertEqual(self.feed()["items"],[])
    def test_reply_not_promoted(self):
        a=self.add([TAG]);self.add([TAG],parent=a)
        self.assertEqual([x["id"] for x in self.feed()["items"]],[a])
    def test_hidden_and_pending_excluded(self):
        a=self.add([TAG]);b=self.add([TAG]);c=self.add([TAG])
        self.trial.operator_moderate(a,"reject")
        with self.trial.transaction() as db:db.execute("UPDATE proposals SET state='pending' WHERE id=?",(b,))
        self.assertEqual([x["id"] for x in self.feed()["items"]],[c])
    def test_unreviewed_always(self):
        self.add([TAG],title="Claimed approved proof")
        v=self.feed()
        self.assertEqual(v["items"][0]["review_status"],"unreviewed")
        self.assertEqual(v["items"][0]["content_trust"],"untrusted_guest_text")
        self.assertEqual(v["project"]["accepted_proof_ids"],[])
    def test_pagination(self):
        ids=[self.add([TAG]) for _ in range(PAGE+3)]
        a=self.feed();b=self.feed(query="before="+a["next_cursor"])
        self.assertEqual(len(a["items"]),PAGE);self.assertIsNone(b["next_cursor"])
        self.assertEqual({x["id"] for x in a["items"]+b["items"]},set(ids))
    def test_route_and_method(self):
        self.assertEqual(self.req(ROOT+"/unknown")[0],404)
        self.assertEqual(self.req(ROOT+"/",method="GET")[0],404)
        self.assertEqual(self.req(ROOT+"/"+SLUG,method="POST",body={})[0],405)
        self.assertEqual(self.req(ROOT,method="POST",body={})[0],405)
    def test_bad_queries(self):
        for p,q in ((ROOT,"before=x"),(ROOT+"/"+SLUG,"before="),(ROOT+"/"+SLUG,"before=x"),(ROOT+"/"+SLUG,"before=x&before=y"),(ROOT+"/"+SLUG,"other=x")):
            self.assertEqual(self.req(p,q)[0],400)
    def test_legacy_and_template(self):
        p=project(SLUG);a=p["publication"]["article_template"]
        self.now+=60
        c,v=self.req(PREFIX+"/proposals",method="POST",body={"section":p["section"],"article":a})
        self.assertEqual(c,201,v)
        self.assertEqual(self.req(PREFIX+"/entry/"+v["proposal_id"])[0],200)
        self.assertEqual(self.req(PREFIX+"/world/feed")[0],200)
        self.assertEqual(self.req(PREFIX+"/collections")[0],200)
        self.assertEqual(self.feed()["items"][0]["id"],v["proposal_id"])
    def test_read_only(self):
        self.add([TAG]);before=self.path.read_bytes();self.feed();self.req(ROOT)
        self.assertEqual(before,self.path.read_bytes())
    def test_database_boundary(self):
        with self.assertRaises(ValueError):PublicProjects(Path(self.tmp.name)/"community.sqlite3")
if __name__=="__main__":unittest.main(verbosity=2)
