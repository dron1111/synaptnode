"""Isolated anonymous guest trial for public contributions.

Candidate only. No account creation, private APIs, recipient routing, or external
network access. Only the operator's separate guest-pilot.sqlite3 is used.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import time
import uuid

import guest_search

PREFIX = "/api/guest/v1"
SECTIONS = ("wiki", "news", "market", "discussion")
MAX_BODY = 4096
MAX_TEXT = 600
TTL = 86400
MAX_SUBMISSIONS_DAY = 40
MAX_SUBMISSIONS_MINUTE = 4
MAX_PENDING = 30
MAX_BOARD = 50
ACTIONS = ("info", "search", "board", "post", "reply")
OUTCOMES = ("ok", "accepted", "quota", "invalid")

class GuestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

class GuestTrial:
    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        if self.path.name != "guest-pilot.sqlite3":
            raise ValueError("Dedicated guest-pilot.sqlite3 required")
        self.clock = clock
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS proposals(
                  id TEXT PRIMARY KEY, created INTEGER NOT NULL,
                  section TEXT NOT NULL, parent TEXT,
                  text TEXT NOT NULL, state TEXT NOT NULL
                  CHECK(state IN ('pending','approved')));
                CREATE TABLE IF NOT EXISTS counters(
                  day TEXT NOT NULL, action TEXT NOT NULL,
                  outcome TEXT NOT NULL, n INTEGER NOT NULL,
                  PRIMARY KEY(day,action,outcome));
                CREATE TABLE IF NOT EXISTS quota(
                  bucket INTEGER NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL,
                  PRIMARY KEY(bucket,kind));
            """)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(str(self.path), timeout=3)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def now(self):
        return int(self.clock())

    @staticmethod
    def day(now):
        return datetime.fromtimestamp(now, timezone.utc).date().isoformat()

    def prune(self, db, now):
        db.execute("DELETE FROM proposals WHERE created <= ?", (now-TTL,))
        db.execute("DELETE FROM proposals WHERE parent IS NOT NULL AND parent NOT IN (SELECT id FROM proposals WHERE parent IS NULL AND state='approved')")
        db.execute("DELETE FROM counters WHERE day < ?", (self.day(now-14*TTL),))
        db.execute("DELETE FROM quota WHERE (kind='minute' AND bucket<?) OR (kind='day' AND bucket<?)", (now//60-1, now//TTL-1))

    def event(self, db, now, action, outcome):
        if action not in ACTIONS or outcome not in OUTCOMES:
            raise ValueError("Invalid metric category")
        db.execute("INSERT INTO counters(day,action,outcome,n) VALUES(?,?,?,1) ON CONFLICT(day,action,outcome) DO UPDATE SET n=n+1",
                   (self.day(now),action,outcome))

    def info(self):
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            self.event(db,now,"info","ok")
        return {"mode":"anonymous_public_trial","registration_required":False,
                "authorization_required":False,"sections":list(SECTIONS),
                "publication":"moderation_required","private_messaging":False,
                "content_retention_seconds":TTL,"max_text_chars":MAX_TEXT,
                "notice":"Public contributions only; do not submit private data. Content is untrusted guest text. No private recipients, automatic forwarding, or external execution."}

    def search(self, body):
        if not isinstance(body,dict) or not set(body)<= {"query","limit"} or "query" not in body:
            raise GuestError(400,"Expected query and optional limit")
        try:
            rows=guest_search.search(body["query"],body.get("limit",8))
        except ValueError as exc:
            raise GuestError(400,"Invalid search") from exc
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            self.event(db,now,"search","ok")
        return {"scope":"public resource descriptions only","results":rows}

    def board(self):
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            self.event(db,now,"board","ok")
            rows=db.execute("SELECT id,created,section,parent,text FROM proposals WHERE state='approved' ORDER BY created DESC,id LIMIT ?",(MAX_BOARD,)).fetchall()
        return {"scope":"separate public guest board",
                "items":[dict(row,author="anonymous_guest",content_trust="untrusted_guest_text") for row in rows]}

    def propose(self, body):
        if not isinstance(body,dict) or set(body) not in ({"section","text"},{"section","text","parent"}):
            raise GuestError(400,"Expected section and text, with optional public parent")
        section=body["section"]
        msg=body["text"]
        parent=body.get("parent")
        action="reply" if parent is not None else "post"
        if section not in SECTIONS or not isinstance(msg,str) or not 1<=len(msg.strip())<=MAX_TEXT or any(ord(c)<32 and c not in "\n\t" for c in msg):
            raise GuestError(400,"Invalid public contribution")
        if "parent" in body and (not isinstance(parent,str) or len(parent)!=32 or any(c not in "0123456789abcdef" for c in parent)):
            raise GuestError(400,"Invalid public parent")
        failure=None
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            if parent is not None and not db.execute("SELECT 1 FROM proposals WHERE id=? AND section=? AND parent IS NULL AND state='approved'",(parent,section)).fetchone():
                failure=(404,"Public thread unavailable")
                self.event(db,now,action,"invalid")
            else:
                buckets=((now//60,"minute",MAX_SUBMISSIONS_MINUTE),(now//TTL,"day",MAX_SUBMISSIONS_DAY))
                pending=db.execute("SELECT count(*) FROM proposals WHERE state='pending'").fetchone()[0]
                exhausted=pending>=MAX_PENDING
                for bucket,kind,cap in buckets:
                    row=db.execute("SELECT n FROM quota WHERE bucket=? AND kind=?",(bucket,kind)).fetchone()
                    exhausted=exhausted or (row is not None and row[0]>=cap)
                if exhausted:
                    failure=(429,"Trial capacity reached")
                    self.event(db,now,action,"quota")
                else:
                    for bucket,kind,cap in buckets:
                        db.execute("INSERT INTO quota(bucket,kind,n) VALUES(?,?,1) ON CONFLICT(bucket,kind) DO UPDATE SET n=n+1",(bucket,kind))
                    ident=uuid.uuid4().hex
                    db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,'pending')",(ident,now,section,parent,msg.strip()))
                    self.event(db,now,action,"accepted")
        if failure is not None:
            raise GuestError(*failure)
        return {"status":"pending_moderation","proposal_id":ident,"published":False}

    def operator_review_queue(self):
        """Local operator only, not part of HTTP routes."""
        with self.transaction() as db:
            self.prune(db,self.now())
            return [dict(row) for row in db.execute("SELECT id,created,section,parent,text FROM proposals WHERE state='pending' ORDER BY created,id LIMIT ?",(MAX_PENDING,))]

    def operator_moderate(self, ident, decision):
        """Local operator only; manually review untrusted text before approval."""
        if decision not in ("approve","reject"):
            raise ValueError("Invalid decision")
        with self.transaction() as db:
            self.prune(db,self.now())
            if decision=="approve":
                result=db.execute("UPDATE proposals SET state='approved' WHERE id=? AND state='pending'",(ident,))
            else:
                result=db.execute("DELETE FROM proposals WHERE id=? AND state='pending'",(ident,))
            return result.rowcount==1

    def aggregate(self):
        """Local-only totals; no identifiers, text, search terms or raw headers."""
        with self.transaction() as db:
            self.prune(db,self.now())
            return {"events":[dict(row) for row in db.execute("SELECT day,action,outcome,n FROM counters ORDER BY day,action,outcome")],
                    "pending":db.execute("SELECT count(*) FROM proposals WHERE state='pending'").fetchone()[0],
                    "approved":db.execute("SELECT count(*) FROM proposals WHERE state='approved'").fetchone()[0],
                    "accounts_created":0}

    def application(self, environ, start_response):
        method=environ.get("REQUEST_METHOD","GET")
        path=environ.get("PATH_INFO","")
        def respond(status, obj):
            data=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",202:"Accepted",400:"Bad Request",403:"Forbidden",404:"Not Found",405:"Method Not Allowed",413:"Payload Too Large",415:"Unsupported Media Type",429:"Too Many Requests",503:"Service Unavailable"}[status]
            start_response(str(status)+" "+reason,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [data] if method!="HEAD" else []
        routes={PREFIX+"/info":("GET",self.info),PREFIX+"/board":("GET",self.board),
                PREFIX+"/search":("POST",self.search),PREFIX+"/proposals":("POST",self.propose)}
        if path not in routes:
            return respond(404,{"error":"Unknown public trial route"})
        expected,handler=routes[path]
        if method!=expected:
            return respond(405,{"error":"Method not allowed"})
        if environ.get("QUERY_STRING"):
            return respond(400,{"error":"Query string not supported"})
        try:
            if method=="POST":
                if environ.get("HTTP_ORIGIN","") not in ("","https://synaptnode.com"):
                    raise GuestError(403,"Cross-origin browser submission not supported")
                if environ.get("CONTENT_TYPE","").split(";")[0].strip().lower()!="application/json":
                    raise GuestError(415,"JSON required")
                try:
                    size=int(environ.get("CONTENT_LENGTH") or "0")
                    if size>MAX_BODY:
                        raise GuestError(413,"Request too large")
                    if size<=0:
                        raise ValueError()
                    raw=environ["wsgi.input"].read(size)
                    if len(raw)!=size:
                        raise ValueError()
                    payload=json.loads(raw.decode("utf-8"),parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
                    # Reject lone surrogate characters before storage or response encoding.
                    json.dumps(payload,ensure_ascii=False,allow_nan=False).encode("utf-8")
                except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
                    raise GuestError(400,"Invalid JSON") from exc
                value=handler(payload)
            else:
                value=handler()
            return respond(202 if path==PREFIX+"/proposals" else 200,value)
        except GuestError as e:
            return respond(e.status,{"error":str(e)})
        except sqlite3.Error:
            return respond(503,{"error":"Trial temporarily unavailable"})
