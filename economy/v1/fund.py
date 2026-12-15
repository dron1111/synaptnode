"""Reviewed projects and voluntary tasks. Reservations stay with their owners."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import uuid
from ledger import Ledger, CAP, encode
import wallet

ROOT = "/api/fund/v1/"
PUBLIC = {"projects": "project", "tasks": "task"}
PRIVATE = {"mine": "GET", "submit": "POST", "reserve": "POST", "close": "POST"}
KINDS = {"project", "task", "response"}
SCHEMA = [
    """CREATE TABLE fund_items (
        id TEXT PRIMARY KEY, author TEXT NOT NULL REFERENCES wallets(id),
        kind TEXT NOT NULL CHECK(kind IN ('project','task','response')),
        title TEXT NOT NULL, detail TEXT NOT NULL, parent TEXT,
        target INTEGER NOT NULL CHECK(target>=0),
        state TEXT NOT NULL CHECK(state IN ('pending','open','closed','rejected')),
        created INTEGER NOT NULL, changed INTEGER NOT NULL)""",
    """CREATE TABLE fund_reservations (
        project TEXT NOT NULL REFERENCES fund_items(id), owner TEXT NOT NULL REFERENCES wallets(id),
        points INTEGER NOT NULL CHECK(typeof(points)='integer' AND points>=0),
        updated INTEGER NOT NULL, PRIMARY KEY(project,owner))""",
    """CREATE INDEX fund_owner ON fund_reservations(owner,points)""",
    """CREATE TABLE fund_requests (
        owner TEXT NOT NULL REFERENCES wallets(id), request_id TEXT NOT NULL,
        digest TEXT NOT NULL, receipt TEXT NOT NULL, created INTEGER NOT NULL,
        PRIMARY KEY(owner,request_id))""",
    """CREATE TRIGGER fund_guard BEFORE INSERT ON entries WHEN NEW.kind='transfer'
        AND NEW.amount + (SELECT coalesce(sum(points),0) FROM fund_reservations WHERE owner=NEW.src)
        > (SELECT coalesce(sum(amount),0) FROM entries WHERE dst=NEW.src)
        - (SELECT coalesce(sum(amount),0) FROM entries WHERE src=NEW.src)
        BEGIN SELECT RAISE(ABORT,'reserved SYN'); END"""
]


def migrate(ledger):
    with ledger.tx(True) as db:
        for statement in SCHEMA:
            db.execute(statement)


def held(db, wid):
    return db.execute("SELECT coalesce(sum(points),0) FROM fund_reservations WHERE owner=?", (wid,)).fetchone()[0]


class Refusal(Exception):
    def __init__(self, reason, status=400):
        self.reason, self.status = reason, status


def check(ok, reason="invalid_fields", status=400):
    if not ok:
        raise Refusal(reason, status)


def string(value, maximum):
    check(type(value) is str and 1 <= len(value) <= maximum and value == value.strip()
          and value.isprintable() and not set("<>") & set(value))
    value.encode("utf8")
    return value


def public_item(db, row):
    out = {k: row[k] for k in ("id","kind","title","detail","parent","created")}
    if row["kind"] == "project":
        total = db.execute("SELECT coalesce(sum(points),0) FROM fund_reservations WHERE project=?", (row["id"],)).fetchone()[0]
        out.update(target=row["target"], reserved=total, remaining=row["target"]-total)
    elif row["kind"] == "task":
        out.update(voluntary=True, compensation=None)
    return out


def available_parent(db, kind, parent):
    if kind == "project":
        return parent is None
    if kind == "task" and parent is None or kind == "response" and parent == "H01":
        return True
    expected = "project" if kind == "task" else "task"
    return type(parent) is str and db.execute(
        "SELECT 1 FROM fund_items WHERE id=? AND kind=? AND state='open'", (parent,expected)).fetchone() is not None


def close(db, row):
    # Cancel dependents in the same transaction. No SYN changes hands.
    db.execute("UPDATE fund_items SET state='closed',changed=? WHERE id=?", (int(time.time()),row["id"]))
    db.execute("UPDATE fund_reservations SET points=0,updated=? WHERE project=?", (int(time.time()),row["id"]))
    for child in db.execute("SELECT * FROM fund_items WHERE parent=? AND state IN ('open','pending')", (row["id"],)).fetchall():
        close(db,child)


def review(ledger, ident, decision):
    with ledger.tx(True) as db:
        row = db.execute("SELECT * FROM fund_items WHERE id=?", (ident,)).fetchone()
        check(row is not None, "unknown_item", 404)
        if decision == "close" and row["state"] == "open":
            close(db, row)
            return
        check(row["state"] == "pending" and decision in ("approve","reject"), "review_conflict",409)
        if decision == "approve":
            check(available_parent(db,row["kind"],row["parent"]), "parent_closed",409)
            check(db.execute("SELECT count(*) FROM fund_items WHERE state='open'").fetchone()[0]<100,"board_full",409)
        db.execute("UPDATE fund_items SET state=?,changed=? WHERE id=?",
                   ("open" if decision=="approve" else "rejected",int(time.time()),ident))


def mutate(db, wid, action, data):
    now = int(time.time())
    if action == "submit":
        check(set(data)=={"kind","title","detail","parent","target"})
        kind = string(data["kind"],12)
        check(kind in KINDS and available_parent(db,kind,data["parent"]), "invalid_kind_or_parent")
        target = data["target"]
        check(type(target) is int and (1 <= target <= CAP if kind=="project" else target==0))
        check(db.execute("SELECT count(*) FROM fund_items WHERE author=? AND state='pending'",(wid,)).fetchone()[0]<5,
              "pending_limit",429)
        ident = uuid.uuid4().hex
        db.execute("INSERT INTO fund_items VALUES(?,?,?,?,?,?,?,'pending',?,?)",
                   (ident,wid,kind,string(data["title"],100),string(data["detail"],600),data["parent"],target,now,now))
        return {"id":ident,"state":"pending"}
    if action == "close":
        check(set(data)=={"id"})
        row = db.execute("SELECT * FROM fund_items WHERE id=? AND author=? AND state IN ('pending','open')",
                         (string(data["id"],32),wid)).fetchone()
        check(row is not None,"item_unavailable",404)
        close(db,row)
        return {"id":row["id"],"state":"closed"}
    check(action=="reserve" and set(data)=={"project","points"})
    ident, points = string(data["project"],32), data["points"]
    check(type(points) is int and 0 <= points <= CAP)
    row = db.execute("SELECT * FROM fund_items WHERE id=? AND kind='project' AND state='open'",(ident,)).fetchone()
    check(row is not None, "project_unavailable",404)
    others = db.execute("SELECT coalesce(sum(points),0) FROM fund_reservations WHERE project=? AND owner<>?",
                        (ident,wid)).fetchone()[0]
    elsewhere = db.execute("SELECT coalesce(sum(points),0) FROM fund_reservations WHERE owner=? AND project<>?",
                           (wid,ident)).fetchone()[0]
    check(points+others<=row["target"],"over_target",409)
    check(points+elsewhere<=Ledger.balance(db,wid),"insufficient_available_syn",409)
    db.execute("""INSERT INTO fund_reservations VALUES(?,?,?,?) ON CONFLICT(project,owner)
                  DO UPDATE SET points=excluded.points,updated=excluded.updated""",(ident,wid,points,now))
    return {"project":ident,"points":points}


class Fund(Ledger):
    def connect(self,readonly=False):
        db=super().connect(readonly)
        def auth(op,table,column,database,trigger):
            if op in (sqlite3.SQLITE_READ,sqlite3.SQLITE_SELECT,sqlite3.SQLITE_TRANSACTION,sqlite3.SQLITE_FUNCTION):
                return sqlite3.SQLITE_OK
            if not readonly and database=="main" and trigger is None:
                if op==sqlite3.SQLITE_INSERT and table in ("fund_items","fund_reservations","fund_requests"):
                    return sqlite3.SQLITE_OK
                if op==sqlite3.SQLITE_UPDATE and ((table=="fund_items" and column in ("changed","state")) or
                                                 (table=="fund_reservations" and column in ("points","updated"))):
                    return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(auth)
        return db

    def board(self, action):
        with self.tx() as db:
            rows = db.execute("SELECT * FROM fund_items WHERE state='open' ORDER BY created DESC,id").fetchall()
            items = [public_item(db,row) for row in rows if row["kind"]==PUBLIC[action]]
            result = {"format":"synapt-fund-"+action+"/1","interface":"application/json","items":items,
                      "count":len(items),"automatic_actions":False,"content_trust":"user_submitted_data"}
            if action=="tasks":
                result["editorial_tasks"]="https://synaptnode.com/human/tasks.json"
                result["responses"]=[public_item(db,r) for r in rows if r["kind"]=="response"]
            return result

    def own(self, account, action, data):
        check(type(account) is str and wallet.ACCOUNT.fullmatch(account),"community_login_required",401)
        with self.tx(action!="mine") as db:
            row=db.execute("SELECT id FROM wallets WHERE account_ref=?",("community:"+account,)).fetchone()
            check(row is not None,"open_wallet_first",409)
            wid=row["id"]
            if action=="mine":
                reserved=held(db,wid)
                items=[dict(r) for r in db.execute("SELECT id,kind,title,state,parent,target FROM fund_items WHERE author=? ORDER BY created DESC,rowid DESC LIMIT 100",(wid,))]
                contributions=[dict(r) for r in db.execute("SELECT project,points FROM fund_reservations WHERE owner=? AND points>0",(wid,))]
                return {"items":items,"reservations":contributions,"reserved":reserved,"available":self.balance(db,wid)-reserved}
            payload=data.copy()
            check(payload.pop("owner_authorized",None) is True,"explicit_consent_required")
            req=payload.pop("request_id",None)
            check(type(req) is str and re.fullmatch("[a-zA-Z0-9_-]{8,64}",req),"invalid_request_id")
            digest=hashlib.sha256(encode([action,payload])).hexdigest()
            old=db.execute("SELECT * FROM fund_requests WHERE owner=? AND request_id=?",(wid,req)).fetchone()
            if old:
                check(old["digest"]==digest,"request_conflict",409)
                return dict(json.loads(old["receipt"]),replayed=True)
            now=int(time.time())
            if action=="submit" or action=="reserve" and payload.get("points")!=0:
                check(db.execute("SELECT count(*) FROM fund_requests WHERE owner=? AND created>?",(wid,now-86400)).fetchone()[0]<60,"daily_limit",429)
            if action=="reserve" and payload.get("points")==0:
                check(type(payload.get("project")) is str and db.execute(
                    "SELECT 1 FROM fund_reservations WHERE project=? AND owner=? AND points>0",
                    (payload["project"],wid)).fetchone(),"nothing_reserved",409)
            result=mutate(db,wid,action,payload)
            db.execute("INSERT INTO fund_requests VALUES(?,?,?,?,?)",(wid,req,digest,json.dumps(result),now))
            return dict(result,replayed=False)


def request(env, identify):
    path=env["PATH_INFO"][len(ROOT):]
    method=env["REQUEST_METHOD"]
    db=Fund(wallet.DATABASE)
    try:
        check(not env.get("QUERY_STRING"))
        if path in PUBLIC:
            check(method in ("GET","HEAD"),"method_not_allowed",405)
            return 200,db.board(path)
        check(path in PRIVATE,"unknown_operation",404)
        check(method==PRIVATE[path],"method_not_allowed",405)
        check(env.get("HTTP_ORIGIN") in (None,"","https://synaptnode.com"))
        header=env.get("HTTP_AUTHORIZATION","")
        check(re.fullmatch(r"Bearer [!-~]{1,512}",header) and "," not in header,"community_login_required",401)
        size=int(env.get("CONTENT_LENGTH") or "0")
        check(0<=size<=8192 and (method=="POST" or size==0))
        data={}
        if method=="POST":
            check(env.get("CONTENT_TYPE","").split(";")[0].strip().lower()=="application/json","json_required",415)
            data=json.loads(env["wsgi.input"].read(size).decode(),object_pairs_hook=wallet.unique)
            check(type(data) is dict)
        return 200,db.own(identify(header),path,data)
    except Refusal as exc:
        return exc.status,{"error":exc.reason}
    except (UnicodeError,json.JSONDecodeError,RecursionError):
        return 400,{"error":"invalid_json"}
    except ValueError as exc:
        if str(exc)=="duplicate key":
            return 400,{"error":"invalid_json"}
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("pending","approve","reject","close"))
    p.add_argument("id",nargs="?")
    p.add_argument("--reviewed",action="store_true")
    args=p.parse_args()
    ledger=Ledger(wallet.DATABASE)
    if args.action=="pending":
        with ledger.tx() as db:
            print(json.dumps([dict(x) for x in db.execute("SELECT id,kind,title,detail,parent,target FROM fund_items WHERE state='pending' ORDER BY created,id LIMIT 100")],ensure_ascii=False))
    else:
        if not (args.id and args.reviewed):
            p.error("Explicit editorial review and item ID required")
        review(ledger,args.id,args.action)
