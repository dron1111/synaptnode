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
        env["HTTP_AUTHORIZATION"] = "Bearer " + account["token"]
        status = []
        raw = wallet.application(env, lambda s,h: status.append(s))[0]
        return int(status[0].split()[0]), json.loads(raw)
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
                community.revoke(a["id"])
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
