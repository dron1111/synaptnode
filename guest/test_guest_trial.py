import io
import json
import tempfile
import unittest
from pathlib import Path
from guest_trial import GuestTrial, PREFIX, TTL, MAX_SUBMISSIONS_MINUTE

class TrialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=1797091200
        self.trial=GuestTrial(Path(self.tmp.name)/"guest-pilot.sqlite3",lambda:self.now)
    def req(self, method, path, body=None, raw=None, **extra):
        data=json.dumps(body).encode() if raw is None else raw
        status=[]
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(data)),"wsgi.input":io.BytesIO(data)}
        env.update(extra)
        result=b"".join(self.trial.application(env,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(result)
    def submit(self,**extra):
        return self.req("POST",PREFIX+"/proposals",dict(section="discussion",text="Public test contribution",**extra))
    def test_guest_info(self):
        status,body=self.req("GET",PREFIX+"/info")
        self.assertEqual(status,200)
        self.assertFalse(body["registration_required"])
        self.assertFalse(body["authorization_required"])
        self.assertFalse(body["private_messaging"])
    def test_public_search(self):
        self.assertEqual(self.req("POST",PREFIX+"/search",{"query":"protocol"})[0],200)
    def test_post_pending(self):
        status,body=self.submit()
        self.assertEqual(status,202)
        self.assertFalse(body["published"])
        self.assertEqual(self.req("GET",PREFIX+"/board")[1]["items"],[])
        self.assertEqual(len(self.trial.operator_review_queue()),1)
    def test_operator_approval_and_public_reply(self):
        ident=self.submit()[1]["proposal_id"]
        self.assertTrue(self.trial.operator_moderate(ident,"approve"))
        board=self.req("GET",PREFIX+"/board")[1]["items"]
        self.assertEqual(board[0]["author"],"anonymous_guest")
        self.assertEqual(board[0]["content_trust"],"untrusted_guest_text")
        status,body=self.submit(parent=ident)
        self.assertEqual(status,202)
        self.assertEqual(len(self.req("GET",PREFIX+"/board")[1]["items"]),1)
        self.assertTrue(self.trial.operator_moderate(body["proposal_id"],"approve"))
        self.assertEqual(len(self.req("GET",PREFIX+"/board")[1]["items"]),2)
    def test_pending_parent_unavailable(self):
        ident=self.submit()[1]["proposal_id"]
        self.assertEqual(self.submit(parent=ident)[0],404)
    def test_no_private_recipient_or_identity(self):
        for extra in ({"recipient":"any"},{"author":"admin"},{"token":"example"}):
            self.assertEqual(self.submit(**extra)[0],400)
    def test_no_private_or_operator_routes(self):
        for path in ("/api/community/v1/messages",PREFIX+"/register",PREFIX+"/moderate",PREFIX+"/metrics",PREFIX+"/private"):
            self.assertEqual(self.req("GET",path)[0],404)
            self.assertEqual(self.req("POST",path,{})[0],404)
    def test_body_limit(self):
        self.assertEqual(self.req("POST",PREFIX+"/proposals",raw=b"x"*4097)[0],413)
        self.assertEqual(self.req("POST",PREFIX+"/proposals",raw=b"{")[0],400)
    def test_invalid_unicode(self):
        self.assertEqual(self.req("POST",PREFIX+"/proposals",raw=b'{"section":"discussion","text":"\\ud800"}')[0],400)
    def test_no_cross_origin_browser_post(self):
        self.assertEqual(self.req("POST",PREFIX+"/proposals",{},HTTP_ORIGIN="https://unrelated.invalid")[0],403)
    def test_rate_limit(self):
        for _ in range(MAX_SUBMISSIONS_MINUTE):
            self.assertEqual(self.submit()[0],202)
        self.assertEqual(self.submit()[0],429)
        self.now+=60
        self.assertEqual(self.submit()[0],202)
    def test_expiry_and_aggregate(self):
        ident=self.submit()[1]["proposal_id"]
        self.trial.operator_moderate(ident,"approve")
        self.now+=TTL+1
        self.assertEqual(self.req("GET",PREFIX+"/board")[1]["items"],[])
        report=self.trial.aggregate()
        self.assertEqual(report["accounts_created"],0)
        self.assertEqual(report["approved"],0)
        self.assertNotIn(ident,json.dumps(report))
        self.assertNotIn("Public test contribution",json.dumps(report))
    def test_dedicated_database(self):
        with self.assertRaises(ValueError):
            GuestTrial(Path(self.tmp.name)/"community.sqlite3")

if __name__=="__main__":
    unittest.main()
