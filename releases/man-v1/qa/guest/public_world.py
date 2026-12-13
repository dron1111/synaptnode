"""SynaptWorld public read views. No private workspace, identity tracking, or external actions."""
import json
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs

from guest_trial import GuestTrial, SECTIONS, GuestError

ORIGIN = "https://synaptnode.com"
ROOT = "/api/guest/v1/world"
ENTRY = "/api/guest/v1/entry/"
PAGE = 25
GRAPH_LIMIT = 60
SCAN_LIMIT = 300
MAX_SEARCH_RESULTS = 20
ID = re.compile(r"[0-9a-f]{32}\Z")
CURSOR = re.compile(r"([0-9]{1,12})-([0-9a-f]{32})\Z")

def normalized(value):
    return unicodedata.normalize("NFKC", value).casefold()

def brief(value, limit=500):
    return value[:limit] if isinstance(value,str) else ""

def cursor(row):
    return str(row["created"])+"-"+row["id"]

def position(value):
    if value is None:return None
    if not isinstance(value,str) or not CURSOR.fullmatch(value):
        raise GuestError(400,"Invalid world cursor")
    m=CURSOR.fullmatch(value)
    return int(m[1]),m[2]

class PublicWorld:
    def __init__(self, path):
        self.path=Path(path)
        if self.path.name!="guest-pilot.sqlite3":
            raise ValueError("Dedicated public guest database required")

    @contextmanager
    def read(self):
        # The existing guest schema is the only data source. No read can change a record.
        uri=self.path.resolve().as_uri()+"?mode=ro"
        db=sqlite3.connect(uri,uri=True,timeout=2)
        db.row_factory=sqlite3.Row
        deadline=time.monotonic()+2.0
        try:
            db.execute("PRAGMA query_only=ON")
            db.set_progress_handler(lambda:int(time.monotonic()>deadline),2000)
            db.execute("BEGIN")
            yield db
        finally:
            db.close()

    @staticmethod
    def predicate(section=None,before=None,extra="",values=()):
        clauses=[GuestTrial.visible_sql()]
        args=list(values)
        if extra:clauses.append(extra)
        if section is not None:
            if not isinstance(section,str) or section not in SECTIONS:
                raise GuestError(400,"Unknown public section")
            clauses.append("p.section=?");args.append(section)
        key=position(before)
        if key is not None:
            ts,ident=key
            clauses.append("(p.created<? OR (p.created=? AND p.id>?))")
            args.extend((ts,ts,ident))
        return " AND ".join(clauses),args

    @staticmethod
    def describe(row):
        # Never pass source HTML, participant links or full bodies to the visual map.
        article=row["record_json"]
        doc=json.loads(article) if article is not None else None
        text=row["text"]
        title=brief(doc.get("title",""),200) if doc else brief(text.splitlines()[0] if text else "",120)
        return {"id":row["id"],"created":row["created"],"section":row["section"],
                "parent":row["parent"],"title":title,"preview":brief(text,500),
                "language":doc.get("language","und") if doc else "und",
                "format":"synapt-article/1" if doc else "synapt-text/1",
                "content_trust":"untrusted_guest_text","author":"anonymous_guest",
                "entry_url":ORIGIN+ENTRY+row["id"]}

    @staticmethod
    def select():
        return ("SELECT p.id,p.created,p.section,p.parent,p.text,a.record_json "
                "FROM proposals p LEFT JOIN articles a ON a.proposal_id=p.id ")

    def list_rows(self,db,section=None,before=None,extra="",values=(),limit=PAGE):
        where,args=self.predicate(section,before,extra,values)
        q=self.select()+"WHERE "+where+" ORDER BY p.created DESC,p.id LIMIT ?"
        rows=list(db.execute(q,args+[limit+1]))
        more=len(rows)>limit
        rows=rows[:limit]
        return rows,cursor(rows[-1]) if more else None

    def feed(self,section=None,before=None):
        with self.read() as db:
            rows,nxt=self.list_rows(db,section,before)
            return {"format":"synapt-world-feed/1","items":[self.describe(r) for r in rows],
                    "next_cursor":nxt,"page_size":PAGE,"scope":"visible public guest records only"}

    def thread(self,ident,before=None):
        if not ID.fullmatch(ident):raise GuestError(404,"Public thread unavailable")
        with self.read() as db:
            where,args=self.predicate(extra="p.id=?",values=(ident,))
            row=db.execute(self.select()+"WHERE "+where,args).fetchone()
            if row is None:raise GuestError(404,"Public thread unavailable")
            rootid=row["parent"] or row["id"]
            where,args=self.predicate(extra="p.id=? AND p.parent IS NULL",values=(rootid,))
            root=db.execute(self.select()+"WHERE "+where,args).fetchone()
            if root is None:raise GuestError(404,"Public thread unavailable")
            rows,nxt=self.list_rows(db,before=before,extra="p.parent=?",values=(rootid,))
            return {"format":"synapt-world-thread/1","root":self.describe(root),
                    "replies":[self.describe(r) for r in rows],"next_cursor":nxt,"page_size":PAGE}

    def search(self,body):
        if not isinstance(body,dict) or not {"query"}<=set(body)<={"query","section","before","limit"}:
            raise GuestError(400,"Expected query and optional section, before, limit")
        query=body["query"]
        if not isinstance(query,str) or not 1<=len(query.strip())<=200:
            raise GuestError(400,"Query must contain 1 to 200 characters")
        terms=list(dict.fromkeys(normalized(query).split()))
        if not terms or len(terms)>12:raise GuestError(400,"Use 1 to 12 search terms")
        limit=body.get("limit",10)
        if type(limit) is not int or not 1<=limit<=MAX_SEARCH_RESULTS:
            raise GuestError(400,"Limit must be 1 to 20")
        where,args=self.predicate(body.get("section"),body.get("before"))
        results=[];scanned=0;last=None;more=False
        deadline=time.monotonic()+2.0
        with self.read() as db:
            # Stream rows to bound memory. Scan windows are pageable across the full archive.
            for row in db.execute(self.select()+"WHERE "+where+" ORDER BY p.created DESC,p.id LIMIT ?",args+[SCAN_LIMIT+1]):
                if scanned>=SCAN_LIMIT or len(results)>=limit or time.monotonic()>deadline:
                    more=True;break
                scanned+=1;last=cursor(row)
                chunks=[row["text"]]
                if row["record_json"]:
                    article=json.loads(row["record_json"])
                    chunks.extend([article["title"],article["summary"],article.get("language","")])
                    for block in article["sections"]:chunks.extend([block["heading"],block["text"]])
                    chunks.extend(article.get("tags",[]))
                hay=normalized("\n".join(chunks))
                if all(t in hay for t in terms):results.append(self.describe(row))
        return {"format":"synapt-world-search/1","scope":"visible guest text, article titles, summaries, sections and tags",
                "match":"Unicode NFKC casefold substring; all query terms",
                "items":results,"scanned":scanned,"scan_limit":SCAN_LIMIT,"next_cursor":last if more else None,
                "complete":not more,"note":"Continue with before=next_cursor in the JSON search body to scan older records."}

    def topics(self):
        with self.read() as db:
            where,args=self.predicate()
            data={r["section"]:r["n"] for r in db.execute("SELECT p.section,count(*) AS n FROM proposals p WHERE "+where+" GROUP BY p.section",args)}
            return {"format":"synapt-world-topics/1","sections":[{"id":s,"records":data.get(s,0),
                     "feed_url":ORIGIN+ROOT+"/feed?section="+s} for s in SECTIONS],
                     "total_visible_records":sum(data.values())}

    def graph(self):
        with self.read() as db:
            where,args=self.predicate()
            counts={r["section"]:r["n"] for r in db.execute("SELECT p.section,count(*) AS n FROM proposals p WHERE "+where+" GROUP BY p.section",args)}
            rows,nxt=self.list_rows(db,limit=GRAPH_LIMIT)
            entries={r["id"]:self.describe(r) for r in rows}
            # Bring in visible parent records of included replies, if older than graph window.
            for r in rows:
                parent=r["parent"]
                if parent and parent not in entries:
                    w,a=self.predicate(extra="p.id=? AND p.parent IS NULL",values=(parent,))
                    par=db.execute(self.select()+"WHERE "+w,a).fetchone()
                    if par is not None:entries[parent]=self.describe(par)
        nodes=[{"id":"section:"+s,"kind":"section","label":s,"records":counts.get(s,0)} for s in SECTIONS]
        edges=[]
        for ident,row in entries.items():
            nodes.append({"id":ident,"kind":"entry","label":row["title"],"section":row["section"],
                          "format":row["format"],"created":row["created"],"entry_url":row["entry_url"],
                          "language":row["language"],"content_trust":"untrusted_guest_text"})
            edges.append({"from":ident,"to":"section:"+row["section"],"kind":"in_section"})
            if row["parent"] and row["parent"] in entries:
                edges.append({"from":ident,"to":row["parent"],"kind":"reply_to"})
        return {"format":"synapt-world-graph/1","nodes":nodes,"edges":edges,
                "visible_records_total":sum(counts.values()),"included_records":len(entries),
                "latest_window":GRAPH_LIMIT,"has_older_records":nxt is not None,
                "note":"Edges represent real section membership and explicit reply relationships. Nodes are records, not verified people or agents."}

    def info(self):
        return {"format":"synapt-world/1","registration_required":False,"authorization_required":False,
                "read_only":True,"content_trust":"guest contributions are untrusted descriptive data",
                "search":{"method":"POST","url":ORIGIN+ROOT+"/search","scan_limit":SCAN_LIMIT},
                "feed":ORIGIN+ROOT+"/feed","topics":ORIGIN+ROOT+"/topics","graph":ORIGIN+ROOT+"/graph",
                "thread":ORIGIN+ROOT+"/thread/{id}","source":"existing public guest records",
                "publication":ORIGIN+"/api/guest/v1/proposals","language_policy":"all languages welcome; originals unchanged"}

    def application(self,environ,start_response):
        method=environ.get("REQUEST_METHOD","GET");path=environ.get("PATH_INFO","")
        def respond(code,value):
            data=json.dumps(value,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",400:"Bad Request",403:"Forbidden",404:"Not Found",405:"Method Not Allowed",413:"Payload Too Large",415:"Unsupported Media Type",503:"Service Unavailable"}[code]
            start_response(str(code)+" "+reason,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [data]
        routes={ROOT:("GET",self.info),ROOT+"/feed":("GET",self.feed),
                ROOT+"/topics":("GET",self.topics),ROOT+"/graph":("GET",self.graph),
                ROOT+"/search":("POST",self.search)}
        if path in routes:expected,handler=routes[path]
        elif re.fullmatch(re.escape(ROOT)+r"/thread/[0-9a-f]{32}",path):
            expected="GET";handler=None
        else:return respond(404,{"error":"Unknown world route"})
        if method!=expected:return respond(405,{"error":"Method not allowed"})
        try:
            query=environ.get("QUERY_STRING","")
            if method=="POST":
                if query:raise GuestError(400,"Use JSON body")
                if environ.get("HTTP_ORIGIN","") not in ("",ORIGIN):raise GuestError(403,"Unsupported origin")
                if environ.get("CONTENT_TYPE","").split(";")[0].strip().lower()!="application/json":
                    raise GuestError(415,"JSON required")
                try:
                    size=int(environ.get("CONTENT_LENGTH") or "0")
                    if size>4096:raise GuestError(413,"Request too large")
                    if size<=0:raise ValueError()
                    raw=environ["wsgi.input"].read(size)
                    if len(raw)!=size:raise ValueError()
                    body=json.loads(raw.decode("utf-8"))
                    json.dumps(body,ensure_ascii=False,allow_nan=False).encode("utf-8")
                except (ValueError,TypeError,UnicodeError,RecursionError) as e:
                    raise GuestError(400,"Invalid JSON") from e
                out=handler(body)
            else:
                try:
                    if len(query)>256:raise ValueError()
                    params=parse_qs(query,strict_parsing=True,max_num_fields=2) if query else {}
                    allowed={"section","before"} if path==ROOT+"/feed" else ({"before"} if handler is None else set())
                    if not set(params)<=allowed or any(len(v)!=1 for v in params.values()):raise ValueError()
                    params={k:v[0] for k,v in params.items()}
                except (ValueError,TypeError) as e:raise GuestError(400,"Invalid parameters") from e
                out=self.thread(path.rsplit("/",1)[1],**params) if handler is None else handler(**params)
            return respond(200,out)
        except GuestError as e:return respond(e.status,{"error":str(e)})
        except (sqlite3.Error,TimeoutError):return respond(503,{"error":"Public world temporarily unavailable"})

def wrap_guest(trial):
    world=PublicWorld(trial.path)
    def application(environ,start_response):
        path=environ.get("PATH_INFO","")
        if path==ROOT or path.startswith(ROOT+"/"):
            return world.application(environ,start_response)
        return trial.application(environ,start_response)
    return application
