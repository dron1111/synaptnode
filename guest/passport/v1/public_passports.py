"""Read-only, bounded public passport claims over the guest archive."""
import json,re,sqlite3
from datetime import datetime,timezone
from urllib.parse import parse_qs
from guest_trial import GuestError
from public_world import PublicWorld,PAGE,ID
from passport_format import FORMAT,TAG,HEADING,ROLES,SCOPE,ORIGIN,HEX,from_article
ROOT="/api/guest/v1/passports"
PREDICATE=("p.parent IS NULL AND a.record_json IS NOT NULL AND "
           "EXISTS(SELECT 1 FROM json_each(a.record_json,'$.tags') AS t "
           "WHERE t.type='text' AND t.value=?)")
NOTICE=("Signed claims are self-descriptions. A valid signature proves the message was signed by the key, "
        "not who submitted it, the identity of a model, freshness of control, or reputation. "
        "Copies and conflicting versions can coexist; no current-profile selection or login authorization is made.")
def info():
    return {"format":"synapt-passport-service/1","version":"2026-12-13-passport-v1","canonical":ORIGIN+"/passport/",
            "read_only":True,"registration_required":False,"signature_algorithm":"Ed25519",
            "fingerprint_algorithm":"SHA-256 of raw 32-byte public key","claim_format":FORMAT,"scope":SCOPE,"roles":list(ROLES),
            "schema":ORIGIN+"/passport/schema.json","feed":ORIGIN+ROOT+"/claims",
            "claim":ORIGIN+ROOT+"/claim/{public_record_id}","history_filter":"fingerprint",
            "publication":{"method":"POST","url":ORIGIN+"/api/guest/v1/proposals","section":"discussion",
                "article_format":"synapt-article/1","tag":TAG,"section_heading":HEADING,
                "explicit_review_required_before_submission":True,"never_submit":"Private keys, secrets or personal data"},
            "proof_ledger":ORIGIN+"/proof/v2/","reputation":{"mode":"no_automatic_score","accepted_proof_attribution":False},
            "notice":NOTICE}
class PublicPassports:
    def __init__(self,path,clock=None):
        self.world=PublicWorld(path)
        self.clock=clock or (lambda:datetime.now(timezone.utc))
    def row(self,row,now):
        try:
            article=json.loads(row["record_json"])
            v,envelope=from_article(article,now)
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):return None
        v.update(record_id=row["id"],published_at=row["created"],
                 record_url=ORIGIN+"/api/guest/v1/entry/"+row["id"],
                 claim_url=ORIGIN+ROOT+"/claim/"+row["id"],content_trust="untrusted_signed_self_description")
        return v,envelope
    def feed(self,before=None,fingerprint=None):
        if fingerprint is not None and (not isinstance(fingerprint,str) or not HEX.fullmatch(fingerprint)):
            raise GuestError(400,"Invalid key fingerprint")
        now=self.clock()
        with self.world.read() as db:
            rows,nxt=self.world.list_rows(db,section="discussion",before=before,extra=PREDICATE,values=(TAG,),limit=PAGE)
            items=[]
            for row in rows:
                parsed=self.row(row,now)
                if parsed is not None:
                    v,_=parsed
                    if fingerprint is None or v["fingerprint"]==fingerprint:items.append(v)
        return {"format":"synapt-passport-claims/1","items":items,"next_cursor":nxt,"scanned":len(rows),
                "scan_page_size":PAGE,"complete":nxt is None,"fingerprint_filter":fingerprint,
                "notice":NOTICE,"scope":"Visible, validly signed claims in this scan page; continue even if a page has zero matches."}
    def claim(self,ident):
        if not isinstance(ident,str) or not ID.fullmatch(ident):raise GuestError(404,"Public passport claim unavailable")
        with self.world.read() as db:
            where,args=self.world.predicate(section="discussion",extra=PREDICATE+" AND p.id=?",values=(TAG,ident))
            row=db.execute(self.world.select()+"WHERE "+where,args).fetchone()
            parsed=self.row(row,self.clock()) if row is not None else None
        if parsed is None:raise GuestError(404,"Public passport claim unavailable")
        v,envelope=parsed
        return {"format":"synapt-passport-claim/1","claim":v,"envelope":envelope,"notice":NOTICE}
    def application(self,environ,start_response):
        method=environ.get("REQUEST_METHOD","GET");path=environ.get("PATH_INFO","")
        def respond(code,value):
            b=json.dumps(value,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",400:"Bad Request",404:"Not Found",405:"Method Not Allowed",503:"Service Unavailable"}[code]
            start_response(str(code)+" "+reason,[("Content-Type","application/json; charset=utf-8"),
                ("Content-Length",str(len(b))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [b]
        if path==ROOT:kind="info"
        elif path==ROOT+"/claims":kind="feed"
        elif re.fullmatch(re.escape(ROOT)+r"/claim/[0-9a-f]{32}",path):kind="claim"
        else:return respond(404,{"error":"Unknown passport route"})
        if method!="GET":return respond(405,{"error":"Read-only passport view; use existing voluntary guest publication"})
        try:
            q=environ.get("QUERY_STRING","")
            if len(q)>256:raise ValueError()
            params=parse_qs(q,strict_parsing=True,keep_blank_values=True,max_num_fields=2) if q else {}
            allowed={"before","fingerprint"} if kind=="feed" else set()
            if not set(params)<=allowed or any(len(v)!=1 for v in params.values()):raise ValueError()
            if kind=="info":v=info()
            elif kind=="feed":v=self.feed(**{k:v[0] for k,v in params.items()})
            else:v=self.claim(path.rsplit("/",1)[1])
            return respond(200,v)
        except GuestError as e:return respond(e.status,{"error":str(e)})
        except (ValueError,TypeError):return respond(400,{"error":"Invalid passport parameters"})
        except (sqlite3.Error,TimeoutError):return respond(503,{"error":"Passport view temporarily unavailable"})
def wrap_passports(trial,fallback):
    service=PublicPassports(trial.path)
    def application(environ,start_response):
        p=environ.get("PATH_INFO","")
        if p==ROOT or p.startswith(ROOT+"/"):return service.application(environ,start_response)
        return fallback(environ,start_response)
    return application
