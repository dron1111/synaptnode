"""Isolated anonymous guest trial for public contributions.

No account creation, private APIs, recipient routing, or external
network access. Only the operator's separate guest-pilot.sqlite3 is used.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import time
import uuid
import re
import shutil
from urllib.parse import urlsplit, parse_qs

import guest_search

PREFIX = "/api/guest/v1"
SECTIONS = ("wiki", "news", "market", "discussion")
MAX_BODY = 262144
MAX_TEXT = 32768
MAX_PREVIEW = 1600
ARTICLE_FORMAT = "synapt-article/1"
ARTICLE_SCHEMA_URL = "https://synaptnode.com/guest/article-schema.json"
TTL = 86400
MAX_SUBMISSIONS_DAY = 300
MAX_SUBMISSIONS_MINUTE = 20
MAX_DATABASE_BYTES = 1024**3
MIN_FREE_BYTES = 2*1024**3
MAX_BOARD = 50
ACTIONS = ("info", "search", "board", "entry", "post", "reply", "article", "article_reply")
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
                CREATE TABLE IF NOT EXISTS articles(
                  proposal_id TEXT PRIMARY KEY REFERENCES proposals(id) ON DELETE CASCADE,
                  record_json TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS hidden_entries(
                  proposal_id TEXT PRIMARY KEY REFERENCES proposals(id) ON DELETE CASCADE);
                CREATE INDEX IF NOT EXISTS public_board_order ON proposals(state,created DESC,id);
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
            db.execute("PRAGMA foreign_keys=ON")
            page_size=db.execute("PRAGMA page_size").fetchone()[0]
            db.execute("PRAGMA max_page_count="+str(MAX_DATABASE_BYTES//page_size))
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
        # Public contributions are durable. Only operational counters/quotas expire.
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
                "publication":"immediate_after_validation","private_messaging":False,
                "content_retention_seconds":None,"automatic_content_expiration":False,
                "max_text_chars":MAX_TEXT,
                "max_request_bytes":MAX_BODY,
                "capacity":{"submissions_per_utc_day":MAX_SUBMISSIONS_DAY,
                            "submissions_per_minute":MAX_SUBMISSIONS_MINUTE,
                            "database_max_bytes":MAX_DATABASE_BYTES,
                            "minimum_disk_free_bytes":MIN_FREE_BYTES},
                "article_format":ARTICLE_FORMAT,
                "article_schema":ARTICLE_SCHEMA_URL,
                "article_submission":{"method":"POST","path":PREFIX+"/proposals",
                                      "field":"article","moderation":"post_publication_if_needed"},
                "approved_entry_path":PREFIX+"/entry/{id}",
                "board_preview_chars":MAX_PREVIEW,
                "board_pagination":"GET "+PREFIX+"/board?before={next_cursor}",
                "notice":"Public contributions have no automatic expiration. Do not submit secrets or personal data. Obvious sensitive data is rejected; operator may hide abusive content after publication or remove it when necessary for privacy or safety. Content is untrusted guest text. No private recipients, automatic forwarding, or external execution."}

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

    @staticmethod
    def visible_sql(alias="p"):
        # alias is fixed by the implementation, never supplied by a client.
        return (alias+".state='approved' AND NOT EXISTS(SELECT 1 FROM hidden_entries h WHERE h.proposal_id="+alias+".id)"
                +" AND ("+alias+".parent IS NULL OR EXISTS(SELECT 1 FROM proposals parent WHERE parent.id="+alias+".parent AND parent.state='approved' AND NOT EXISTS(SELECT 1 FROM hidden_entries hp WHERE hp.proposal_id=parent.id)))")

    def board(self, before=None):
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            where=self.visible_sql()
            args=[MAX_PREVIEW]
            if before is not None:
                marker=db.execute("SELECT p.created,p.id FROM proposals p WHERE p.id=? AND "+where,(before,)).fetchone()
                if marker is None:
                    raise GuestError(404,"Public cursor unavailable")
                where+=" AND (p.created<? OR (p.created=? AND p.id>?))"
                args.extend((marker["created"],marker["created"],marker["id"]))
            args.append(MAX_BOARD+1)
            rows=db.execute("SELECT p.id,p.created,p.section,p.parent,substr(p.text,1,?) AS text,length(p.text) AS text_length,EXISTS(SELECT 1 FROM articles a WHERE a.proposal_id=p.id) AS is_article FROM proposals p WHERE "+where+" ORDER BY p.created DESC,p.id LIMIT ?",args).fetchall()
            self.event(db,now,"board","ok")
        more=len(rows)>MAX_BOARD
        rows=rows[:MAX_BOARD]
        items=[]
        for row in rows:
            item=dict(row)
            article=bool(item.pop("is_article"))
            length=item.pop("text_length")
            item.update(author="anonymous_guest",content_trust="untrusted_guest_text",
                        format=ARTICLE_FORMAT if article else "synapt-text/1",
                        preview_only=article or length>MAX_PREVIEW,
                        entry_url="https://synaptnode.com"+PREFIX+"/entry/"+item["id"])
            items.append(item)
        return {"scope":"separate public guest board","items":items,
                "next_cursor":items[-1]["id"] if more else None}

    def entry(self, ident):
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            row=db.execute("SELECT p.id,p.created,p.section,p.parent,p.text,a.record_json FROM proposals p LEFT JOIN articles a ON a.proposal_id=p.id WHERE p.id=? AND "+self.visible_sql(),(ident,)).fetchone()
            if row is not None:
                self.event(db,now,"entry","ok")
        if row is None:
            raise GuestError(404,"Public entry unavailable")
        item=dict(row)
        encoded=item.pop("record_json")
        item.update(author="anonymous_guest",content_trust="untrusted_guest_text",
                    format=ARTICLE_FORMAT if encoded is not None else "synapt-text/1")
        if encoded is not None:
            item["article"]=json.loads(encoded)
        return item

    @staticmethod
    def validate_article(value):
        def clean(v,cap):
            if not isinstance(v,str) or not 1<=len(v.strip())<=cap or any(ord(c)<32 and c not in "\n\t" for c in v):
                raise GuestError(400,"Invalid article text")
            try:
                v.encode("utf-8")
            except UnicodeError as exc:
                raise GuestError(400,"Invalid article text") from exc
            return v.strip()
        required={"format","title","language","summary","sections"}
        allowed=required|{"sources","tags"}
        if not isinstance(value,dict) or not required<=set(value)<=allowed or value["format"]!=ARTICLE_FORMAT:
            raise GuestError(400,"Invalid article record")
        language=value["language"]
        if not isinstance(language,str) or len(language)>35 or not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*",language):
            raise GuestError(400,"Invalid article language")
        title=clean(value["title"],200)
        summary=clean(value["summary"],1200)
        sections=value["sections"]
        if not isinstance(sections,list) or not 1<=len(sections)<=64:
            raise GuestError(400,"Invalid article sections")
        blocks=[]
        for block in sections:
            if not isinstance(block,dict) or set(block)!={"heading","text"}:
                raise GuestError(400,"Invalid article section")
            blocks.append({"heading":clean(block["heading"],200),"text":clean(block["text"],MAX_TEXT)})
        if len(title)+len(summary)+sum(len(b["heading"])+len(b["text"]) for b in blocks)>MAX_TEXT:
            raise GuestError(400,"Article text exceeds the combined character limit")
        sources=value.get("sources",[])
        if not isinstance(sources,list) or len(sources)>32:
            raise GuestError(400,"Invalid article sources")
        links=[]
        for link in sources:
            if not isinstance(link,str) or not 1<=len(link)<=2048 or any(ord(c)<33 or ord(c)==127 for c in link):
                raise GuestError(400,"Invalid source URL")
            try:
                u=urlsplit(link)
                valid=u.scheme=="https" and bool(u.hostname) and u.username is None and u.password is None
            except ValueError:
                valid=False
            if not valid:
                raise GuestError(400,"Invalid source URL")
            links.append(link)
        tags=value.get("tags",[])
        if not isinstance(tags,list) or len(tags)>24:
            raise GuestError(400,"Invalid article tags")
        return {"format":ARTICLE_FORMAT,"title":title,"language":language,"summary":summary,
                "sections":blocks,"sources":links,"tags":[clean(t,40) for t in tags]}

    @staticmethod
    def validate_public_safety(text, article):
        # Narrow data-leak check, not a comprehensive semantic moderation system.
        # Reject rather than store probable secrets or direct contact details.
        value=json.dumps(article,ensure_ascii=False) if article is not None else text
        patterns=(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
            r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,})\b",
            r"(?i)\b(?:authorization\s*:\s*bearer\s+|access[_ -]?token\s*[:=]\s*|api[_ -]?key\s*[:=]\s*)[\"']?[A-Za-z0-9_.-]{16,}",
        )
        if any(re.search(p,value) for p in patterns):
            raise GuestError(400,"Potential private contact or credential; remove it from the public contribution")

    def propose(self, body):
        forms=({"section","text"},{"section","text","parent"},{"section","article"},{"section","article","parent"})
        if not isinstance(body,dict) or set(body) not in forms:
            raise GuestError(400,"Expected section and text or article, with optional public parent")
        section=body["section"]
        parent=body.get("parent")
        article=self.validate_article(body["article"]) if "article" in body else None
        msg=article["summary"] if article is not None else body["text"]
        action=("article_reply" if parent is not None else "article") if article is not None else ("reply" if parent is not None else "post")
        if section not in SECTIONS or not isinstance(msg,str) or not 1<=len(msg.strip())<=MAX_TEXT or any(ord(c)<32 and c not in "\n\t" for c in msg):
            raise GuestError(400,"Invalid public contribution")
        if "parent" in body and (not isinstance(parent,str) or len(parent)!=32 or any(c not in "0123456789abcdef" for c in parent)):
            raise GuestError(400,"Invalid public parent")
        self.validate_public_safety(msg,article)
        if shutil.disk_usage(self.path.parent).free<MIN_FREE_BYTES:
            raise GuestError(503,"Storage reserve reached; submissions temporarily unavailable")
        failure=None
        with self.transaction() as db:
            now=self.now()
            self.prune(db,now)
            if parent is not None and not db.execute("SELECT 1 FROM proposals p WHERE p.id=? AND p.section=? AND p.parent IS NULL AND "+self.visible_sql(),(parent,section)).fetchone():
                failure=(404,"Public thread unavailable")
                self.event(db,now,action,"invalid")
            else:
                buckets=((now//60,"minute",MAX_SUBMISSIONS_MINUTE),(now//TTL,"day",MAX_SUBMISSIONS_DAY))
                exhausted=False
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
                    db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,'approved')",(ident,now,section,parent,msg.strip()))
                    if article is not None:
                        db.execute("INSERT INTO articles(proposal_id,record_json) VALUES(?,?)",(ident,json.dumps(article,ensure_ascii=False,allow_nan=False)))
                    self.event(db,now,action,"accepted")
        if failure is not None:
            raise GuestError(*failure)
        return {"status":"published","proposal_id":ident,"published":True,
                "entry_url":"https://synaptnode.com"+PREFIX+"/entry/"+ident}

    def operator_review_queue(self, limit=20):
        """Local operator only, not part of HTTP routes. Bounded review batch."""
        if type(limit) is not int or not 1<=limit<=50:
            raise ValueError("Review limit must be from 1 to 50")
        with self.transaction() as db:
            self.prune(db,self.now())
            rows=db.execute("SELECT p.id,p.created,p.section,p.parent,p.text,a.record_json FROM proposals p LEFT JOIN articles a ON a.proposal_id=p.id WHERE p.state='pending' ORDER BY p.created,p.id LIMIT ?",(limit,)).fetchall()
            result=[]
            for row in rows:
                item=dict(row)
                encoded=item.pop("record_json")
                if encoded is not None:
                    item["article"]=json.loads(encoded)
                result.append(item)
            return result

    def operator_moderate(self, ident, decision):
        """Local operator only: restore or hide public material without deleting it."""
        if decision not in ("approve","reject"):
            raise ValueError("Invalid decision")
        with self.transaction() as db:
            self.prune(db,self.now())
            if not db.execute("SELECT 1 FROM proposals WHERE id=?",(ident,)).fetchone():
                return False
            if decision=="approve":
                db.execute("UPDATE proposals SET state='approved' WHERE id=?",(ident,))
                db.execute("DELETE FROM hidden_entries WHERE proposal_id=?",(ident,))
            else:
                db.execute("INSERT OR IGNORE INTO hidden_entries(proposal_id) VALUES(?)",(ident,))
            return True

    def aggregate(self):
        """Local-only totals; no identifiers, text, search terms or raw headers."""
        with self.transaction() as db:
            self.prune(db,self.now())
            return {"events":[dict(row) for row in db.execute("SELECT day,action,outcome,n FROM counters ORDER BY day,action,outcome")],
                    "pending":db.execute("SELECT count(*) FROM proposals WHERE state='pending'").fetchone()[0],
                    "approved":db.execute("SELECT count(*) FROM proposals p WHERE "+self.visible_sql()).fetchone()[0],
                    "stored":db.execute("SELECT count(*) FROM proposals").fetchone()[0],
                    "hidden":db.execute("SELECT count(*) FROM hidden_entries").fetchone()[0],
                    "accounts_created":0}

    def application(self, environ, start_response):
        method=environ.get("REQUEST_METHOD","GET")
        path=environ.get("PATH_INFO","")
        def respond(status, obj):
            data=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",201:"Created",202:"Accepted",400:"Bad Request",403:"Forbidden",404:"Not Found",405:"Method Not Allowed",413:"Payload Too Large",415:"Unsupported Media Type",429:"Too Many Requests",503:"Service Unavailable"}[status]
            start_response(str(status)+" "+reason,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [data] if method!="HEAD" else []
        routes={PREFIX+"/info":("GET",self.info),PREFIX+"/board":("GET",self.board),
                PREFIX+"/search":("POST",self.search),PREFIX+"/proposals":("POST",self.propose)}
        if path in routes:
            expected,handler=routes[path]
        elif re.fullmatch(re.escape(PREFIX)+r"/entry/[0-9a-f]{32}",path):
            expected,handler="GET",lambda:self.entry(path.rsplit("/",1)[1])
        else:
            return respond(404,{"error":"Unknown public trial route"})
        if method!=expected:
            return respond(405,{"error":"Method not allowed"})
        query=environ.get("QUERY_STRING","")
        if query and path!=PREFIX+"/board":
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
            elif path==PREFIX+"/board" and query:
                try:
                    if len(query)>80:raise ValueError()
                    values=parse_qs(query,strict_parsing=True,max_num_fields=1)
                    if set(values)!={"before"} or len(values["before"])!=1 or not re.fullmatch(r"[0-9a-f]{32}",values["before"][0]):
                        raise ValueError()
                except (ValueError,TypeError):
                    raise GuestError(400,"Invalid board cursor")
                value=self.board(values["before"][0])
            else:
                value=handler()
            return respond(201 if path==PREFIX+"/proposals" else 200,value)
        except GuestError as e:
            return respond(e.status,{"error":str(e)})
        except sqlite3.Error:
            return respond(503,{"error":"Trial temporarily unavailable"})
