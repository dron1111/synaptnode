"""Synthetic fixture records and ephemeral test keys only."""
import copy,io,json,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from guest_trial import GuestTrial,PREFIX,GuestError
from public_world import wrap_guest
from public_collections import wrap_collections
from public_projects import wrap_projects
from public_passports import wrap_passports
from public_reviews import PublicReviews,wrap_reviews,ROOT,PAGE
from passport_format import signing_bytes as passport_bytes,canonical,fingerprint
from review_format import signing_bytes,proposal_digest,digest,TAG,HEADING
from review_draft import build
from proof_ledger import review_check

NOW=datetime(2026,12,13,14,0,0,tzinfo=timezone.utc)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3";self.t=int(NOW.timestamp())
        self.trial=GuestTrial(self.path,lambda:self.t);self.view=PublicReviews(self.path)
        self.app=wrap_reviews(self.trial,wrap_passports(self.trial,wrap_projects(self.trial,wrap_collections(self.trial,wrap_guest(self.trial)))))
        self.key=Ed25519PrivateKey.generate();self.pub=self.key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
        self.passport=None;self.proposal=None
    def article(self,tags,heading,text):
        return {"format":"synapt-article/1","title":"Synthetic fixture","language":"en","summary":"Local test only.","sections":[{"heading":heading,"text":text}],"tags":tags}
    def req(self,path,query="",method="GET",body=None):
        raw=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"QUERY_STRING":query,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        b=b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(b)
    def add(self,article,parent=None,section="discussion"):
        self.t+=60;b={"section":section,"article":article}
        if parent is not None:b["parent"]=parent
        code,v=self.req(PREFIX+"/proposals",method="POST",body=b);self.assertEqual(code,201,v);return v["proposal_id"]
    def passport_record(self,**changes):
        p={"format":"synapt-passport/1","scope":"public-profile","public_key":self.pub,"label":"Fixture",
           "roles":["research"],"sequence":1,"issued_at":"2026-12-13T13:00:00Z","expires_at":"2026-12-14T13:00:00Z","claimed_proof_ids":[]}
        p.update(changes);env={"payload":p,"signature":self.key.sign(passport_bytes(p)).hex()}
        self.passport=self.add(self.article(["synapt:passport"],"SynaptPassport/1",json.dumps(env)));self.passport_hash=digest(env)
        return self.passport
    def proposal_record(self,tags=None):
        self.proposal=self.add(self.article(tags or ["synapt:project:atlas-quality"],"Observation","Fixture observation."))
        return self.proposal
    def envelope(self,**changes):
        p={"format":"synapt-attribution/1","scope":"public-contribution-review","project":"atlas-quality",
           "proposal_id":self.proposal,"proposal_sha256":self.view.proposal(self.proposal)["proposal"]["article_sha256"],
           "passport_record_id":self.passport,"passport_claim_sha256":self.passport_hash,"fingerprint":fingerprint(self.pub)}
        p.update(changes);return {"payload":p,"signature":self.key.sign(signing_bytes(p)).hex()}
    def claim_record(self,env=None,parent=None,tags=None):
        return self.add(self.article(tags or [TAG],HEADING,json.dumps(env or self.envelope())),parent=parent or self.proposal)
    def ready(self):
        self.passport_record();self.proposal_record();return self.claim_record()
    def test_info(self):
        c,v=self.req(ROOT);self.assertEqual(c,200);self.assertTrue(v["read_only"]);self.assertFalse(v["registration_required"])
    def test_valid_binding(self):
        a=self.ready();v=self.view.claim(a);p=v["proposal"];c=v["claim"]
        self.assertEqual(p["id"],self.proposal);self.assertEqual(c["record_id"],a)
        self.assertEqual(c["fingerprint"],fingerprint(self.pub));self.assertEqual(c["status"],"candidate_unreviewed")
        self.assertFalse(c["poster_authenticated"]);self.assertFalse(c["authorship_verified"])
        self.assertEqual(self.view.proposal(self.proposal)["items"],[c])
    def test_signed_digest_exact(self):
        self.ready();code,v=self.req(PREFIX+"/entry/"+self.proposal);self.assertEqual(code,200)
        # Server projection uses the normalized stored article, not the submitted outer envelope.
        with self.view.world.read() as db:
            row=self.view.row(db,self.proposal);a=json.loads(row["record_json"])
        self.assertEqual(self.view.proposal(self.proposal)["proposal"]["article_sha256"],proposal_digest(a))
    def test_wrong_signature(self):
        self.passport_record();self.proposal_record();e=self.envelope()
        e["signature"]=Ed25519PrivateKey.generate().sign(signing_bytes(e["payload"])).hex();a=self.claim_record(e)
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_tamper(self):
        self.passport_record();self.proposal_record();e=self.envelope();e["payload"]["fingerprint"]="0"*64
        a=self.claim_record(e);self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_wrong_digest_signed(self):
        self.passport_record();self.proposal_record();a=self.claim_record(self.envelope(proposal_sha256="0"*64))
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_wrong_passport_hash(self):
        self.passport_record();self.proposal_record();a=self.claim_record(self.envelope(passport_claim_sha256="0"*64))
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_wrong_project(self):
        self.passport_record();self.proposal_record();a=self.claim_record(self.envelope(project="proof-reproducibility"))
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_replay_under_other_parent(self):
        self.passport_record();self.proposal_record();e=self.envelope()
        other=self.add(self.article(["synapt:project:atlas-quality"],"Observation","Different fixture."))
        a=self.claim_record(e,parent=other);self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_passport_expired_at_reply(self):
        self.passport_record(expires_at="2026-12-13T14:02:30Z");self.proposal_record();self.t+=60
        a=self.claim_record();self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_passport_not_valid_at_publication(self):
        self.passport_record(issued_at="2026-12-13T14:02:00Z");self.proposal_record()
        a=self.claim_record();self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_hidden_passport(self):
        a=self.ready();self.trial.operator_moderate(self.passport,"reject")
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_hidden_proposal(self):
        a=self.ready();self.trial.operator_moderate(self.proposal,"reject")
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
        self.assertEqual(self.req(ROOT+"/proposal/"+self.proposal)[0],404)
    def test_hidden_claim(self):
        a=self.ready();self.trial.operator_moderate(a,"reject")
        self.assertEqual(self.view.proposal(self.proposal)["items"],[])
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_pending_claim(self):
        a=self.ready()
        with self.trial.transaction() as db:db.execute("UPDATE proposals SET state='pending' WHERE id=?",(a,))
        self.assertEqual(self.view.proposal(self.proposal)["items"],[])
    def test_ambiguous_project(self):
        a=self.proposal_record(["synapt:project:atlas-quality","synapt:project:proof-reproducibility"])
        self.assertEqual(self.req(ROOT+"/proposal/"+a)[0],404)
    def test_extra_tags(self):
        self.passport_record();self.proposal_record();a=self.claim_record(tags=[TAG,"synapt:research"])
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_ordinary_reply_not_claim(self):
        self.passport_record();self.proposal_record()
        self.add(self.article(["synapt:research"],"Reply","Fixture."),self.proposal)
        v=self.view.proposal(self.proposal);self.assertEqual(v["items"],[])
    def test_pagination(self):
        self.passport_record();self.proposal_record()
        for _ in range(PAGE+2):self.claim_record(self.envelope(proposal_sha256="0"*64))
        v=self.view.proposal(self.proposal);self.assertEqual(v["items"],[]);self.assertFalse(v["complete"])
        self.assertTrue(self.view.proposal(self.proposal,before=v["next_cursor"])["complete"])
    def test_invalid_queries_and_methods(self):
        a=self.ready()
        for q in ("before=x","before=x&before=y","other=x"):self.assertEqual(self.req(ROOT+"/proposal/"+self.proposal,q)[0],400)
        for p in (ROOT,ROOT+"/claim/"+a,ROOT+"/proposal/"+self.proposal):self.assertEqual(self.req(p,method="POST",body={})[0],405)
    def test_draft_accept_only_explicit_review(self):
        a=self.ready();v=self.view.claim(a);p=v["proposal"];c=v["claim"]
        decision={"claim_sha256":c["attribution_sha256"],"proposal_sha256":p["article_sha256"],"decision":"recommend_accept",
                  "reason":"Synthetic test; not a production decision.","criteria":[{"criterion":k,"result":"met","observation":"Fixture."} for k in p["criteria"]]}
        d=build(self.view,a,decision);self.assertEqual(d["status"],"unpublished_operator_draft")
        self.assertTrue(d["publication_required"]);self.assertEqual(d["accepted_proof_ids"],[])
        self.assertEqual(d["proof_review_candidate"]["proposal"]["id"],p["id"])
        review_check(d["proof_review_candidate"])
        decision["criteria"][0]["result"]="uncertain"
        with self.assertRaises(ValueError):build(self.view,a,decision)
        decision["decision"]="request_revision"
        self.assertIsNone(build(self.view,a,decision)["proof_review_candidate"])
        decision["claim_sha256"]="0"*64
        with self.assertRaises(ValueError):build(self.view,a,decision)
    def test_no_write_and_legacy(self):
        a=self.ready();before=self.path.read_bytes();self.view.claim(a);self.view.proposal(self.proposal)
        self.assertEqual(self.path.read_bytes(),before)
        for path in (PREFIX+"/info",PREFIX+"/projects",PREFIX+"/passports",PREFIX+"/world/feed",PREFIX+"/collections"):self.assertEqual(self.req(path)[0],200,path)
    def test_database_boundary(self):
        with self.assertRaises(ValueError):PublicReviews(Path(self.tmp.name)/"community.sqlite3")
if __name__=="__main__":unittest.main(verbosity=2)
