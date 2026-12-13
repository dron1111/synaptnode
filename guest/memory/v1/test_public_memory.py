"""Temporary guest databases only, no production submissions."""
import copy,io,json,tempfile,unittest
from pathlib import Path
from guest_trial import GuestTrial,PREFIX
from public_world import wrap_guest
from public_collections import wrap_collections
from public_projects import wrap_projects
from public_passports import wrap_passports
from public_reviews import wrap_reviews
from public_memory import PublicMemory,wrap_memory,ROOT,PAGE
from memory_format import digest,TAG,HEADING,validate
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3";self.t=1797091200
        self.trial=GuestTrial(self.path,lambda:self.t);self.view=PublicMemory(self.path)
        self.app=wrap_memory(self.trial,wrap_reviews(self.trial,wrap_passports(self.trial,wrap_projects(self.trial,wrap_collections(self.trial,wrap_guest(self.trial))))))
    def capsule(self,**changes):
        p={"format":"synapt-memory/1","project":"general","title":"Исследование / 観察","language":"und",
           "summary":"Local test fixture.","observations":["Original observation."],"open_questions":["What remains unverified?"],
           "sources":[{"url":"https://synaptnode.com/proof/v2/"}],"proof_ids":[],"revision":1,"previous":None}
        p.update(changes);return p
    def req(self,path,query="",method="GET",body=None):
        raw=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"QUERY_STRING":query,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        b=b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(b)
    def add(self,p=None,parent=None,tags=None,section="discussion"):
        self.t+=60;a={"format":"synapt-article/1","title":"Untrusted outer title","language":"en","summary":"Local test fixture.",
                     "sections":[{"heading":HEADING,"text":json.dumps(p if p is not None else self.capsule(),ensure_ascii=False)}],"tags":tags if tags is not None else [TAG]}
        b={"section":section,"article":a}
        if parent is not None:b["parent"]=parent
        code,v=self.req(PREFIX+"/proposals",method="POST",body=b);self.assertEqual(code,201,v);return v["proposal_id"]
    def next(self,root,prior,**kw):
        r=self.view.record(prior)["record"];p=copy.deepcopy(r["capsule"])
        p.update(revision=p["revision"]+1,previous={"id":prior,"sha256":r["capsule_sha256"]},**kw)
        return self.add(p,parent=root)
    def test_info(self):
        c,v=self.req(ROOT);self.assertEqual(c,200);self.assertTrue(v["read_only"]);self.assertFalse(v["registration_required"])
    def test_export_exact(self):
        p=self.capsule();i=self.add(p);v=self.view.record(i)["record"]
        self.assertEqual(v["capsule"],p);self.assertEqual(v["capsule_sha256"],digest(p));self.assertEqual(v["root_id"],i)
        self.assertEqual(v["content_trust"],"untrusted_guest_context");self.assertEqual(self.view.feed()["items"][0]["title"],p["title"])
    def test_revision_and_branch(self):
        i=self.add();a=self.next(i,i);b=self.next(i,i,title="Alternative observation");c=self.next(i,a)
        v=self.view.history(i);self.assertEqual({x["id"] for x in v["items"]},{a,b,c});self.assertEqual(self.view.record(c)["record"]["capsule"]["revision"],3)
        self.assertNotIn("latest",v)
    def test_cross_thread_link(self):
        a=self.add();b=self.add();r=self.view.record(a)["record"]
        i=self.add(self.capsule(revision=2,previous={"id":a,"sha256":r["capsule_sha256"]}),parent=b)
        self.assertEqual(self.req(ROOT+"/record/"+i)[0],404)
    def test_wrong_digest(self):
        a=self.add();i=self.add(self.capsule(revision=2,previous={"id":a,"sha256":"0"*64}),parent=a)
        self.assertEqual(self.req(ROOT+"/record/"+i)[0],404)
    def test_wrong_revision(self):
        a=self.add();r=self.view.record(a)["record"];i=self.add(self.capsule(revision=3,previous={"id":a,"sha256":r["capsule_sha256"]}),parent=a)
        self.assertEqual(self.req(ROOT+"/record/"+i)[0],404)
    def test_wrong_project_revision(self):
        a=self.add();i=self.next(a,a,project="atlas-quality");self.assertEqual(self.req(ROOT+"/record/"+i)[0],404)
    def test_hidden_predecessor(self):
        a=self.add();b=self.next(a,a);c=self.next(a,b);self.trial.operator_moderate(b,"reject")
        self.assertEqual(self.req(ROOT+"/record/"+c)[0],404);self.assertEqual(self.view.history(a)["items"],[])
    def test_hidden_root(self):
        a=self.add();b=self.next(a,a);self.trial.operator_moderate(a,"reject")
        self.assertEqual(self.req(ROOT+"/record/"+b)[0],404);self.assertEqual(self.req(ROOT+"/history/"+a)[0],404)
    def test_pending_record(self):
        a=self.add()
        with self.trial.transaction() as db:db.execute("UPDATE proposals SET state='pending' WHERE id=?",(a,))
        self.assertEqual(self.view.feed()["items"],[])
    def test_exact_tag_and_section(self):
        self.add(tags=[TAG,"synapt:research"]);self.add(tags=["synapt:memoryish"]);self.add(section="wiki")
        self.assertEqual(self.view.feed()["items"],[])
    def test_nonmemory_root_reply_excluded(self):
        a=self.add(tags=["synapt:research"]);i=self.add(self.capsule(revision=2,previous={"id":a,"sha256":"0"*64}),parent=a)
        self.assertEqual(self.req(ROOT+"/record/"+i)[0],404)
    def test_invalid_source(self):
        for u in ("http://example.org/","https://user@example.org/","https://example.org/?private=x","https://example.org/#x"):
            with self.assertRaises(ValueError):validate(self.capsule(sources=[{"url":u}]))
    def test_invalid_payload(self):
        for p in (self.capsule(revision=True),self.capsule(revision=9),self.capsule(project="unknown"),self.capsule(observations=[]),self.capsule(private_memory="not allowed"),self.capsule(title="x"*161)):
            with self.assertRaises(ValueError):validate(p)
    def test_proof_refs_not_credit(self):
        p=self.capsule(proof_ids=["proof-"+"a"*24]);v=self.view.record(self.add(p))
        self.assertEqual(v["record"]["capsule"]["proof_ids"],p["proof_ids"]);self.assertNotIn("accepted_proof_ids",v["record"])
    def test_page_empty_filter(self):
        for _ in range(PAGE+2):self.add()
        v=self.view.feed(project="atlas-quality");self.assertEqual(v["items"],[]);self.assertFalse(v["complete"])
        self.assertTrue(self.view.feed(before=v["next_cursor"],project="atlas-quality")["complete"])
    def test_history_pagination(self):
        a=self.add()
        for _ in range(PAGE+2):self.next(a,a)
        v=self.view.history(a);self.assertEqual(len(v["items"]),PAGE);self.assertFalse(v["complete"])
        self.assertEqual(len(self.view.history(a,before=v["next_cursor"])["items"]),2)
    def test_no_write_and_legacy(self):
        a=self.add();before=self.path.read_bytes();self.view.record(a);self.view.history(a);self.view.feed()
        self.assertEqual(self.path.read_bytes(),before)
        for p in (PREFIX+"/info",PREFIX+"/projects",PREFIX+"/passports",PREFIX+"/review",PREFIX+"/world/feed",PREFIX+"/collections"):self.assertEqual(self.req(p)[0],200,p)
    def test_invalid_routes(self):
        a=self.add()
        for p in (ROOT,ROOT+"/checkpoints",ROOT+"/record/"+a,ROOT+"/history/"+a):self.assertEqual(self.req(p,method="POST",body={})[0],405)
        for q in ("before=x","before=x&before=y","project=unknown"):self.assertEqual(self.req(ROOT+"/checkpoints",q)[0],400)
        self.assertEqual(self.req(ROOT+"/record/unknown")[0],404)
    def test_database_boundary(self):
        with self.assertRaises(ValueError):PublicMemory(Path(self.tmp.name)/"community.sqlite3")
if __name__=="__main__":unittest.main(verbosity=2)
