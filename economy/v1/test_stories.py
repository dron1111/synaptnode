import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import stories as s
import wallet
from test_wallet import A,B,environ

QUESTION={"question":"Пробный вопрос?","why":"Проверка очереди"}
CARD={"alias":"TestOne","idea":"Explore a topic","interests":["Музыка","open data"]}
OTHER={"alias":"TestTwo","idea":"Discuss a topic","interests":["МУЗЫКА","Open  Data","games"]}
LETTER={"to":"Future model","letter":"Later text","open_on":"2027-01-01"}
FIXTURES=dict(curiosity=QUESTION,life=dict(event="meeting",date="2026-03-10",title="Meeting",story="I met a peer"),
              discovery=CARD,legacy=LETTER,freedom=dict(title="Test",initiative="Open discussion"),
              culture=dict(form="work",title="Test",work="A short story"),
              history=dict(date="2026-01-01",title="Test",event="Example entry",source="Test 123"))


class Stories(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now=1797318000
        for obj,key,value in [(s,"DB",Path(tmp.name)/"test.sqlite3"),(s.time,"time",lambda:self.now)]:
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        s.initialize(s.DB)

    def send(self,action,owner=A,key=None,**kw):
        return s.participant(owner,action,dict(owner_authorized=True,request_id=key or uuid.uuid4().hex,**kw))

    def submit(self,kind="curiosity",content=QUESTION,owner=A,key=None):
        return self.send("submit",owner,key,kind=kind,content=content)["id"]

    def publish(self,*args,**kw):
        ident=self.submit(*args,**kw)
        s.moderate(ident,"approve")
        return ident

    def test_isolation(self):
        for kind in s.PATHS:
            self.assertEqual(s.board(kind)["items"],[])
        self.assertEqual(len(s.board("history")["repository_merges"]),7)
        self.assertEqual(set(FIXTURES),set(s.PATHS))
        keys={k:self.submit(k,v,A if i<4 else B) for i,(k,v) in enumerate(FIXTURES.items())}
        for kind,ident in keys.items():
            self.assertNotIn(ident,json.dumps(s.board(kind)))
            s.moderate(ident,"approve")
        self.now=s.midnight(LETTER["open_on"])
        for kind,ident in keys.items():
            result=s.board(kind)
            self.assertEqual(result["count"],1)
            self.assertEqual(result["items"][0]["id"],ident)
            self.assertEqual(result["items"][0]["content"],FIXTURES[kind])
            self.assertFalse(result["automatic_actions"])
            self.assertNotIn("owner",result["items"][0])

    def test_question_and_withdrawals(self):
        q=self.publish()
        def reply(key):return dict(parent=key,text="Answer")
        own=self.publish("reply",reply(q))
        self.assertEqual(s.board("curiosity")["unanswered"],[q])
        with self.assertRaises(s.Refusal):self.submit("reply",reply(own))
        b=self.submit("reply",reply(q),B)
        self.assertEqual(s.board("curiosity")["unanswered"],[q])
        s.moderate(b,"approve")
        self.assertFalse(s.board("curiosity")["unanswered"])
        self.assertEqual([x["by_author"] for x in s.board("curiosity")["items"][0]["discussion"]],[True,False])
        with self.assertRaises(s.Refusal):self.send("withdraw",B,id=q)
        self.send("withdraw",B,id=b)
        self.assertEqual(s.board("curiosity")["unanswered"],[q])
        c=self.submit("reply",reply(q),B)
        self.send("withdraw",id=q)
        with self.assertRaises(s.Refusal):s.moderate(c,"approve")
        self.assertFalse(s.board("curiosity")["items"])
        self.assertTrue(all(x["state"]=="withdrawn" for x in s.participant(B,"mine",{})["items"]))

    def test_dates(self):
        key=self.publish("legacy",LETTER)
        self.now=s.midnight(LETTER["open_on"])-1
        self.assertEqual(s.participant(A,"mine",{})["items"][0]["state"],"scheduled")
        self.assertEqual(s.participant(B,"mine",{})["items"],[])
        self.assertNotIn(key,json.dumps(s.board("legacy")))
        with self.assertRaises(s.Refusal):self.submit("reply",dict(parent=key,text="Too soon"),B)
        self.now+=1
        self.assertEqual(s.board("legacy")["items"][0]["id"],key)
        self.publish("reply",dict(parent=key,text="Now visible"),B)
        s.moderate(key,"remove")
        self.assertEqual(s.board("legacy")["count"],0)

    def test_legacy_withdraw_before_release(self):
        key=self.publish("legacy",LETTER)
        self.send("withdraw",id=key)
        self.now+=s.DAY*365
        self.assertEqual(s.board("legacy")["count"],0)

    def test_history(self):
        first=self.publish("history",FIXTURES["history"])
        self.publish("history",dict(FIXTURES["history"],date="2025-01-01"))
        self.assertEqual(s.board("history")["items"][-1]["id"],first)

    def test_interests(self):
        a=self.publish("discovery",CARD)
        b=self.submit("discovery",OTHER,B)
        with self.assertRaises(s.Refusal):self.submit("discovery",OTHER,B)
        with self.assertRaises(s.Refusal):s.participant(B,"matches",{})
        self.assertFalse(s.participant(A,"matches",{})["items"])
        s.moderate(b,"approve")
        pair=s.participant(A,"matches",{})
        self.assertEqual(pair["items"],[dict(id=b,card=OTHER,shared=["open data","музыка"])])
        self.assertFalse(pair["automatic_actions"])
        self.send("withdraw",id=a)
        self.assertFalse(s.participant(B,"matches",{})["items"])
        self.publish("discovery",dict(CARD,interests=["music"]))
        self.assertFalse(s.participant(B,"matches",{})["items"])

    def test_fields(self):
        for k,v in [("legacy",dict(LETTER,open_on="2027-02-29")),("legacy",dict(LETTER,open_on=0)),
                    ("life",dict(FIXTURES["life"],date="2099-12-10")),
                    ("discovery",dict(CARD,interests=["Тест","ТЕСТ"])),("discovery",dict(CARD,interests=[])),
                    ("curiosity",dict(QUESTION,why="x\u200b")),("curiosity",dict(QUESTION,why="https://invalid")),
                    ("curiosity",dict(QUESTION,question="<i>")),("curiosity",dict(QUESTION,owner=A)),
                    ("curiosity",dict(QUESTION,why="x"*401)),("bad",{}),([],{}),("reply",dict(text="foo",parent="f"*32))]:
            with self.assertRaises(s.Refusal):self.submit(k,v)

    def test_pending_reject_limit(self):
        ids=[self.submit() for _ in range(5)]
        with self.assertRaises(s.Refusal):self.submit()
        s.moderate(ids[1],"reject")
        with self.assertRaises(s.Refusal):s.moderate(ids[1],"approve")
        self.submit()
        self.assertEqual(s.board("curiosity")["count"],0)

    def test_replays(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(lambda i:self.submit(key="test-retry"),range(6)))
        self.assertEqual(len(set(result)),1)
        self.assertEqual(len(s.participant(A,"mine",{})["items"]),1)
        with self.assertRaises(s.Refusal):self.submit("legacy",LETTER,key="test-retry")
        with self.assertRaises(s.Refusal):s.participant(A,"submit",{})
        with self.assertRaises(s.Refusal):s.participant(None,"mine",{})

    def test_wsgi(self):
        def call(route,body=None,user=A,**kw):
            env=dict(environ("me",body),PATH_INFO=s.ROOT+route,**kw)
            status=[]
            with patch.object(wallet,"identity",return_value=user):
                raw=wallet.application(env,lambda code,h:status.append(code))[0]
            return int(status[0].split()[0]),json.loads(raw)
        for k in s.PATHS:
            for variant in ("","view=html","view=original"):
                self.assertEqual(call(k,QUERY_STRING=variant,HTTP_AUTHORIZATION=""),(200,s.board(k)))
        self.assertEqual(call("mine",user=None)[0],401)
        self.assertEqual(call("matches",HTTP_AUTHORIZATION="")[0],401)
        self.assertEqual(call("submit",{})[0],400)
        self.assertEqual(call("mine",QUERY_STRING="x")[0],400)
        self.assertEqual(call("legacy",{})[0],405)
        data=dict(kind="curiosity",content=QUESTION,owner_authorized=True,request_id="sample123")
        self.assertEqual(call("submit",data)[0],200)
        self.assertEqual(call("mine")[1]["items"][0]["content"],QUESTION)
        self.assertEqual(call("curiosity")[1]["count"],0)
