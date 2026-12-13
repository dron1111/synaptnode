"""Ephemeral test keys and synthetic temporary records only."""
import copy,io,json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from guest_trial import GuestTrial,PREFIX
from public_world import wrap_guest,PAGE
from public_collections import wrap_collections
from public_projects import wrap_projects
from public_passports import PublicPassports,wrap_passports,ROOT
from passport_format import verify,signing_bytes,parse_json,from_article,TAG,HEADING,fingerprint

NOW=datetime(2026,12,13,14,0,0,tzinfo=timezone.utc)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.key=Ed25519PrivateKey.generate()
        self.pub=self.key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3";self.t=int(NOW.timestamp())
        self.trial=GuestTrial(self.path,lambda:self.t)
        self.view=PublicPassports(self.path,lambda:NOW)
        self.fallback=wrap_projects(self.trial,wrap_collections(self.trial,wrap_guest(self.trial)))
        self.real_app=wrap_passports(self.trial,self.fallback)
        # Freeze the read view clock for deterministic validity tests.
        self.app=self.view_application
    def view_application(self,e,respond):
        return self.view.application(e,respond) if e["PATH_INFO"].startswith(ROOT) else self.fallback(e,respond)
    def envelope(self,**changes):
        p={"format":"synapt-passport/1","scope":"public-profile","public_key":self.pub,
           "label":"Research / Исследователь","roles":["research","review"],"sequence":1,
           "issued_at":"2026-12-13T13:00:00Z","expires_at":"2027-01-13T13:00:00Z","claimed_proof_ids":[]}
        p.update(changes)
        return {"payload":p,"signature":self.key.sign(signing_bytes(p)).hex()}
    def article(self,envelope=None,**changes):
        a={"format":"synapt-article/1","title":"Unverified outer title","language":"und",
           "summary":"Voluntary signed public profile claim.",
           "sections":[{"heading":HEADING,"text":json.dumps(envelope or self.envelope(),ensure_ascii=False)}],"tags":[TAG]}
        a.update(changes);return a
    def req(self,path,query="",method="GET",body=None):
        raw=json.dumps(body).encode();status=[]
        e={"PATH_INFO":path,"QUERY_STRING":query,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
        b=b"".join(self.app(e,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(b)
    def add(self,article=None,section="discussion",parent=None):
        self.t+=60;b={"section":section,"article":article or self.article()}
        if parent:b["parent"]=parent
        c,v=self.req(PREFIX+"/proposals",method="POST",body=b);self.assertEqual(c,201,v);return v["proposal_id"]
    def feed(self,q=""):
        c,v=self.req(ROOT+"/claims",q);self.assertEqual(c,200,v);return v
    def test_valid_signature(self):
        v=verify(self.envelope(),NOW)
        self.assertEqual(v["fingerprint"],fingerprint(self.pub));self.assertTrue(v["signature_valid"])
        self.assertFalse(v["poster_authenticated"]);self.assertEqual(v["accepted_proof_ids"],[])
        self.assertEqual(v["validity"],"within_signed_window")
    def test_payload_tamper(self):
        e=self.envelope();e["payload"]["label"]="Changed"
        with self.assertRaises(ValueError):verify(e,NOW)
    def test_wrong_signer(self):
        e=self.envelope();e["signature"]=Ed25519PrivateKey.generate().sign(signing_bytes(e["payload"])).hex()
        with self.assertRaises(ValueError):verify(e,NOW)
    def test_invalid_key_signature_encoding(self):
        for e in (self.envelope(public_key="00"),{**self.envelope(),"signature":"g"*128}):
            with self.assertRaises(ValueError):verify(e,NOW)
    def test_unknown_fields(self):
        with self.assertRaises(ValueError):verify(self.envelope(private_key="not permitted"),NOW)
    def test_duplicate_json_rejected(self):
        with self.assertRaises(ValueError):parse_json('{"payload":{},"payload":{}}')
    def test_invalid_scope(self):
        with self.assertRaises(ValueError):verify(self.envelope(scope="login"),NOW)
    def test_invalid_labels(self):
        for label in ("","a@b.example","<script>","bad\u202e", "x"*81):
            with self.assertRaises(ValueError):verify(self.envelope(label=label),NOW)
    def test_invalid_roles_and_sequence(self):
        for d in ({"roles":["review","research"]},{"roles":["research","research"]},{"roles":["admin"]},{"sequence":True},{"sequence":0}):
            with self.assertRaises(ValueError):verify(self.envelope(**d),NOW)
    def test_dates(self):
        for d in ({"expires_at":"2028-01-01T00:00:00Z"},{"issued_at":"2026-12-13T15:00:00Z"},{"expires_at":"2026-12-12T00:00:00Z"}):
            with self.assertRaises(ValueError):verify(self.envelope(**d),NOW)
        self.assertEqual(verify(self.envelope(expires_at="2026-12-13T13:30:00Z"),NOW)["validity"],"expired")
        self.assertEqual(verify(self.envelope(issued_at="2026-12-13T14:01:00Z"),NOW)["validity"],"not_yet_valid")
    def test_claimed_proofs_not_credit(self):
        v=verify(self.envelope(claimed_proof_ids=["proof-"+"a"*24]),NOW)
        self.assertEqual(len(v["claimed_proof_ids"]),1);self.assertEqual(v["accepted_proof_ids"],[])
    def test_read_only_info(self):
        c,v=self.req(ROOT);self.assertEqual(c,200);self.assertTrue(v["read_only"]);self.assertFalse(v["registration_required"])
    def test_valid_feed_detail(self):
        a=self.add();v=self.feed()["items"][0]
        self.assertEqual(v["record_id"],a);self.assertEqual(v["label"],"Research / Исследователь")
        self.assertNotEqual(v["label"],"Unverified outer title")
        c,d=self.req(ROOT+"/claim/"+a);self.assertEqual(c,200);self.assertEqual(verify(d["envelope"],NOW)["claim_sha256"],v["claim_sha256"])
    def test_invalid_and_untagged_filtered(self):
        e=self.envelope();e["signature"]="0"*128;a=self.add(self.article(e))
        self.add(self.article(tags=[TAG,"other"]));self.add(self.article(tags=["synapt:research"]))
        self.add(self.article(),section="wiki")
        self.assertEqual(self.feed()["items"],[])
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_visibility_and_reply(self):
        a=self.add();self.add(parent=a);b=self.add();c=self.add()
        self.trial.operator_moderate(a,"reject")
        with self.trial.transaction() as db:db.execute("UPDATE proposals SET state='pending' WHERE id=?",(b,))
        self.assertEqual([x["record_id"] for x in self.feed()["items"]],[c])
        self.assertEqual(self.req(ROOT+"/claim/"+a)[0],404)
    def test_versions_no_automatic_selection(self):
        a=self.add();b=self.add(self.article(self.envelope(sequence=2)))
        c=self.add(self.article(self.envelope(sequence=2,label="Alternative claim")))
        v=self.feed("fingerprint="+fingerprint(self.pub))
        self.assertEqual({x["record_id"] for x in v["items"]},{a,b,c})
        self.assertNotIn("latest_profile",v)
        self.assertEqual(self.feed("fingerprint="+"0"*64)["items"],[])
    def test_pagination_empty_matches(self):
        for _ in range(PAGE+2):self.add()
        v=self.feed("fingerprint="+"0"*64);self.assertEqual(v["items"],[])
        self.assertFalse(v["complete"]);self.assertIsNotNone(v["next_cursor"])
        self.assertTrue(self.feed("before="+v["next_cursor"]+"&fingerprint="+"0"*64)["complete"])
    def test_invalid_params_and_methods(self):
        for q in ("fingerprint=x","before=x","before=x&before=y","other=x"):
            self.assertEqual(self.req(ROOT+"/claims",q)[0],400)
        self.assertEqual(self.req(ROOT,method="POST",body={})[0],405)
        self.assertEqual(self.req(ROOT+"/claims",method="POST",body={})[0],405)
        self.assertEqual(self.req(ROOT+"/bad")[0],404)
    def test_legacy_and_no_writes(self):
        a=self.add();before=self.path.read_bytes();self.feed();self.req(ROOT+"/claim/"+a);self.req(ROOT)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(self.req(PREFIX+"/entry/"+a)[0],200)
        self.assertEqual(self.req(PREFIX+"/projects")[0],200)
        self.assertEqual(self.req(PREFIX+"/collections")[0],200)
    def test_actual_wrapper_dispatch(self):
        self.app=self.real_app
        self.assertEqual(self.req(ROOT)[0],200)
        self.assertEqual(self.req(ROOT+"/claims")[1]["items"],[])
        self.assertEqual(self.req(PREFIX+"/projects")[0],200)
        self.assertEqual(self.req(PREFIX+"/collections")[0],200)
        self.assertEqual(self.req(PREFIX+"/info")[0],200)
    def test_database_boundary(self):
        with self.assertRaises(ValueError):PublicPassports(Path(self.tmp.name)/"community.sqlite3")
if __name__=="__main__":unittest.main(verbosity=2)
