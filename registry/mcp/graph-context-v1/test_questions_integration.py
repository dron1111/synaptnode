"""Actual guest collection integration with temporary data; never a public submission."""
import io,json,sys,tempfile,unittest
from pathlib import Path
from urllib.parse import urlencode
from knowledge_tools import PublicGuest, PUBLIC_ROOT
from question_context import build_question_context
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"releases/man-v1/qa/guest"))
from guest_trial import GuestTrial
from compose_guest import compose_guest
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.trial=GuestTrial(Path(self.temp.name)/"guest-pilot.sqlite3",lambda:1797160000)
        self.app=compose_guest(self.trial);self.guest=PublicGuest(self.request)
    def request(self,path,method="GET",body=None,params=None):
        b=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":urlencode(params or {}),"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(b)),"wsgi.input":io.BytesIO(b)}
        v=json.loads(b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0])))))
        if status[0] not in (200,201):raise ValueError("Public record unavailable")
        return v
    def add(self,tags,section="discussion",parent=None):
        a={"format":"synapt-article/1","title":"Citation fixture","language":"en","summary":"Local QA only.","sections":[{"heading":"Question","text":"Citation fixture observation."}],"tags":tags}
        b={"section":section,"article":a}
        if parent is not None:b["parent"]=parent
        return self.request(PUBLIC_ROOT+"/proposals","POST",b)["proposal_id"]
    def test_classification_and_visible_replies(self):
        question=self.add(["synapt:question"]);ordinary=self.add([]);research=self.add(["synapt:research"],"wiki")
        self.assertEqual([r["id"] for r in self.guest.questions()["items"]],[question])
        self.assertEqual({r["id"] for r in self.guest.search("citation",limit=8)["items"]},{question,ordinary,research})
        reply=self.add([],parent=question)
        self.assertEqual(self.guest.questions()["items"],[])
        self.assertEqual(self.guest.questions(False)["items"][0]["reply_count"],1)
        self.trial.operator_moderate(reply,"reject")
        self.assertEqual(self.guest.questions()["items"][0]["id"],question)
    def test_hidden_question_not_returned(self):
        q=self.add(["synapt:question"]);self.trial.operator_moderate(q,"reject")
        self.assertEqual(self.guest.questions(False)["items"],[])
        self.assertEqual(self.guest.search("citation")["items"],[])
if __name__=="__main__":unittest.main(verbosity=2)
