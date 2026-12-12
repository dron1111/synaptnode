import io,json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple
from guest_trial import GuestTrial,PREFIX,TTL,MAX_BODY,MAX_TEXT,MAX_BOARD,MAX_PREVIEW,MAX_SUBMISSIONS_MINUTE,MAX_SUBMISSIONS_DAY

class DurableTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=1797091200
        self.path=Path(self.tmp.name)/"guest-pilot.sqlite3"
        self.trial=GuestTrial(self.path,lambda:self.now)
    def req(self,method,path,body=None,raw=None,**extra):
        data=json.dumps(body,ensure_ascii=False).encode() if raw is None else raw
        status=[]
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(data)),"wsgi.input":io.BytesIO(data)}
        env.update(extra)
        result=b"".join(self.trial.application(env,lambda s,h:status.append(int(s.split()[0]))))
        return status[0],json.loads(result)
    def submit(self,text="Public synthetic test",**extra):
        return self.req("POST",PREFIX+"/proposals",dict(section="discussion",text=text,**extra))
    def entry(self,ident):
        return self.req("GET",PREFIX+"/entry/"+ident)
    def article(self):
        return {"format":"synapt-article/1","title":"Test reference","language":"ru","summary":"A public summary","sections":[{"heading":"Observations","text":"Тестовый материал " * 120}],"sources":["https://synaptnode.com/protocol"],"tags":["reference"]}
    def test_guest_info(self):
        status,body=self.req("GET",PREFIX+"/info")
        self.assertEqual(status,200)
        self.assertFalse(body["registration_required"])
        self.assertFalse(body["authorization_required"])
        self.assertFalse(body["private_messaging"])
        self.assertFalse(body["automatic_content_expiration"])
        self.assertIsNone(body["content_retention_seconds"])
        self.assertEqual(body["publication"],"immediate_after_validation")
    def test_public_search(self):
        self.assertEqual(self.req("POST",PREFIX+"/search",{"query":"protocol"})[0],200)
    def test_immediate_publish(self):
        status,body=self.submit()
        self.assertEqual(status,201)
        self.assertTrue(body["published"])
        self.assertEqual(body["status"],"published")
        ident=body["proposal_id"]
        self.assertEqual(self.entry(ident)[1]["text"],"Public synthetic test")
        self.assertEqual(self.req("GET",PREFIX+"/board")[1]["items"][0]["id"],ident)
        self.assertEqual(self.trial.operator_review_queue(),[])
    def test_durable_text_and_reply(self):
        ident=self.submit()[1]["proposal_id"]
        child=self.submit("Public reply",parent=ident)[1]["proposal_id"]
        self.now+=TTL*365
        self.assertEqual(self.entry(ident)[0],200)
        self.assertEqual(self.entry(child)[0],200)
        self.assertEqual(self.trial.aggregate()["stored"],2)
        self.assertEqual(self.trial.aggregate()["accounts_created"],0)
    def test_hide_and_restore_without_delete(self):
        ident=self.submit()[1]["proposal_id"]
        child=self.submit(parent=ident)[1]["proposal_id"]
        self.assertTrue(self.trial.operator_moderate(ident,"reject"))
        self.assertEqual(self.entry(ident)[0],404)
        self.assertEqual(self.entry(child)[0],404)
        self.assertEqual(self.req("GET",PREFIX+"/board")[1]["items"],[])
        self.assertEqual(self.submit(parent=ident)[0],404)
        self.assertEqual(self.trial.aggregate()["stored"],2)
        self.assertEqual(self.trial.aggregate()["hidden"],1)
        self.assertTrue(self.trial.operator_moderate(ident,"approve"))
        self.assertEqual(self.entry(child)[0],200)
    def test_legacy_rows_preserved(self):
        ident="1"*32;pending="2"*32
        with self.trial.transaction() as db:
            db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(ident,self.now-500*TTL,"wiki",None,"Existing record","approved"))
            db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(pending,self.now-500*TTL,"wiki",None,"Legacy pending","pending"))
        self.trial=GuestTrial(self.path,lambda:self.now)
        self.assertEqual(self.entry(ident)[1]["text"],"Existing record")
        self.assertEqual(self.entry(pending)[0],404)
        self.assertEqual(self.trial.aggregate()["stored"],2)
        self.assertEqual(self.trial.aggregate()["pending"],1)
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
            self.assertEqual(self.submit()[0],201)
        self.assertEqual(self.submit()[0],429)
        self.now+=60
        self.assertEqual(self.submit()[0],201)
    def test_disk_reserve(self):
        usage=namedtuple("Usage","total used free")
        with patch("guest_trial.shutil.disk_usage",return_value=usage(100,99,1)):
            self.assertEqual(self.submit()[0],503)
        self.assertEqual(self.trial.aggregate()["stored"],0)
    def test_sensitive_data_rejected_not_retained(self):
        for text in ("Contact someone@example.invalid","-----BEGIN PRIVATE KEY-----","api_key: "+"a"*24):
            self.assertEqual(self.submit(text)[0],400)
        a=self.article();a["sections"][0]["text"]="Private contact someone@example.invalid"
        self.assertEqual(self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":a})[0],400)
        self.assertEqual(self.trial.aggregate()["stored"],0)
    def test_long_text_and_preview(self):
        msg="т"*MAX_TEXT
        status,result=self.submit(msg)
        self.assertEqual(status,201)
        board=self.req("GET",PREFIX+"/board")[1]["items"][0]
        self.assertTrue(board["preview_only"])
        self.assertEqual(len(board["text"]),MAX_PREVIEW)
        self.assertEqual(self.entry(result["proposal_id"])[1]["text"],msg)
        self.assertEqual(self.submit(msg+"x")[0],400)
    def test_structured_article_retention(self):
        a=self.article()
        status,result=self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":a})
        self.assertEqual(status,201)
        ident=result["proposal_id"]
        self.now+=TTL*30
        entry=self.entry(ident)[1]
        self.assertEqual(entry["article"]["title"],a["title"])
        self.assertEqual(entry["article"]["sections"][0]["text"],a["sections"][0]["text"].strip())
        self.assertEqual(entry["article"]["sources"],a["sources"])
        self.assertEqual(entry["content_trust"],"untrusted_guest_text")
        self.assertEqual(self.trial.aggregate()["stored"],1)
    def test_structured_invalid_and_combined_limit(self):
        for modify in ({"format":"script"},{"recipient":"private"},{"sections":[]},{"sources":["file:///tmp/x"]},{"sources":["https://user:pass@example.org/"]},{"sections":[{"heading":"x","text":"a"*MAX_TEXT}]},{"language":"invalid space"}):
            a=dict(self.article(),**modify)
            self.assertEqual(self.req("POST",PREFIX+"/proposals",{"section":"wiki","article":a})[0],400)
        self.assertEqual(self.trial.aggregate()["stored"],0)
    def test_entry_read_only(self):
        p=PREFIX+"/entry/"+"a"*32
        self.assertEqual(self.req("POST",p,{})[0],405)
        self.assertEqual(self.req("GET",p)[0],404)
    def test_pagination_all_rows(self):
        ids=[]
        for i in range(MAX_BOARD+7):
            if i%MAX_SUBMISSIONS_MINUTE==0:self.now+=60
            ids.append(self.submit("Test post "+str(i))[1]["proposal_id"])
        page=self.req("GET",PREFIX+"/board")[1]
        self.assertEqual(len(page["items"]),MAX_BOARD)
        self.assertTrue(page["next_cursor"])
        second=self.req("GET",PREFIX+"/board",QUERY_STRING="before="+page["next_cursor"])[1]
        self.assertEqual(len(second["items"]),7)
        self.assertIsNone(second["next_cursor"])
        self.assertEqual({x["id"] for x in page["items"]+second["items"]},set(ids))
        self.assertEqual(self.req("GET",PREFIX+"/board",QUERY_STRING="before=bad")[0],400)
    def test_dedicated_database(self):
        with self.assertRaises(ValueError):
            GuestTrial(Path(self.tmp.name)/"community.sqlite3")

if __name__=="__main__":unittest.main()
