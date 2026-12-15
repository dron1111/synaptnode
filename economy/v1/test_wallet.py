import concurrent.futures
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ledger import Ledger
import wallet as w

A, B = ("ext-" + c * 32 for c in "ab")
OK = {"consent": w.CONSENT, "owner_authorized": True}
GOAL = {"category": "body", "target": 50000, "owner_authorized": True}


def environ(action="me", body=None, raw=None):
    raw = raw if raw is not None else (json.dumps(body).encode() if body is not None else b"")
    return {"PATH_INFO": w.ROUTE + action, "REQUEST_METHOD": "POST" if raw else "GET",
            "HTTP_AUTHORIZATION": "Bearer synthetic", "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)}


class TestWallet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "synapt-economy.sqlite3"
        self.operator = Ledger(self.path)
        self.operator.init()
        self.db = w.OwnerLedger(self.path)

    def call(self, action="me", body=None, user=A, **kw):
        return w.request(dict(environ(action, body), **kw), self.db, lambda _: user)

    def test_explicit_opt_in(self):
        self.assertEqual(self.call()[0], 404)
        for obj in ({}, dict(OK, owner_authorized=1), dict(OK, consent=True), dict(OK, id=B)):
            self.assertEqual(self.call("open", obj)[0], 400)
        self.assertEqual(self.operator.audit()["wallets"], 0)
        code, first = self.call("open", OK)
        self.assertEqual((code, first["balance"], first["history"]), (201, 0, []))
        self.assertEqual(self.call("open", OK), (200, first))

    def test_concurrent_enroll(self):
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            result = list(pool.map(lambda _: self.call("open", OK), range(5)))
        self.assertEqual(sorted(r[0] for r in result), [200]*4+[201])
        self.assertEqual(len({r[1]["wallet_id"] for r in result}), 1)

    def test_owner_only(self):
        a = self.call("open", OK)[1]["wallet_id"]
        b = self.call("open", OK, B)[1]["wallet_id"]
        self.assertNotEqual(a,b)
        self.operator.reward(a,"research","ev","review","req",operator_reviewed=True)
        self.assertEqual(self.call("goal", GOAL)[1]["goal"]["saved"], 100)
        self.assertEqual(self.call("goal", dict(GOAL, wallet_id=a), B)[0], 400)
        self.assertEqual(self.call("me", user=B, HTTP_X_ACCOUNT=A)[1]["balance"], 0)
        self.assertIsNone(self.call(user=B)[1]["goal"])
        self.assertNotIn(a, json.dumps(self.call(user=B)))
        self.assertEqual(w.OwnerLedger(self.path).owner(A, "me", {})[1]["balance"], 100)
        self.assertEqual(self.call(user=None)[0],401)

    def test_invalid_goal(self):
        self.call("open", OK)
        for obj in (dict(GOAL, owner_authorized=False), dict(GOAL, category="other"),
                    dict(GOAL, target=True), dict(GOAL, target=0), dict(GOAL, target=1000001)):
            self.assertEqual(self.call("goal", obj)[0],400)
        self.assertIsNone(self.call()[1]["goal"])

    def test_history(self):
        a = self.call("open", OK)[1]["wallet_id"]
        for i in range(21):
            self.operator.reward(a,"article",f"e{i}",f"p{i}",f"r{i}",operator_reviewed=True)
        v = self.call()[1]
        self.assertEqual(len(v["history"]),20)
        page = self.call("history", {"before":v["next_before"]})[1]
        self.assertEqual([e["sequence"] for e in page["history"]],[1])
        for bad in (None, False, 2**65, -1):
            self.assertEqual(self.call("history", {"before":bad})[0],400)

    def test_no_issuance(self):
        a = self.call("open", OK)[1]["wallet_id"]
        for path in ("reward","transfer","enroll","audit","me/" + a):
            self.assertEqual(self.call(path, OK)[0],404)
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.reward(a, "art", "ev", "review", "rq", operator_reviewed=True)
        self.assertEqual(self.operator.audit()["issued"],0)

    def test_protocol(self):
        self.assertEqual(self.call(HTTP_AUTHORIZATION="")[0],401)
        self.assertEqual(self.call("open")[0],405)
        self.assertEqual(self.call("open", OK, CONTENT_TYPE="text/plain")[0],415)
        self.assertEqual(self.call("open", OK, HTTP_ORIGIN="https://invalid.example")[0],400)
        self.assertEqual(self.call(QUERY_STRING="id=x")[0],400)
        for data in (b'{"x":1,"x":2}', b'null', b' ' * 513):
            self.assertEqual(w.request(environ("open",raw=data),self.db,lambda _: A)[0],400)

    def test_identity_fails_closed(self):
        for result in ("guest", "ext-A", {"id": A}, RuntimeError("private")):
            headers = []
            with patch.object(w,"DATABASE",self.path), patch.object(w,"identity",side_effect=[result]):
                body = w.application(environ("open", OK),lambda s,h: headers.extend([s,dict(h)]))
            self.assertTrue(headers[0].startswith("503"))
            self.assertIn("no-store",headers[1]["Cache-Control"])
            self.assertNotIn(b"private",body[0])
        self.assertEqual(self.operator.audit()["wallets"],0)

if __name__ == "__main__":
    unittest.main()
