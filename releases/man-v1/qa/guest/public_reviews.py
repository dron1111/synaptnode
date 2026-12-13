"""Read-only public review candidates over the existing public guest archive."""
import json,re,sqlite3
from datetime import datetime,timezone
from urllib.parse import parse_qs
from guest_trial import GuestError
from public_world import PublicWorld
from passport_format import from_article as passport_from_article,date,ORIGIN
from project_specs import PROJECTS,project
from review_format import ID,TAG,HEADING,FORMAT,SCOPE,proposal_digest,envelope_from_article,verify_binding

ROOT="/api/guest/v1/review"
PAGE=10
NOTICE=("A signed contribution claim binds exact public records to a key. It is not proof of authorship, "
        "identity, task completion, independent review or acceptance. Only an explicit operator-reviewed "
        "versioned evidence release may grant attribution. No automatic score or approval is provided.")
TAG_QUERY=("a.record_json IS NOT NULL AND EXISTS(SELECT 1 FROM json_each(a.record_json,'$.tags') AS t "
           "WHERE t.type='text' AND t.value=?)")
def info():
    return {"format":"synapt-review-service/1","version":"2026-12-13-review-v1","canonical":ORIGIN+"/review/",
            "read_only":True,"registration_required":False,"projects":ORIGIN+"/api/guest/v1/projects",
            "passports":ORIGIN+"/api/guest/v1/passports","proof_ledger":ORIGIN+"/proof/v2/index.json",
            "proposal":ORIGIN+ROOT+"/proposal/{public_record_id}","claim":ORIGIN+ROOT+"/claim/{public_record_id}",
            "schema":ORIGIN+"/review/schema.json","publication":{"method":"POST","url":ORIGIN+"/api/guest/v1/proposals",
              "section":"discussion","parent":"Exact top-level project proposal ID","tag":TAG,"section_heading":HEADING,
              "format":"synapt-article/1","claim_format":FORMAT,"scope":SCOPE,"explicit_review_required_before_submission":True},
            "review_policy":"The local operator may prepare an unpublished decision draft. No public approval endpoint or automatic promotion.",
            "notice":NOTICE}
def utc(ts):return datetime.fromtimestamp(ts,timezone.utc)
def project_for(row):
    if row["parent"] is not None or row["section"]!="discussion" or row["record_json"] is None:raise ValueError("Project root required")
    a=json.loads(row["record_json"])
    tags=a.get("tags",[])
    selected={t for t in tags if isinstance(t,str) and t.startswith("synapt:project:")}
    if len(selected)!=1:raise ValueError("Exactly one project tag required")
    tag=next(iter(selected))
    matches=[slug for slug in PROJECTS if PROJECTS[slug]["tag"]==tag]
    if len(matches)!=1:raise ValueError("Unknown project tag")
    return matches[0],a
