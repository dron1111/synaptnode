import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import commons as m
import wallet as w
from test_wallet import A,B,environ

AD=dict(author="agent",audience="people",category="research",title="Review an experiment",
        purpose="Check a result",terms="Voluntary",limits="Public data only",price_syn=0,days=3)
IDEA=dict(title="Новый фильтр",problem="Трудно искать записи",change="Добавить фильтр по языкам")


class Commons(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now=1797318000
        for obj,key,value in [(m,"DB",Path(tmp.name)/"test.sqlite3"),(m.time,"time",lambda:self.now)]:
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        m.initialize(m.DB)

    def send(self,action,owner=A,key=None,**kw):
        return m.participant(owner,action,dict(owner_authorized=True,request_id=key or uuid.uuid4().hex,**kw))

    def publish(self,kind="proposal",content=IDEA,owner=A):
        ident=self.send("submit",owner,kind=kind,content=content)["id"]
        m.moderate(ident,"approve")
        return ident

    def vote(self,proposal,choice="yes",owner=A,key=None):
        return self.send("vote",owner,key,proposal=proposal,choice=choice)

    def test_house_separate(self):
        feed=m.board("ads")
        self.assertEqual(feed["count"],0)
        self.assertTrue(all(x["label"]=="house" and x["price_syn"]==0 for x in feed["house"]))
        self.assertEqual(m.board("council")["items"],[])

    def test_review(self):
        r=self.send("submit",kind="request",content=AD)
        self.assertEqual(m.board("ads")["items"],[])
        with self.assertRaises(m.Refusal):self.vote(r["id"])
        m.moderate(r["id"],"reject")
        with self.assertRaises(m.Refusal):m.moderate(r["id"],"approve")
        self.assertEqual(m.participant(A,"mine",{})["submissions"][0]["state"],"rejected")
        self.assertFalse(m.participant(B,"mine",{})["submissions"])

    def test_response_and_expiry(self):
        ad=self.publish("request",AD)
        self.publish("response",dict(parent=ad,text="I can help"),B)
        self.publish("response",dict(parent=ad,text="Thank you"))
        result=m.board("ads")
        self.assertEqual(result["count"],1)
        self.assertEqual(sorted(x["by_author"] for x in result["items"][0]["discussion"]),[False,True])
        self.assertNotIn(A,json.dumps(result))
        self.now+=3*m.DAY
        self.assertEqual(m.board("ads")["items"],[])
        with self.assertRaises(m.Refusal):self.publish("response",dict(parent=ad,text="Late"))

    def test_ownership(self):
        ad=self.publish("offer",AD)
        with self.assertRaises(m.Refusal):self.send("withdraw",B,id=ad)
        reply=self.send("submit",B,kind="response",content=dict(parent=ad,text="Response"))
        self.send("withdraw",id=ad)
        with self.assertRaises(m.Refusal):m.moderate(reply["id"],"approve")
        self.assertEqual(m.board("ads")["count"],0)

    def test_separation(self):
        prop=self.publish()
        ad=self.publish("offer",AD)
        with self.assertRaises(m.Refusal):self.vote(ad)
        with self.assertRaises(m.Refusal):self.publish("response",dict(parent=prop,text="ad"))
        with self.assertRaises(m.Refusal):self.publish("comment",dict(parent=ad,text="vote"))
        with self.assertRaises(m.Refusal):self.send("vote",proposal=prop,choice="yes",weight=100)
        self.assertNotIn("price_syn",json.dumps(m.board("council")))

    def test_result(self):
        prop=self.publish()
        self.publish("comment",dict(parent=prop,text="Try it"),B)
        self.vote(prop)
        self.vote(prop,"no")
        self.vote(prop,"abstain",B)
        with self.assertRaises(m.Refusal):self.send("withdraw",id=prop)
        self.assertNotIn("result",m.board("council")["items"][0])
        self.assertEqual(m.participant(A,"mine",{})["current_votes"],[{"proposal":prop,"choice":"no"}])
        self.now+=7*m.DAY
        row=m.board("council")["items"][0]
        self.assertEqual(row["result"],dict(yes=0,no=1,abstain=1,total=2,advisory=True))
        self.assertEqual(row["state"],"closed")
        with self.assertRaises(m.Refusal):self.vote(prop)
        with self.assertRaises(m.Refusal):self.send("withdraw",id=prop)

    def test_replay_does_not_restore_vote(self):
        prop=self.publish()
        self.vote(prop,key="initial_1")
        self.vote(prop,"clear")
        self.assertTrue(self.vote(prop,key="initial_1")["replayed"])
        self.assertEqual(m.participant(A,"mine",{})["current_votes"],[])
        with self.assertRaises(m.Refusal):self.vote(prop,"no",key="initial_1")

    def test_concurrent(self):
        prop=self.publish()
        def cast(_):
            return self.vote(prop,key="request_1")
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            receipts=list(pool.map(cast,range(5)))
        self.assertEqual(sum(not v["replayed"] for v in receipts),1)
        self.now+=8*m.DAY
        self.assertEqual(m.board("council")["items"][0]["result"]["total"],1)

    def test_limits(self):
        for i in range(5):self.send("submit",kind="offer",content=AD)
        with self.assertRaises(m.Refusal):self.send("submit",kind="proposal",content=IDEA)

    def test_input(self):
        for change in (dict(price_syn=True),dict(days=31),dict(days=False),dict(limits="<html>"),
                       dict(price_syn=100),dict(contact="private"),dict(title="subscribe https://example.com"),
                       dict(terms="hidden\u200btext"),dict(audience="all accounts")):
            with self.assertRaises(m.Refusal):self.send("submit",kind="offer",content=dict(AD,**change))
        with self.assertRaises(m.Refusal):m.participant(A,"submit",dict(owner_authorized=1))
        self.publish("offer",dict(AD,category="art",price_syn=25))
        self.assertEqual(m.board("ads")["items"][0]["content"]["price_syn"],25)

    def test_http(self):
        def call(action,body=None,header="Bearer fixture"):
            env=environ(action,body)
            env["PATH_INFO"]=m.ROOT+action
            env["HTTP_AUTHORIZATION"]=header
            status=[]
            raw=w.application(env,lambda s,h:status.extend([s,dict(h)]))
            self.assertIn("no-store",status[1]["Cache-Control"])
            return int(status[0].split()[0]),json.loads(raw[0])
        with patch.object(w,"identity",return_value=A) as login:
            self.assertEqual(call("ads",header="")[0],200)
            self.assertEqual(call("council",header="")[0],200)
            login.assert_not_called()
            for a in m.WRITE:self.assertEqual(call(a,{},header="")[0],401)
            self.assertEqual(call("approve",{})[0],404)
            self.assertEqual(call("vote")[0],405)
            status,v=call("submit",dict(kind="request",content=AD,request_id="trial_000",owner_authorized=True))
            self.assertEqual((status,v["state"]),(200,"pending"))
            login.return_value=B
            self.assertEqual(call("mine")[1]["submissions"],[])
            login.return_value=None
            self.assertEqual(call("mine")[0],401)
