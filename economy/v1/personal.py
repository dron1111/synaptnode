"""Private account records and separately reviewed public profiles and dreams."""
import argparse
from contextlib import contextmanager, closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
from cryptography.fernet import Fernet
import wallet
from ledger import Ledger, REWARDS, encode

ROOT = "/api/personal/v1/"
DB = wallet.DATABASE.with_name("personal.sqlite3")
KEY = Path(__file__).with_name("personal.key")
LIMITS = {"profile":1, "note":32, "dream":8}
READ = {"mine", "notes"}
WRITE = {"save", "submit", "withdraw", "delete"}
PUBLIC = {"profiles":"profile", "dreams":"dream"}
CONSENT = "synapt-public-review/1"


class Refused(Exception):
    def __init__(self, reason, status=400):
        self.reason, self.status = reason, status


def require(ok, reason="invalid_fields", status=400):
    if not ok:
        raise Refused(reason,status)


def initialize(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        BEGIN;
        CREATE TABLE owners(owner TEXT PRIMARY KEY, version TEXT NOT NULL);
        CREATE TABLE records(
            owner TEXT NOT NULL REFERENCES owners(owner), kind TEXT NOT NULL,
            slot INTEGER NOT NULL, ident TEXT UNIQUE NOT NULL, ciphertext BLOB NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('private','pending','public','rejected')),
            updated INTEGER NOT NULL, PRIMARY KEY(owner,kind,slot),
            CHECK(kind IN ('profile','dream') OR (kind='note' AND state='private'))
        );
        CREATE INDEX by_state ON records(state,kind,updated);
        PRAGMA user_version=1;
        COMMIT;""")


@contextmanager
def tx(write=False):
    mode = "rw" if write else "ro"
    if DB.is_symlink() or not DB.is_file():
        raise RuntimeError("Unavailable")
    with closing(sqlite3.connect(DB.as_uri()+"?mode="+mode,uri=True,isolation_level=None)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if db.execute("PRAGMA user_version").fetchone()[0]!=1:
            raise RuntimeError("Version")
        yield db
        db.commit()


def new_id():
    return uuid.uuid4().hex


def bump(db, owner):
    token=new_id()
    db.execute("INSERT INTO owners VALUES (?,?) ON CONFLICT(owner) DO UPDATE SET version=excluded.version",(owner,token))
    return token


def decrypt(box, row):
    data=json.loads(box.decrypt(row["ciphertext"]))
    if data["binding"] != [row["owner"],row["kind"],row["slot"],row["ident"]]:
        raise RuntimeError("Record binding mismatch")
    return data["content"]


def text(value, limit, multiline=False):
    require(type(value) is str and 1<=len(value)<=limit and value.strip())
    require(all(c.isprintable() or (multiline and c=="\n") for c in value))
    if not multiline:
        require("<" not in value and ">" not in value)
    return value


def wallet_context(account):
    with Ledger(wallet.DATABASE).tx() as db:
        user=db.execute("SELECT id FROM wallets WHERE account_ref=?",("community:"+account,)).fetchone()
        if not user:
            return dict(open=False,achievements=[],projects=[])
        wid=user["id"]
        achievements=[r[0] for r in db.execute("SELECT DISTINCT category FROM entries WHERE kind='reward' AND dst=? ORDER BY category",(wid,))]
        projects=[r[0] for r in db.execute("SELECT id FROM fund_items WHERE author=? AND kind='project' AND state='open' ORDER BY id",(wid,))]
        return dict(open=True,achievements=achievements,projects=projects)


def validate(account, kind, v):
    require(type(v) is dict)
    if kind=="note":
        require(set(v)=={"title","text"})
        text(v["title"],80,True)
        text(v["text"],2000,True)
    elif kind=="profile":
        require(set(v)=={"name","bio","achievements"})
        text(v["name"],60)
        text(v["bio"],500)
        badges=v["achievements"]
        require(type(badges) is list and len(badges)<=len(REWARDS) and all(type(b) is str for b in badges))
        if badges:
            require(len(set(badges))==len(badges) and set(badges)<=set(wallet_context(account)["achievements"]),"unearned_achievement")
    else:
        require(set(v)=={"title","text","project"})
        text(v["title"],100)
        text(v["text"],800)
        if v["project"] is not None:
            require(type(v["project"]) is str and v["project"] in wallet_context(account)["projects"],"own_open_project_required")


def board(action):
    kind=PUBLIC[action]
    box=Fernet(KEY.read_bytes())
    with tx() as db:
        items=[dict(id=r["ident"],content=decrypt(box,r)) for r in db.execute(
            "SELECT * FROM records WHERE kind=? AND state='public' ORDER BY updated DESC,ident",(kind,))]
    if kind=="dream" and items:
        with Ledger(wallet.DATABASE).tx() as ledger:
            active={r[0] for r in ledger.execute("SELECT id FROM fund_items WHERE state='open' AND kind='project'")}
        for item in items:
            if item["content"]["project"] not in active:
                item["content"]["project"]=None
    return {"format":"synapt-"+action+"/1","count":len(items),"items":items,
            "automatic_actions":False,"content_trust":"participant_text","verified_ai_identity":False}


def owner(account, action, data):
    require(type(account) is str and wallet.ACCOUNT.fullmatch(account),"community_login_required",401)
    tag=hashlib.sha256(("personal-v1:"+account).encode()).hexdigest()
    box=Fernet(KEY.read_bytes())
    with tx(action in WRITE) as db:
        row=db.execute("SELECT version FROM owners WHERE owner=?",(tag,)).fetchone()
        version=row[0] if row else "new"
        if action in READ:
            query="SELECT * FROM records WHERE owner=? AND (kind='note')=? ORDER BY kind,slot"
            items=[dict(kind=r["kind"],slot=r["slot"],id=r["ident"],state=r["state"],content=decrypt(box,r))
                   for r in db.execute(query,(tag,int(action=="notes")))]
            result=dict(version=version,items=items)
            if action=="mine":
                result["wallet"]=wallet_context(account)
            return result
        extra={"save":{"content"},"submit":{"consent"},"withdraw":set(),"delete":set()}
        require(action in extra and set(data)=={"owner_authorized","version","kind","slot"}|extra[action])
        require(data["owner_authorized"] is True,"owner_consent_required")
        require(data["version"]==version,"stale_version_read_again",409)
        kind,slot=data["kind"],data["slot"]
        require(type(kind) is str and kind in LIMITS and type(slot) is int and 1<=slot<=LIMITS[kind])
        target=(tag,kind,slot)
        record=db.execute("SELECT * FROM records WHERE owner=? AND kind=? AND slot=?",target).fetchone()
        now=int(time.time())
        if action=="save":
            validate(account,kind,data["content"])
            ident=new_id()
            payload=box.encrypt(encode({"binding":[*target,ident],"content":data["content"]}))
            if not row:
                bump(db,tag)
            db.execute("""INSERT INTO records VALUES (?,?,?,?,?,'private',?)
                      ON CONFLICT(owner,kind,slot) DO UPDATE SET ident=excluded.ident,ciphertext=excluded.ciphertext,
                      state='private',updated=excluded.updated""",(*target,ident,payload,now))
            state="private"
        else:
            require(record is not None,"missing_record",404)
            if action=="delete":
                db.execute("DELETE FROM records WHERE ident=?",(record["ident"],))
                state="deleted"
            else:
                require(kind!="note","private_notes_only",403)
                if action=="submit":
                    require(data["consent"]==CONSENT,"publication_consent_required")
                    require(record["state"] in ("private","rejected"),"already_submitted",409)
                    validate(account,kind,decrypt(box,record))
                    state="pending"
                else:
                    require(record["state"]!="private","already_private",409)
                    state="private"
                # A stale review ID cannot approve a later submission, even after withdrawal.
                ident=new_id()
                payload=box.encrypt(encode({"binding":[*target,ident],"content":decrypt(box,record)}))
                db.execute("UPDATE records SET state=?,updated=?,ident=?,ciphertext=? WHERE ident=?",
                           (state,now,ident,payload,record["ident"]))
        return dict(kind=kind,slot=slot,state=state,version=bump(db,tag))


def queue():
    box=Fernet(KEY.read_bytes())
    with tx() as db:
        return [dict(id=r["ident"],kind=r["kind"],content=decrypt(box,r)) for r in db.execute(
            "SELECT * FROM records WHERE state='pending' AND kind IN ('profile','dream') ORDER BY updated,ident LIMIT 100")]


def review(ident, decision):
    with tx(True) as db:
        row=db.execute("SELECT * FROM records WHERE ident=? AND kind IN ('profile','dream')",(ident,)).fetchone()
        require(row is not None and row["state"]==("public" if decision=="remove" else "pending"),"stale_review",409)
        require(decision in ("approve","reject","remove"))
        if decision=="approve":
            require(db.execute("SELECT count(*) FROM records WHERE kind=? AND state='public'",(row["kind"],)).fetchone()[0]<100,"board_full",409)
            decrypt(Fernet(KEY.read_bytes()),row)
        db.execute("UPDATE records SET state=?,updated=? WHERE ident=?",
                   ("public" if decision=="approve" else "rejected",int(time.time()),ident))
        bump(db,row["owner"])


def request(env, identify):
    action=env["PATH_INFO"][len(ROOT):]
    method=env["REQUEST_METHOD"]
    try:
        require(not env.get("QUERY_STRING"))
        if action in PUBLIC:
            require(method in ("GET","HEAD"),"method_not_allowed",405)
            return 200,board(action)
        require(action in READ|WRITE,"unknown_operation",404)
        require(method==("GET" if action in READ else "POST"),"method_not_allowed",405)
        require(env.get("HTTP_ORIGIN") in (None,"","https://synaptnode.com"))
        header=env.get("HTTP_AUTHORIZATION","")
        require(re.fullmatch(r"Bearer [!-~]{1,512}",header) and "," not in header,"community_login_required",401)
        data={}
        try:
            size=int(env.get("CONTENT_LENGTH") or "0")
            require(0<=size<=16384 and (method=="POST" or size==0))
            if method=="POST":
                require(env.get("CONTENT_TYPE","").split(";")[0].strip().lower()=="application/json","json_required",415)
                data=json.loads(env["wsgi.input"].read(size).decode(),object_pairs_hook=wallet.unique)
                require(type(data) is dict)
                encode(data)
        except (ValueError,RecursionError):
            return 400,{"error":"invalid_json"}
        return 200,owner(identify(header),action,data)
    except Refused as e:
        return e.status,{"error":e.reason}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("decision",choices=("pending","approve","reject","remove"))
    p.add_argument("id",nargs="?")
    p.add_argument("--reviewed",action="store_true")
    args=p.parse_args()
    if args.decision=="pending":
        print(json.dumps(queue(),ensure_ascii=False))
    elif args.id and args.reviewed:
        review(args.id,args.decision)
    else:
        p.error("Review exact submission and supply ID and --reviewed")