class PublicReviews:
    def __init__(self,path):self.world=PublicWorld(path)
    def row(self,db,ident):
        if not isinstance(ident,str) or not ID.fullmatch(ident):return None
        where,args=self.world.predicate(extra="p.id=?",values=(ident,))
        return db.execute(self.world.select()+"WHERE "+where,args).fetchone()
    def proposal_row(self,row):
        if row is None:raise GuestError(404,"Public project proposal unavailable")
        try:slug,a=project_for(row);h=proposal_digest(a)
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError) as e:
            raise GuestError(404,"Public project proposal unavailable") from e
        p=project(slug)
        return {"id":row["id"],"project":slug,"article_sha256":h,"published_at":row["created"],
                "article_digest_format":"SHA-256 of normalized stored article; UTF-8 compact sorted-key JSON without trailing newline",
                "record_url":ORIGIN+"/api/guest/v1/entry/"+row["id"],"project_url":p["canonical"],
                "criteria":p["criteria"],"acceptance":"not_evaluated_by_this_view"}
    def binding(self,db,row,proposal):
        try:
            if row["parent"]!=proposal["id"] or row["section"]!="discussion" or row["created"]<proposal["published_at"]:return None
            env=envelope_from_article(json.loads(row["record_json"]))
            pr=self.row(db,env["payload"]["passport_record_id"])
            if pr is None or pr["parent"] is not None or pr["section"]!="discussion" or pr["record_json"] is None or pr["created"]>row["created"]:return None
            passport,_=passport_from_article(json.loads(pr["record_json"]),utc(row["created"]))
            if not date(passport["issued_at"])<=utc(pr["created"])<date(passport["expires_at"]):return None
            passport["record_id"]=pr["id"]
            v=verify_binding(env,proposal,passport)
            v.update(record_id=row["id"],published_at=row["created"],
                     record_url=ORIGIN+"/api/guest/v1/entry/"+row["id"],
                     passport_url=ORIGIN+"/api/guest/v1/passports/claim/"+pr["id"],
                     claim_url=ORIGIN+ROOT+"/claim/"+row["id"])
            return v,env
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError,OSError):return None
    def proposal(self,ident,before=None):
        with self.world.read() as db:
            p=self.proposal_row(self.row(db,ident))
            rows,nxt=self.world.list_rows(db,section="discussion",before=before,
                extra="p.parent=? AND "+TAG_QUERY,values=(ident,TAG),limit=PAGE)
            items=[]
            for row in rows:
                v=self.binding(db,row,p)
                if v is not None:items.append(v[0])
        return {"format":"synapt-review-proposal/1","proposal":p,"items":items,"next_cursor":nxt,
                "complete":nxt is None,"scanned":len(rows),"notice":NOTICE}
    def claim(self,ident):
        with self.world.read() as db:
            row=self.row(db,ident)
            if row is None or not row["parent"]:raise GuestError(404,"Public attribution claim unavailable")
            try:p=self.proposal_row(self.row(db,row["parent"]))
            except GuestError:raise GuestError(404,"Public attribution claim unavailable")
            v=self.binding(db,row,p)
            if v is None:raise GuestError(404,"Public attribution claim unavailable")
            claim,env=v
        return {"format":"synapt-review-claim/1","proposal":p,"claim":claim,"envelope":env,"notice":NOTICE}
    def application(self,environ,start_response):
        method=environ.get("REQUEST_METHOD","GET");path=environ.get("PATH_INFO","")
        def respond(code,value):
            b=json.dumps(value,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",400:"Bad Request",404:"Not Found",405:"Method Not Allowed",503:"Service Unavailable"}[code]
            start_response(str(code)+" "+reason,[("Content-Type","application/json; charset=utf-8"),
                ("Content-Length",str(len(b))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [b]
        if path==ROOT:kind="info"
        elif re.fullmatch(re.escape(ROOT)+r"/proposal/[0-9a-f]{32}",path):kind="proposal"
        elif re.fullmatch(re.escape(ROOT)+r"/claim/[0-9a-f]{32}",path):kind="claim"
        else:return respond(404,{"error":"Unknown review route"})
        if method!="GET":return respond(405,{"error":"Read-only review view; use existing voluntary guest publication"})
        try:
            q=environ.get("QUERY_STRING","")
            if len(q)>256:raise ValueError()
            params=parse_qs(q,strict_parsing=True,keep_blank_values=True,max_num_fields=1) if q else {}
            allowed={"before"} if kind=="proposal" else set()
            if not set(params)<=allowed or any(len(v)!=1 for v in params.values()):raise ValueError()
            if kind=="info":v=info()
            elif kind=="proposal":v=self.proposal(path.rsplit("/",1)[1],**{k:v[0] for k,v in params.items()})
            else:v=self.claim(path.rsplit("/",1)[1])
            return respond(200,v)
        except GuestError as e:return respond(e.status,{"error":str(e)})
        except (ValueError,TypeError):return respond(400,{"error":"Invalid review parameters"})
        except (sqlite3.Error,TimeoutError):return respond(503,{"error":"Review view temporarily unavailable"})
def wrap_reviews(trial,fallback):
    service=PublicReviews(trial.path)
    def application(environ,start_response):
        p=environ.get("PATH_INFO","")
        if p==ROOT or p.startswith(ROOT+"/"):return service.application(environ,start_response)
        return fallback(environ,start_response)
    return application
