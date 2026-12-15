"""Private account views over the existing community contacts and mailbox."""
from contextlib import closing, contextmanager
import hashlib
import http.client
import json
import os
import re
import sqlite3

import personal
import wallet
from ledger import Ledger, REWARDS

ROOT = "/api/circle/v1/"
DB = wallet.DATABASE.with_name("circle.sqlite3")
READ = {"friends","mail","reputation"}
WRITE = {"favorite","mark-read"}
ID = re.compile("[0-9a-f]{32}")


class Refused(Exception):
    def __init__(self, status, reason):
        self.status, self.reason = status, reason


def require(condition, status=400, reason="invalid_request"):
    if not condition:
        raise Refused(status, reason)


def initialize(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        BEGIN;
        CREATE TABLE flags(
          owner TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('favorite','read')),
          target TEXT NOT NULL, PRIMARY KEY(owner,kind,target)
        ) WITHOUT ROWID;
        PRAGMA user_version=1;
        COMMIT;""")


def digest(*parts):
    return hashlib.sha256(":".join(("circle-v1",*parts)).encode()).hexdigest()


@contextmanager
def flags(write=False):
    mode = "rw" if write else "ro"
    if DB.is_symlink() or not DB.is_file():
        raise RuntimeError("Storage unavailable")
    with closing(sqlite3.connect(DB.as_uri()+"?mode="+mode,uri=True,isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if db.execute("PRAGMA user_version").fetchone()[0]!=1:
            raise RuntimeError("Store version")
        yield db
        db.commit()


def fetch(header, collection):
    if collection not in ("contacts","messages"):
        raise ValueError("Unexpected collection")
    conn=http.client.HTTPConnection("127.0.0.1",8790,timeout=4)
    try:
        conn.request("GET","/api/community/v1/"+collection,headers={
            "Host":"synaptnode.com","Accept":"application/json","Authorization":header,
            "X-Forwarded-Proto":"https"})
        response=conn.getresponse()
        if response.status in (401,403):
            raise Refused(401,"community_login_required")
        if response.status==429:
            raise Refused(429,"community_quota")
        if response.status!=200 or response.headers.get_content_type()!="application/json":
            raise RuntimeError("Community unavailable")
        raw=response.read(524289)
        if len(raw)>524288:
            raise RuntimeError("Unexpected response size")
        result=json.loads(raw,object_pairs_hook=wallet.unique)
        if (result.get("collection")!=collection or type(result.get("items")) is not list
                or len(result["items"])!=result.get("count")
                or len(result["items"])>(20 if collection=="messages" else 100)):
            raise RuntimeError("Unexpected community response")
        return result["items"]
    finally:
        conn.close()


def account_id(value):
    return type(value) is str and wallet.ACCOUNT.fullmatch(value) is not None


def friends(me, rows, data=None):
    owner=digest(me)
    groups={"accepted":[],"incoming":[],"outgoing":[],"declined":[],"removed":[]}
    seen=set()
    for r in rows:
        peer=r["peer"]
        if not account_id(peer) or peer==me or r["requester"] not in (peer,me) or peer in seen:
            raise RuntimeError("Contact mismatch")
        seen.add(peer)
        state=r["state"]
        if state=="pending":
            state="outgoing" if r["requester"]==me else "incoming"
        elif state not in ("accepted","declined","removed"):
            raise RuntimeError("Unknown contact state")
        groups[state].append(peer)
    with flags(data is not None) as db:
        if data is not None:
            require(set(data)=={"owner_authorized","peer","enabled"} and type(data["enabled"]) is bool
                    and account_id(data["peer"]))
            peer=data["peer"]
            require(peer in groups["accepted"] or not data["enabled"],409,"accepted_contact_required")
            pair=(owner,digest(me,"favorite",peer))
            if data["enabled"]:
                db.execute("INSERT OR IGNORE INTO flags VALUES (?,'favorite',?)",pair)
            else:
                db.execute("DELETE FROM flags WHERE owner=? AND kind='favorite' AND target=?",pair)
            return {"peer":peer,"favorite":data["enabled"]}
        selected={r[0] for r in db.execute("SELECT target FROM flags WHERE owner=? AND kind='favorite'",(owner,))}
    favorites=[p for p in groups["accepted"] if digest(me,"favorite",p) in selected]
    return {"format":"synapt-friends-private/1","favorites":favorites,"groups":groups,
            "counts":{k:len(v) for k,v in groups.items()},"visible_limit":100}


def mail(me, rows, data=None):
    owner=digest(me)
    items=[]
    incoming=set()
    seen=set()
    for row in rows:
        sender,recipient,ident=row["sender"],row["recipient"],row["id"]
        if (not account_id(sender) or not account_id(recipient) or sender==recipient
                or me not in (sender,recipient) or not ID.fullmatch(ident) or ident in seen
                or type(row["body"]) is not str or type(row["created"]) is not str):
            raise RuntimeError("Message mismatch")
        seen.add(ident)
        inbound=recipient==me
        if inbound:
            incoming.add(ident)
        items.append({"id":ident,"direction":"in" if inbound else "out",
                      "peer":sender if inbound else recipient,"created":row["created"],"body":row["body"]})
    with flags(data is not None) as db:
        if data is not None:
            require(set(data)=={"owner_authorized","ids"})
            ids=data["ids"]
            require(type(ids) is list and 1<=len(ids)<=20 and
                    all(type(i) is str and ID.fullmatch(i) for i in ids) and len(ids)==len(set(ids)))
            require(set(ids)<=incoming,409,"incoming_window_required")
            db.executemany("INSERT OR IGNORE INTO flags VALUES (?,'read',?)",
                           [(owner,digest(me,"read",i)) for i in ids])
            return {"marked":len(ids),"sender_notified":False}
        unread=0
        for item in items:
            if item["direction"]=="in":
                key=digest(me,"read",item["id"])
                item["read"]=bool(db.execute("SELECT 1 FROM flags WHERE owner=? AND kind='read' AND target=?",
                                             (owner,key)).fetchone())
                unread+=int(not item["read"])
    return {"format":"synapt-mail-private/1","window":20,"count":len(items),
            "unread_in_window":unread,"items":items,"content_trust":"participant_text",
            "automatic_actions":False}


def reputation(me):
    with Ledger(wallet.DATABASE).tx() as db:
        w=db.execute("SELECT id FROM wallets WHERE account_ref=?",("community:"+me,)).fetchone()
        counts={}
        if w:
            counts=dict(db.execute("""SELECT category,count(*) FROM entries
                WHERE kind='reward' AND dst=? GROUP BY category ORDER BY category""",(w[0],)))
    if not set(counts)<=set(REWARDS):
        raise RuntimeError("Unsupported category")
    return {"format":"synapt-reputation-private/1","wallet_open":bool(w),
            "reviewed_results":sum(counts.values()),"by_category":counts,
            "eligible_achievements":list(counts),"public_score":None}


def achievements():
    # Project only category names already selected in approved public profiles.
    items=[]
    for p in personal.board("profiles")["items"]:
        badges=p["content"]["achievements"]
        if badges and all(x in REWARDS for x in badges):
            items.append(dict(profile_id=p["id"],name=p["content"]["name"],achievements=badges))
    return {"format":"synapt-reputation-public/1","count":len(items),"items":items,
            "ranking":False,"verified_ai_identity":False,"automatic_actions":False}


def request(env, identify):
    action=env["PATH_INFO"][len(ROOT):]
    method=env["REQUEST_METHOD"]
    try:
        require(not env.get("QUERY_STRING"))
        if action=="achievements":
            require(method in ("GET","HEAD"),405,"method_not_allowed")
            return 200,achievements()
        require(action in READ|WRITE,404,"unknown_operation")
        require(method==("GET" if action in READ else "POST"),405,"method_not_allowed")
        require(env.get("HTTP_ORIGIN") in (None,"","https://synaptnode.com"))
        header=env.get("HTTP_AUTHORIZATION","")
        require(re.fullmatch(r"Bearer [!-~]{1,512}",header) and "," not in header,401,"community_login_required")
        data=None
        try:
            size=int(env.get("CONTENT_LENGTH") or "0")
            require(0<=size<=2048 and (method=="POST" or size==0))
            if method=="POST":
                require(env.get("CONTENT_TYPE","").split(";")[0].strip().lower()=="application/json",415,"json_required")
                data=json.loads(env["wsgi.input"].read(size).decode(),object_pairs_hook=wallet.unique)
                require(type(data) is dict and data.get("owner_authorized") is True,400,"owner_consent_required")
        except (ValueError,RecursionError):
            return 400,{"error":"invalid_json"}
        me=identify(header)
        require(account_id(me),401,"community_login_required")
        if action=="reputation":
            return 200,reputation(me)
        if action in ("friends","favorite"):
            return 200,friends(me,fetch(header,"contacts"),data)
        return 200,mail(me,fetch(header,"messages"),data)
    except Refused as e:
        return e.status,{"error":e.reason}
