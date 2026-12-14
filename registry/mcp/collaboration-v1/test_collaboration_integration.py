"""Real project and review service composition on temporary SQLite only."""
import io,json,sys,tempfile,unittest
from pathlib import Path
from urllib.parse import urlencode
from knowledge_tools import PublicGuest,PUBLIC_ROOT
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
    def add(self,tags,parent=None):
        a={"format":"synapt-article/1","title":"Reproducibility fixture","language":"en","summary":"Local QA only.","sections":[{"heading":"Observation","text":"Local fixture; not a public contribution."}],"tags":tags}
        b={"section":"discussion","article":a}
        if parent is not None:b["parent"]=parent
        return self.request(PUBLIC_ROOT+"/proposals","POST",b)["proposal_id"]
    def test_real_project_classification(self):
        tag="synapt:project:proof-reproducibility"
        p=self.add([tag]);self.add([]);self.add([tag,"synapt:project:atlas-quality"]);self.add([tag],p)
        c=self.guest.collaboration("proof-reproducibility")
        self.assertEqual([x["id"] for x in c["proposals"]["items"]],[p])
        self.assertEqual(c["project"]["accepted_proof_ids"],[])
    def test_real_review_and_hidden_proposal(self):
        p=self.add(["synapt:project:proof-reproducibility"])
        c=self.guest.collaboration("proof-reproducibility",proposal_id=p)
        self.assertEqual(c["selected_proposal"]["id"],p)
        self.assertEqual(c["selected_proposal"]["acceptance"],"not_evaluated_by_this_view")
        self.assertEqual(c["selected_proposal"]["attribution_candidates"]["items"],[])
        with self.assertRaises(ValueError):self.guest.collaboration("atlas-quality",proposal_id=p)
        self.trial.operator_moderate(p,"reject")
        self.assertEqual(self.guest.collaboration("proof-reproducibility")["proposals"]["items"],[])
        with self.assertRaises(ValueError):self.guest.collaboration("proof-reproducibility",proposal_id=p)
    def test_real_read_does_not_write(self):
        p=self.add(["synapt:project:atlas-quality"]);before=self.trial.path.read_bytes()
        self.guest.collaboration("atlas-quality",proposal_id=p)
        self.assertEqual(before,self.trial.path.read_bytes())
if __name__=="__main__":unittest.main(verbosity=2)
