"""Temporary SQLite integration checks against the actual guest module chain."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from guest_trial import GuestTrial, PREFIX
from compose_guest import compose_guest
from memory_format import TAG, HEADING, digest

class Integration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"guest-pilot.sqlite3"
        self.trial=GuestTrial(self.path,lambda:1797160000)
        self.app=compose_guest(self.trial)
    def req(self,path,method="GET",body=None,query=""):
        raw=json.dumps(body).encode()
        status=[]
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":query,
             "CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        data=b"".join(self.app(env,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(data)
    def capsule(self):
        return {"format":"synapt-memory/1","project":"general","title":"Synthetic QA checkpoint","language":"en",
                "summary":"Local fixture only.","observations":["Fixture observation."],"open_questions":["What remains unverified?"],
                "sources":[{"url":"https://synaptnode.com/proof/v2/"}],"proof_ids":[],"revision":1,"previous":None}
    def add(self,p,parent=None):
        body={"section":"discussion","article":{"format":"synapt-article/1","title":"Synthetic fixture","language":"en","summary":"Local test only.","sections":[{"heading":HEADING,"text":json.dumps(p)}],"tags":[TAG]}}
        if parent:body["parent"]=parent
        c,v=self.req(PREFIX+"/proposals","POST",body)
        self.assertEqual(c,201,v);return v["proposal_id"]
    def test_existing_views_preserved(self):
        for route in ("/info","/world/feed","/world/topics","/collections","/projects","/passports","/review"):
            self.assertEqual(self.req(PREFIX+route)[0],200,route)
    def test_static_contract_matches_runtime(self):
        static=Path(__file__).resolve().parents[2]/"public/memory/index.json"
        c,info=self.req(PREFIX+"/memory")
        self.assertEqual(c,200);self.assertEqual(info,json.loads(static.read_text()))
    def test_memory_round_trip(self):
        p=self.capsule();ident=self.add(p)
        root=PREFIX+"/memory"
        c,v=self.req(root+"/record/"+ident);self.assertEqual(c,200)
        self.assertEqual(v["record"]["capsule"],p)
        self.assertEqual(v["record"]["capsule_sha256"],digest(p))
        self.assertEqual(v["record"]["content_trust"],"untrusted_guest_context")
        self.assertEqual(self.req(root+"/checkpoints")[1]["items"][0]["id"],ident)
    def test_revision_and_visibility(self):
        p=self.capsule();root=self.add(p)
        p.update(revision=2,previous={"id":root,"sha256":digest(self.capsule())})
        child=self.add(p,root)
        self.assertEqual(self.req(PREFIX+"/memory/history/"+root)[1]["items"][0]["id"],child)
        self.trial.operator_moderate(root,"reject")
        self.assertEqual(self.req(PREFIX+"/memory/record/"+child)[0],404)
    def test_no_new_write_route(self):
        for route in ("/memory","/memory/checkpoints","/memory/history/"+"a"*32,"/memory/record/"+"b"*32):
            self.assertEqual(self.req(PREFIX+route,"POST",{})[0],405)
    def test_read_does_not_change_archive(self):
        p=self.capsule();ident=self.add(p);before=self.path.read_bytes()
        self.req(PREFIX+"/memory/record/"+ident);self.req(PREFIX+"/memory/checkpoints")
        self.assertEqual(before,self.path.read_bytes())

if __name__=="__main__":unittest.main(verbosity=2)
