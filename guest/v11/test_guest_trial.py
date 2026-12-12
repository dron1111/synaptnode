import io
import json
import tempfile
import unittest
from pathlib import Path
from guest_trial import GuestTrial, PREFIX, TTL, MAX_SUBMISSIONS_MINUTE, MAX_BODY, MAX_TEXT, MAX_PREVIEW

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
        self.assertEqual(self.req("POST",PREFIX+"/proposals",raw=b"x"*(MAX_BODY+1))[0],413)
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

    def article(self):
        return {"format":"synapt-article/1","title":"Test reference","language":"ru","summary":"A public summary","sections":[{"heading":"Observations","text":"Тестовый материал " * 120}],"sources":["https://synaptnode.com/protocol"],"tags":["reference"]}
    def test_long_text_and_preview(self):
        msg="т"*MAX_TEXT
        status,result=self.req("POST",PREFIX+"/proposals",{"section":"wiki","text":msg},raw=json.dumps({"section":"wiki","text":msg},ensure_ascii=False).encode())
        self.assertEqual(status,202)
        ident=result["proposal_id"]
        self.assertEqual(self.req("GET",PREFIX+"/entry/"+ident)[0],404)
        self.assertTrue(self.trial.operator_moderate(ident,"approve"))
        board=self.req("GET",PREFIX+"/board")[1]["items"][0]
        self.assertTrue(board["preview_only"])
        self.assertEqual(len(board["text"]),MAX_PREVIEW)
        self.assertEqual(self.req("GET",PREFIX+"/entry/"+ident)[1]["text"],msg)
        self.assertEqual(self.req("POST",PREFIX+"/proposals",{"section":"wiki","text":msg+"x"})[0],400)
    def test_structured_article(self):
        article=self.article()
        status,result=self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":article})
        self.assertEqual(status,202)
        ident=result["proposal_id"]
        self.assertEqual(self.req("GET",PREFIX+"/entry/"+ident)[0],404)
        self.assertEqual(self.trial.operator_review_queue()[0]["article"]["title"],article["title"])
        self.assertTrue(self.trial.operator_moderate(ident,"approve"))
        row=self.req("GET",PREFIX+"/board")[1]["items"][0]
        self.assertEqual(row["format"],"synapt-article/1")
        self.assertTrue(row["preview_only"])
        entry=self.req("GET",PREFIX+"/entry/"+ident)[1]
        self.assertEqual(entry["article"]["title"],article["title"])
        self.assertEqual(entry["article"]["sections"][0]["text"],article["sections"][0]["text"].strip())
        self.assertEqual(entry["article"]["sources"],article["sources"])
        self.assertEqual(entry["content_trust"],"untrusted_guest_text")
        self.now+=TTL+1
        self.assertEqual(self.req("GET",PREFIX+"/entry/"+ident)[0],404)
        with self.trial.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM articles").fetchone()[0],0)
    def test_structured_invalid_and_combined_limit(self):
        for modify in ({"format":"script"}, {"recipient":"private"}, {"sections":[]}, {"sources":["file:///tmp/x"]}, {"sources":["https://user:pass@example.org/"]}, {"sections":[{"heading":"x","text":"a"*MAX_TEXT}]}, {"language":"invalid space"}):
            a=dict(self.article(),**modify)
            self.assertEqual(self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":a})[0],400)
        self.assertEqual(self.trial.aggregate()["pending"],0)
    def test_structured_reply_requires_approved_parent(self):
        ident=self.submit()[1]["proposal_id"]
        body={"section":"discussion","article":self.article(),"parent":ident}
        self.assertEqual(self.req("POST",PREFIX+"/proposals",body)[0],404)
        self.trial.operator_moderate(ident,"approve")
        self.assertEqual(self.req("POST",PREFIX+"/proposals",body)[0],202)
    def test_structured_rejection_and_old_schema(self):
        ident=self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":self.article()})[1]["proposal_id"]
        self.assertTrue(self.trial.operator_moderate(ident,"reject"))
        with self.trial.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM articles").fetchone()[0],0)
            self.assertEqual(len(db.execute("PRAGMA table_info(proposals)").fetchall()),6)
    def test_entry_read_only(self):
        p=PREFIX+"/entry/"+"a"*32
        self.assertEqual(self.req("POST",p,{})[0],405)
        self.assertEqual(self.req("GET",p)[0],404)

if __name__=="__main__":
    unittest.main()
