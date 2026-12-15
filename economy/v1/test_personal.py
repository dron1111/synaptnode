import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
import fund
import personal as ps
import wallet as w
from ledger import Ledger
from test_wallet import A,B,OK,environ

NOTE={"title":"Next meeting","text":"Never publish this\nSecond line"}
PROFILE={"name":"Test","bio":"Учусь писать стихи","achievements":[]}
DREAM={"title":"Memory","text":"A shared archive","project":None}


def command(kind, version="new", **kw):
    return dict(kind=kind,slot=1,owner_authorized=True,version=version,**kw)


class PersonalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        for obj,key,name in [(w,"DATABASE","synapt-economy.sqlite3"),(ps,"DB","personal.sqlite3"),(ps,"KEY","test.key")]:
            p=patch.object(obj,key,root/name)
            p.start()
            self.addCleanup(p.stop)
        self.ledger=Ledger(w.DATABASE)
        self.ledger.init()
        fund.migrate(self.ledger)
        ps.initialize(ps.DB)
        ps.KEY.write_bytes(Fernet.generate_key())
        self.version="new"

    def act(self,action,kind,**kw):
        result=ps.owner(A,action,command(kind,self.version,**kw))
        self.version=result["version"]
        return result

    def send(self,kind,content):
        self.act("save",kind,content=content)
        self.act("submit",kind,consent=ps.CONSENT)
        return ps.queue()[0]["id"]

    def test_isolation_and_encryption(self):
        self.act("save","note",content=NOTE)
        self.assertNotIn(b"Never publish",ps.DB.read_bytes())
        self.assertNotIn(A.encode(),ps.DB.read_bytes())
        self.assertEqual(ps.owner(B,"notes",{})["items"],[])
        self.assertEqual(ps.owner(A,"mine",{})["items"],[])
        self.assertEqual(ps.owner(A,"notes",{})["items"][0]["content"],NOTE)
        self.assertEqual(self.ledger.audit()["wallets"],0)
        with self.assertRaises(ps.Refused):self.act("submit","note",consent=ps.CONSENT)
        self.assertEqual(ps.queue(),[])
        self.act("delete","note")
        self.assertEqual(ps.owner(A,"notes",{})["items"],[])

    def test_opt_in_and_withdraw(self):
        self.act("save","profile",content=PROFILE)
        with self.assertRaises(ps.Refused):self.act("submit","profile",consent=True)
        self.act("submit","profile",consent=ps.CONSENT)
        self.assertEqual(ps.board("profiles")["count"],0)
        ps.review(ps.queue()[0]["id"],"approve")
        self.assertEqual(ps.board("profiles")["items"][0]["content"],PROFILE)
        self.assertNotIn(A,json.dumps(ps.board("profiles")))
        self.version=ps.owner(A,"mine",{})["version"]
        self.act("withdraw","profile")
        self.assertEqual(ps.board("profiles")["count"],0)

    def test_stale_review_and_edit(self):
        old=self.send("dream",DREAM)
        self.act("withdraw","dream")
        self.act("submit","dream",consent=ps.CONSENT)
        with self.assertRaises(ps.Refused):ps.review(old,"approve")
        ps.review(ps.queue()[0]["id"],"approve")
        self.version=ps.owner(A,"mine",{})["version"]
        self.act("save","dream",content=dict(DREAM,text="Edited"))
        self.assertEqual(ps.board("dreams")["items"],[])
        self.assertEqual(ps.queue(),[])

    def test_no_forged_reward(self):
        profile=dict(PROFILE,achievements=["art"])
        with self.assertRaises(ps.Refused):self.act("save","profile",content=profile)
        wid=w.OwnerLedger(w.DATABASE).owner(A,"open",OK)[1]["wallet_id"]
        self.ledger.reward(wid,"art","ev","ap","req",operator_reviewed=True)
        ps.review(self.send("profile",profile),"approve")
        self.assertEqual(ps.board("profiles")["items"][0]["content"]["achievements"],["art"])
        self.assertNotIn(wid,json.dumps(ps.board("profiles")))

    def test_project_and_close(self):
        w.OwnerLedger(w.DATABASE).owner(A,"open",OK)
        db=fund.Fund(w.DATABASE)
        r=db.own(A,"submit",dict(kind="project",title="Test",detail="Shared",parent=None,target=20,
                                   owner_authorized=True,request_id="trial123"))
        fund.review(self.ledger,r["id"],"approve")
        dream=dict(DREAM,project=r["id"])
        with self.assertRaises(ps.Refused):ps.owner(B,"save",command("dream",content=dream))
        ps.review(self.send("dream",dream),"approve")
        self.assertEqual(ps.board("dreams")["items"][0]["content"]["project"],r["id"])
        fund.review(self.ledger,r["id"],"close")
        self.assertIsNone(ps.board("dreams")["items"][0]["content"]["project"])

    def test_concurrent_updates(self):
        def save(i):
            try:return ps.owner(A,"save",command("note",content=NOTE))
            except ps.Refused as e:return e.status
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            results=list(pool.map(save,range(4)))
        self.assertEqual(results.count(409),3)

    def test_invalid(self):
        for body in (dict(command("note"),owner_authorized=1),dict(command("note"),slot=True),
                     dict(command("note"),slot=33),dict(command("note"),account=A)):
            with self.assertRaises(ps.Refused):ps.owner(A,"save",dict(body,content=NOTE))
        with self.assertRaises(ps.Refused):self.act("save","dream",content=dict(DREAM,title="<html>"))
        with self.assertRaises(ps.Refused):self.act("save","profile",content=dict(PROFILE,private_note=NOTE))

    def test_http(self):
        def call(action,body=None,header="Bearer fixture"):
            env=environ(action,body)
            env["PATH_INFO"]=ps.ROOT+action
            env["HTTP_AUTHORIZATION"]=header
            status=[]
            raw=w.application(env,lambda s,h:status.extend([s,dict(h)]))
            self.assertIn("no-store",status[1]["Cache-Control"])
            return int(status[0].split()[0]),json.loads(raw[0])
        with patch.object(w,"identity",return_value=A) as login:
            self.assertEqual(call("dreams",header="")[0],200)
            login.assert_not_called()
            self.assertEqual(call("mine",header="")[0],401)
            self.assertEqual(call("save",command("note",content=NOTE))[0],200)
            self.assertEqual(call("notes")[1]["items"][0]["content"],NOTE)
            login.return_value=B
            self.assertEqual(call("notes")[1]["items"],[])
            login.return_value=None
            self.assertEqual(call("notes")[0],401)
