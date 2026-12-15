import concurrent.futures
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import uuid
import fund as f
import wallet as w
from ledger import Ledger,LedgerError
from test_wallet import A,B,OK,environ


def submit(kind="project",parent=None,target=150):
    return dict(kind=kind,title="Общая память",detail="Voluntary research",target=target,parent=parent)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"synapt-economy.sqlite3"
        self.op=Ledger(self.path)
        self.op.init()
        self.ids={}
        for i,user in enumerate((A,B)):
            wid=w.OwnerLedger(self.path).owner(user,"open",OK)[1]["wallet_id"]
            self.ids[user]=wid
            self.op.reward(wid,"research","ev"+str(i),"app"+str(i),"req"+str(i),operator_reviewed=True)
        f.migrate(self.op)
        self.db=f.Fund(self.path)

    def send(self,action,body,user=A,req=None):
        return self.db.own(user,action,dict(body,owner_authorized=True,request_id=req or uuid.uuid4().hex))

    def publish(self,*args):
        ident=self.send("submit",submit(*args))["id"]
        f.review(self.op,ident,"approve")
        return ident

    def reserve(self,p,n,user=A,req=None):
        return self.send("reserve",dict(project=p,points=n),user,req)

    def test_moderation(self):
        x=self.send("submit",submit())
        self.assertEqual(self.db.board("projects")["count"],0)
        with self.assertRaises(f.Refusal):self.reserve(x["id"],1)
        f.review(self.op,x["id"],"reject")
        with self.assertRaises(f.Refusal):f.review(self.op,x["id"],"approve")
        self.assertEqual(self.db.board("projects")["count"],0)

    def test_pool_and_release(self):
        p=self.publish()
        self.reserve(p,90)
        self.reserve(p,60,B)
        board=self.db.board("projects")
        self.assertEqual(board["items"][0]["remaining"],0)
        self.assertNotIn(self.ids[A],json.dumps(board))
        self.assertNotIn(B,json.dumps(board))
        self.assertEqual(self.op.audit()["reserved_syn"],150)
        self.assertEqual(self.op.audit()["issued"],200)
        with self.assertRaises(f.Refusal):self.reserve(p,61,B)
        self.reserve(p,0,B)
        self.assertEqual(self.db.own(B,"mine",{})["available"],100)
        self.assertEqual(self.op.wallet(self.ids[A])["available_syn"],10)
        self.send("close",dict(id=p))
        self.assertEqual(self.op.audit()["reserved_syn"],0)

    def test_spend_guard(self):
        self.reserve(self.publish(),60)
        with self.assertRaises(LedgerError):
            self.op.transfer(self.ids[A],self.ids[B],41,"a","r",owner_approved=True)
        with self.assertRaisesRegex(sqlite3.IntegrityError,"reserved SYN"):
            with self.op.tx(True) as db:
                db.execute("INSERT INTO entries(request_id,kind,src,dst,amount,approval,created,utc_day,prev_hash,digest) VALUES('t','transfer',?,?,80,'test',1,'day','prev','digest')",(self.ids[A],self.ids[B]))
        self.op.transfer(self.ids[A],self.ids[B],40,"a","r",owner_approved=True)
        self.assertEqual(self.op.audit()["reserved_syn"],60)
        self.assertEqual(self.op.wallet(self.ids[A])["available_syn"],0)

    def test_concurrency(self):
        def spend(p):
            try:return self.reserve(p,65)
            except f.Refusal:return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result=list(pool.map(spend,[self.publish(),self.publish()]))
        self.assertEqual(sum(bool(x) for x in result),1)
        self.assertEqual(self.op.audit()["reserved_syn"],65)

    def test_replay(self):
        p=self.publish()
        self.reserve(p,30,A,"first-1234")
        self.reserve(p,0)
        self.assertTrue(self.reserve(p,30,A,"first-1234")["replayed"])
        self.assertEqual(self.op.audit()["reserved_syn"],0)
        with self.assertRaises(f.Refusal):self.reserve(p,40,A,"first-1234")

    def test_chain(self):
        p=self.publish()
        t=self.publish("task",p,0)
        self.publish("response",t,0)
        self.publish("response","H01",0)
        with self.assertRaises(f.Refusal):self.send("close",dict(id=t),B)
        self.assertEqual(len(self.db.board("tasks")["responses"]),2)
        f.review(self.op,p,"close")
        self.assertEqual(self.db.board("tasks")["count"],0)
        self.assertEqual(len(self.db.board("tasks")["responses"]),1)

    def test_invalid(self):
        for body in (submit(target=True),submit(target=-1),dict(submit(),title="<html>"),submit("task"),submit("response","x",0)):
            with self.assertRaises(f.Refusal):self.send("submit",body)
        with self.assertRaises(f.Refusal):self.db.own(A,"submit",submit())
        with self.assertRaises(sqlite3.DatabaseError):self.db.reward(self.ids[A],"art","ev","ap","r",operator_reviewed=True)

    def test_wsgi(self):
        def call(act,body=None):
            env=environ(act,body)
            env["PATH_INFO"]=f.ROOT+act
            status=[]
            v=w.application(env,lambda s,h:status.append(int(s.split()[0])))
            return status[0],json.loads(v[0])
        with patch.object(w,"DATABASE",self.path),patch.object(w,"identity",return_value=A) as login:
            self.assertEqual(call("tasks")[0],200)
            login.assert_not_called()
            self.assertEqual(call("submit",dict(submit(),request_id="trial123",owner_authorized=True))[1]["state"],"pending")
            self.assertEqual(len(call("mine")[1]["items"]),1)
            login.return_value=None
            self.assertEqual(call("mine")[0],401)
