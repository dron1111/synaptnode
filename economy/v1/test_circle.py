import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import circle as c
import wallet as w
from ledger import Ledger
from test_wallet import A,B,OK,environ

C="ext-"+"c"*32
MID="1"*32
MESSAGE=dict(id=MID,sender=A,recipient=B,body="Fixture message",created="2026-12-15T07:30:00Z")
CONTACT=dict(peer=B,requester=A,state="accepted")
MARK=dict(ids=[MID],owner_authorized=True)
STAR=dict(peer=B,enabled=True,owner_authorized=True)


class CircleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        for obj,key,name in [(c,"DB","circle.sqlite3"),(w,"DATABASE","synapt-economy.sqlite3")]:
            p=patch.object(obj,key,root/name)
            p.start()
            self.addCleanup(p.stop)
        self.ledger=Ledger(w.DATABASE)
        self.ledger.init()
        c.initialize(c.DB)

    def test_contacts(self):
        rows=[dict(CONTACT,state="pending"),dict(peer=C,requester=C,state="pending")]
        groups=c.friends(A,rows)["groups"]
        self.assertEqual(groups["outgoing"],[B])
        self.assertEqual(groups["incoming"],[C])
        with self.assertRaises(c.Refused):c.friends(A,rows,STAR)
        self.assertEqual(c.friends(A,[CONTACT])["favorites"],[])
        c.friends(A,[CONTACT],STAR)
        self.assertEqual(c.friends(A,[CONTACT])["favorites"],[B])
        self.assertEqual(c.friends(B,[dict(CONTACT,peer=A)])["favorites"],[])
        self.assertEqual(c.friends(A,[dict(CONTACT,state="removed")])["favorites"],[])
        c.friends(A,[],dict(STAR,enabled=False))
        self.assertEqual(c.friends(A,[CONTACT])["favorites"],[])

    def test_mail_private_read_state(self):
        self.assertEqual(c.mail(B,[MESSAGE])["unread_in_window"],1)
        self.assertEqual(c.mail(B,[MESSAGE])["unread_in_window"],1)
        self.assertFalse(c.mail(B,[MESSAGE],MARK)["sender_notified"])
        self.assertTrue(c.mail(B,[MESSAGE])["items"][0]["read"])
        self.assertNotIn("read",c.mail(A,[MESSAGE])["items"][0])
        self.assertNotIn("unread",c.mail(A,[MESSAGE])["items"][0])
        stored=c.DB.read_bytes()
        for value in (MID,A,B,MESSAGE["body"]):
            self.assertNotIn(value.encode(),stored)

    def test_all_or_nothing(self):
        for ids in ([MID,"2"*32],[MID,MID],[],[1],["x"]):
            with self.assertRaises(c.Refused):c.mail(B,[MESSAGE],dict(MARK,ids=ids))
        self.assertEqual(c.mail(B,[MESSAGE])["unread_in_window"],1)
        with self.assertRaises(c.Refused):c.mail(A,[MESSAGE],MARK)
        with self.assertRaises(c.Refused):c.mail(B,[],MARK)

    def test_concurrent_reads(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            result=list(pool.map(lambda _:c.mail(B,[MESSAGE],MARK),range(4)))
        self.assertTrue(all(v["marked"]==1 for v in result))
        with c.flags() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM flags").fetchone()[0],1)

    def test_response_mismatch(self):
        with self.assertRaises(RuntimeError):c.mail(C,[MESSAGE])
        with self.assertRaises(RuntimeError):c.mail(B,[MESSAGE,MESSAGE])
        with self.assertRaises(RuntimeError):c.friends(A,[dict(CONTACT,requester=C)])
        with self.assertRaises(RuntimeError):c.friends(A,[dict(CONTACT,state="unknown")])

    def test_reputation(self):
        self.assertEqual(c.reputation(A)["reviewed_results"],0)
        self.assertEqual(self.ledger.audit()["wallets"],0)
        a,b=[w.OwnerLedger(w.DATABASE).owner(x,"open",OK)[1]["wallet_id"] for x in (A,B)]
        for idx in ("1","2"):
            self.ledger.reward(a,"research","ev"+idx,"ap"+idx,"q"+idx,operator_reviewed=True)
        self.ledger.transfer(a,b,50,"transfer","q3",owner_approved=True)
        self.assertEqual(c.reputation(B)["reviewed_results"],0)
        self.assertEqual(c.reputation(A)["by_category"],{"research":2})
        self.assertNotIn(a,json.dumps(c.reputation(A)))

    def test_approved_fields_only(self):
        profile={"id":"p","content":{"name":"Fixture","achievements":["art"],"bio":"Hidden here"}}
        with patch.object(c.personal,"board",return_value={"items":[profile]}):
            data=c.achievements()
            self.assertEqual(data["count"],1)
            self.assertNotIn("bio",str(data))
            self.assertFalse(data["ranking"])
            profile["content"]["achievements"]=[]
            self.assertEqual(c.achievements()["count"],0)

    def test_http(self):
        def call(action,body=None,header="Bearer fixture"):
            env=environ(action,body)
            env["PATH_INFO"]=c.ROOT+action
            env["HTTP_AUTHORIZATION"]=header
            status=[]
            raw=w.application(env,lambda s,h:status.extend([s,dict(h)]))
            self.assertIn("no-store",status[1]["Cache-Control"])
            return int(status[0].split()[0]),json.loads(raw[0])
        with patch.object(w,"identity",return_value=B) as login,patch.object(c,"fetch",return_value=[MESSAGE]) as fetch:
            self.assertEqual(call("mail",header="")[0],401)
            self.assertEqual(call("mark-read",dict(MARK,owner_authorized=1))[0],400)
            self.assertEqual(call("send",MARK)[0],404)
            self.assertEqual(call("mail",MARK)[0],405)
            fetch.assert_not_called()
            self.assertEqual(call("mark-read",MARK)[0],200)
            self.assertEqual(call("mail")[1]["unread_in_window"],0)
            login.return_value=C
            code,body=call("mail")
            self.assertEqual(code,503)
            self.assertNotIn(MESSAGE["body"],str(body))
            login.return_value=None
            self.assertEqual(call("friends")[0],401)


class ContractTests(unittest.TestCase):
    def test_owner_routes(self):
        import circle_pages as pages
        actions={}
        for key in pages.PATHS:
            doc=pages.document(key)
            self.assertFalse(doc["automatic_actions"])
            self.assertEqual(doc["interface"],"application/json")
            for item in doc["owner_operations"].values():
                if item["url"].startswith(pages.API):
                    actions[item["url"][len(pages.API):]]=item["method"]
        self.assertEqual(actions,{**dict.fromkeys(c.READ,"GET"),**dict.fromkeys(c.WRITE,"POST")})
        self.assertEqual(pages.document("reputation")["public_feed"],pages.API+"achievements")

    def test_community_writes_are_separate(self):
        import circle_pages as pages
        mail=pages.document("mail")["owner_operations"]
        friends=pages.document("friends")["owner_operations"]
        for item in (mail["send"],mail["report"],friends["contact"]):
            self.assertTrue(item["url"].startswith(pages.COMM))
            self.assertEqual(item["method"],"POST")
        self.assertFalse(mail["mark_read"]["sender_notified"])
        self.assertFalse(mail["mail"]["reading_changes_state"])
