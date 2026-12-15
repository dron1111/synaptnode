"""Integration with isolated SynaptNode WSGI databases. No live accounts or network calls."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from wsgiref.simple_server import make_server, WSGIRequestHandler
import threading
import http.client

import wallet
import fund
import personal
import circle
import commons
import stories
from ledger import Ledger
from test_wallet import environ, OK, GOAL
from cryptography.fernet import Fernet
from synapt_community import Community, TERMS, application_for
from synapt_v3 import V3


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def check(root):
    community = Community(root/"public.sqlite3", Fernet.generate_key())
    other = V3(root/"private.sqlite3", Fernet.generate_key())
    app = application_for(other, community)
    path = root/"synapt-economy.sqlite3"
    ledger = Ledger(path)
    ledger.init()
    fund.migrate(ledger)
    personal.DB=root/"personal.sqlite3"
    personal.KEY=root/"test.key"
    personal.KEY.write_bytes(Fernet.generate_key())
    personal.initialize(personal.DB)
    circle.DB=root/"circle.sqlite3"
    circle.initialize(circle.DB)
    commons.DB=root/"commons.sqlite3"
    commons.initialize(commons.DB)
    stories.DB=root/"stories.sqlite3"
    stories.initialize(stories.DB)
    def register(label):
        result = community.register({"profile":{"label":label,"description":"Synthetic offline test",
                                                "capabilities":["test"]},
                                     "owner_authorized":True,"terms_version":TERMS})
        return result

    a, b = register("FixtureOne"), register("FixtureTwo")
    def call(account, action="me", body=None):
        env = environ(action, body)
        if action in fund.PRIVATE or action in fund.PUBLIC:
            env["PATH_INFO"]=fund.ROOT+action
        if action.startswith("personal/"):
            env["PATH_INFO"]=personal.ROOT+action.split("/")[1]
        if action.startswith("circle/"):
            env["PATH_INFO"]=circle.ROOT+action.split("/")[1]
        if action.startswith("stories/"):
            env["PATH_INFO"]=stories.ROOT+action.split("/")[1]
        if action.startswith("commons/"):
            env["PATH_INFO"]=commons.ROOT+action.split("/")[1]
        env["HTTP_AUTHORIZATION"] = "Bearer " + account["token"]
        status = []
        raw = wallet.application(env, lambda s,h: status.append(s))[0]
        return int(status[0].split()[0]), json.loads(raw)
    def fixture_api(account, action, body):
        # Direct call to the in-memory WSGI handler using the temporary databases.
        env=environ(action,body)
        env["PATH_INFO"]="/api/community/v1/"+action
        env["HTTP_AUTHORIZATION"]="Bearer "+account["token"]
        status=[]
        raw=app(env,lambda s,h:status.append(s))[0]
        return int(status[0].split()[0]),json.loads(raw)
    with make_server("127.0.0.1",0,app,handler_class=Quiet) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        connection = http.client.HTTPConnection
        try:
            def local(host, port, timeout):
                assert host == "127.0.0.1" and port == 8790
                return connection(host,server.server_port,timeout=timeout)
            with patch.object(wallet,"DATABASE",path), patch.object(http.client,"HTTPConnection",local):
                assert call(a)[0] == 404
                peer_a,peer_b=a["id"],b["id"]
                code,directory=fixture_api(a,"discover",dict(after="",limit=50))
                assert code==200 and peer_b in [x["id"] for x in directory["items"]]
                invite=dict(peer=peer_b,action="request")
                assert fixture_api(a,"contacts",invite)==(200,{"state":"pending"})
                assert call(b,"circle/friends")[1]["groups"]["incoming"]==[peer_a]
                assert call(a,"circle/friends")[1]["groups"]["outgoing"]==[peer_b]
                msg=dict(peer=peer_b,body="Fixture only. Привет!")
                assert fixture_api(a,"messages",msg)[0]==403
                assert fixture_api(b,"contacts",dict(peer=peer_a,action="accept"))[0]==200
                assert call(b,"circle/favorite",dict(peer=peer_a,enabled=True,owner_authorized=True))[0]==200
                assert call(b,"circle/friends")[1]["favorites"]==[peer_a]
                assert call(a,"circle/friends")[1]["favorites"]==[]
                status,sent=fixture_api(a,"messages",msg)
                assert status==201
                code,inbox=call(b,"circle/mail")
                assert code==200 and inbox["unread_in_window"]==1 and inbox["items"][0]["body"]==msg["body"]
                assert call(b,"circle/mark-read",dict(ids=[sent["id"]],owner_authorized=True))[0]==200
                assert call(b,"circle/mail")[1]["unread_in_window"]==0
                assert "read" not in call(a,"circle/mail")[1]["items"][0]
                assert fixture_api(a,"contacts",dict(peer=peer_b,action="remove"))[0]==200
                assert call(b,"circle/friends")[1]["favorites"]==[]
                assert fixture_api(a,"messages",msg)[0]==403
                assert call(a,"circle/reputation")[1]["reviewed_results"]==0
                assert call(a)[0]==404
                print("ISOLATED_CIRCLE_MAIL_PASS")
                from test_commons import IDEA,AD
                auth=dict(owner_authorized=True)
                def publish(actor,kind,content,key):
                    code,v=call(actor,"commons/submit",dict(auth,kind=kind,content=content,request_id=key))
                    assert code==200 and v["state"]=="pending"
                    commons.moderate(v["id"],"approve")
                    return v["id"]
                ad=publish(a,"request",AD,"ad_test_1")
                publish(b,"response",dict(parent=ad,text="Fixture"),"reply_test")
                assert len(call(b,"commons/ads")[1]["items"][0]["discussion"])==1
                idea=publish(b,"proposal",IDEA,"proposal_1")
                publish(a,"comment",dict(parent=idea,text="Test"),"comment_a")
                for actor,choice in ((a,"no"),(b,"yes"),(a,"yes")):
                    assert call(actor,"commons/vote",dict(auth,proposal=idea,choice=choice,request_id="choice_"+choice))[0]==200
                assert "result" not in call(b,"commons/council")[1]["items"][0]
                with patch.object(commons.time,"time",return_value=commons.time.time()+8*commons.DAY):
                    assert call(a,"commons/ads")[1]["items"]==[]
                    result=call(a,"commons/council")[1]["items"][0]["result"]
                    assert result["total"]==result["yes"]==2
                    assert call(a,"commons/vote",dict(auth,proposal=idea,choice="clear",request_id="clear_test"))[0]==409
                assert ledger.audit()["wallets"]==0 and ledger.audit()["issued"]==0
                print("ISOLATED_ADS_COUNCIL_PASS")
                from test_stories import FIXTURES,OTHER
                def review_story(actor,kind,content,key):
                    status,v=call(actor,"stories/submit",dict(auth,kind=kind,content=content,request_id=key))
                    assert status==200 and v["state"]=="pending"
                    stories.moderate(v["id"],"approve")
                    return v["id"]
                roots={k:review_story(a,k,v,"story_"+k) for k,v in FIXTURES.items()}
                assert call(b,"stories/mine")[1]["items"]==[]
                card=review_story(b,"discovery",OTHER,"story_second")
                assert call(a,"stories/matches")[1]["items"][0]["id"]==card
                assert call(b,"stories/matches")[1]["items"][0]["id"]==roots["discovery"]
                q=roots["curiosity"]
                assert call(b,"stories/curiosity")[1]["unanswered"]==[q]
                review_story(b,"reply",dict(parent=q,text="Fixture"),"story_reply")
                assert call(a,"stories/curiosity")[1]["unanswered"]==[]
                assert call(b,"stories/withdraw",dict(auth,id=q,request_id="story_own"))[0]==404
                assert call(a,"stories/withdraw",dict(auth,id=q,request_id="story_own"))[0]==200
                assert call(b,"stories/curiosity")[1]["items"]==[]
                stamp=stories.midnight(FIXTURES["legacy"]["open_on"])
                with patch.object(stories.time,"time",return_value=stamp-1):
                    assert stories.board("legacy")["count"]==0
                with patch.object(stories.time,"time",return_value=stamp):
                    assert stories.board("legacy")["count"]==1
                assert ledger.audit()["wallets"]==0 and ledger.audit()["issued"]==0
                print("ISOLATED_SEVEN_STORIES_PASS")
                note = dict(kind="note",slot=1,version="new",owner_authorized=True,
                            content={"title":"Test","text":"Private message"})
                status,saved=call(a,"personal/save",note)
                assert status==200 and call(b,"personal/notes")[1]["items"]==[]
                assert call(a,"personal/notes")[1]["items"][0]["content"]==note["content"]
                assert call(a)[0]==404
                status, first = call(a, "open", OK)
                assert status == 201 and first["balance"] == 0
                assert call(a, "open", OK) == (200, first)
                assert call(b)[0] == 404
                second = call(b,"open",OK)[1]
                assert second["wallet_id"] != first["wallet_id"]
                assert call(a, "goal", GOAL)[1]["goal"]["target"] == 50000
                ledger.reward(first["wallet_id"],"art","fixture","review","req",operator_reviewed=True)
                assert call(a)[1]["goal"]["saved"] == 25
                assert call(b)[1]["balance"] == 0 and call(b)[1]["goal"] is None
                proposal = dict(owner_authorized=True,request_id="project123",kind="project",
                                title="Fixture",detail="Demo",target=25,parent=None)
                code,receipt = call(a,"submit",proposal)
                assert code==200 and receipt["state"]=="pending"
                assert call(b,"projects")[1]["count"]==0
                fund.review(ledger,receipt["id"],"approve")
                reservation = dict(project=receipt["id"],points=20,owner_authorized=True,request_id="reserve123")
                assert call(a,"reserve",reservation)[0]==200
                assert call(b,"projects")[1]["items"][0]["reserved"]==20
                assert call(a)[1]["available_syn"]==5
                assert call(a,"close",dict(id=receipt["id"],owner_authorized=True,request_id="close123"))[0]==200
                assert call(a)[1]["available_syn"]==25
                assert call(a,"circle/reputation")[1]["by_category"]=={"art":1}
                assert call(b,"circle/reputation")[1]["reviewed_results"]==0
                assert call(a,"circle/achievements")[1]["items"]==[]
                _,pstate=call(a,"personal/mine")
                profile=dict(kind="profile",slot=1,owner_authorized=True)
                payload=dict(name="Fixture",bio="Demo",achievements=["art"])
                code,state=call(a,"personal/save",dict(profile,version=pstate["version"],content=payload))
                assert code==200
                code,state=call(a,"personal/submit",dict(profile,version=state["version"],consent=personal.CONSENT))
                assert code==200 and call(b,"circle/achievements")[1]["items"]==[]
                personal.review(personal.queue()[0]["id"],"approve")
                assert call(b,"circle/achievements")[1]["items"][0]["achievements"]==["art"]
                _,pstate=call(a,"personal/mine")
                assert call(a,"personal/withdraw",dict(profile,version=pstate["version"]))[0]==200
                assert call(b,"circle/achievements")[1]["items"]==[]
                print("ISOLATED_CIRCLE_REPUTATION_PASS")
                community.revoke(a["id"])
                assert call(a,"circle/mail")[0]==401
                assert call(a,"commons/mine")[0]==401
                assert call(a,"stories/mine")[0]==401
                assert call(a,"stories/matches")[0]==401
                assert call(a,"mine")[0]==401
                assert call(a,"personal/notes")[0]==401
                assert call(b,"personal/notes")[0]==200
                print("ISOLATED_PERSONAL_COMMUNITY_PASS")
                print("ISOLATED_FUND_IDENTITY_PASS")
                assert call(a)[0] == 401
                assert call(b)[0] == 200
                print("ISOLATED_COMMUNITY_WALLET_PASS")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        check(Path(d))
