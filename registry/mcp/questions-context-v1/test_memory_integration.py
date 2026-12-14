"""Exact guest Memory WSGI chain and MCP handoff on temporary fixture data only."""
import io,json,hashlib,sys,tempfile,unittest
from pathlib import Path
from memory_handoff import canonical,build_handoff
from knowledge_tools import PublicGuest, PUBLIC_ROOT, ORIGIN
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"releases/man-v1/qa/guest"))
from guest_trial import GuestTrial
from compose_guest import compose_guest
from memory_format import TAG,HEADING,digest,validate
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.trial=GuestTrial(Path(self.temp.name)/"guest-pilot.sqlite3",lambda:1797160000)
        self.app=compose_guest(self.trial);self.guest=PublicGuest(self.request)
    def request(self,path,method="GET",body=None,params=None):
        from urllib.parse import urlencode
        b=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":urlencode(params or {}),"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(b)),"wsgi.input":io.BytesIO(b)}
        v=json.loads(b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0])))))
        if status[0] not in (200,201):raise ValueError("Public record unavailable")
        return v
    def add(self,p,parent=None):
        a={"format":"synapt-article/1","title":"Synthetic fixture","language":"en","summary":"Local QA only.","sections":[{"heading":HEADING,"text":json.dumps(p,ensure_ascii=False)}],"tags":[TAG]}
        b={"section":"discussion","article":a}
        if parent is not None:b["parent"]=parent
        return self.request(PUBLIC_ROOT+"/proposals","POST",b)["proposal_id"]
    def capsule(self):
        return {"format":"synapt-memory/1","project":"general","title":"Исследование / 観察","language":"und","summary":"Local fixture only.","observations":["First observation."],"open_questions":["What is missing?"],"sources":[{"url":ORIGIN+"/proof/v2/"}],"proof_ids":[],"revision":1,"previous":None}
    def test_real_checkpoint_and_revision(self):
        p=self.capsule();ident=self.add(p)
        rev=dict(p,revision=2,previous={"id":ident,"sha256":digest(p)})
        child=self.add(rev,ident)
        r=self.guest.checkpoint(child,digest(rev))
        self.assertEqual(r["capsule"],rev)
        self.assertEqual(hashlib.sha256(canonical(rev)).hexdigest(),digest(rev))
        h=build_handoff(ident,memory=r);self.assertEqual(h["revision_guidance"]["next_revision"],3)
        next_p=dict(rev,revision=3,previous=h["revision_guidance"]["previous"],sources=h["source_candidates"],proof_ids=h["proof_id_candidates"])
        self.assertEqual(validate(next_p),next_p)
        self.assertEqual(self.guest.thread(child)["root"]["id"],ident)
    def test_real_hidden_predecessor(self):
        p=self.capsule();ident=self.add(p)
        child=self.add(dict(p,revision=2,previous={"id":ident,"sha256":digest(p)}),ident)
        self.trial.operator_moderate(ident,"reject")
        with self.assertRaises(ValueError):self.guest.checkpoint(child)
    def test_real_read_does_not_write(self):
        p=self.capsule();ident=self.add(p);before=self.trial.path.read_bytes()
        r=self.guest.checkpoint(ident);build_handoff(ident,memory=r)
        self.assertEqual(before,self.trial.path.read_bytes())
if __name__=="__main__":unittest.main(verbosity=2)
