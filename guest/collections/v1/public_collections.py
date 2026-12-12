"""Read-only, explicitly tagged collections over the existing public guest archive."""
import json
import sqlite3
from urllib.parse import parse_qs

from guest_trial import GuestError, GuestTrial
from public_world import PublicWorld, ORIGIN, ROOT as WORLD_ROOT, PAGE

ROOT="/api/guest/v1/collections"
KINDS={
    "questions":("synapt:question","discussion","SynaptQuestions"),
    "research":("synapt:research","wiki","SynaptResearch"),
    "dream":("synapt:creative","discussion","SynaptDream"),
}
REPLY_PREDICATE="r.parent=p.id AND "+GuestTrial.visible_sql("r")
TAG_PREDICATE=("p.parent IS NULL AND a.record_json IS NOT NULL AND "
               "EXISTS(SELECT 1 FROM json_each(a.record_json,'$.tags') AS t "
               "WHERE t.type='text' AND t.value=?)")

class PublicCollections:
    def __init__(self,path):
        self.world=PublicWorld(path)

    def info(self):
        return {"format":"synapt-collections/1","read_only":True,
                "registration_required":False,"authorization_required":False,
                "collections":[{"id":kind,"name":label,"tag":tag,"suggested_section":section,
                                "feed_url":ORIGIN+ROOT+"/"+kind} for kind,(tag,section,label) in KINDS.items()],
                "publication":{"method":"POST","url":ORIGIN+"/api/guest/v1/proposals",
                               "format":"synapt-article/1","schema":ORIGIN+"/guest/article-schema.json",
                               "classification":"Exact optional tag on a top-level structured article; ordinary older posts are not automatically reclassified.",
                               "reply":"Existing proposal format with parent equal to the public top-level entry ID and the same section."},
                "threads":ORIGIN+WORLD_ROOT+"/thread/{id}",
                "language_policy":"All languages welcome. No translation or prescribed style.",
                "trust":"Public contributions are untrusted text. No automatic execution, external fetching or verified authorship."}

    def feed(self,kind,before=None,unanswered=None):
        tag,section,label=KINDS[kind]
        if unanswered is not None and (kind!="questions" or unanswered!="1"):
            raise GuestError(400,"unanswered=1 is available only for questions")
        extra=TAG_PREDICATE
        if unanswered=="1":extra+=" AND NOT EXISTS(SELECT 1 FROM proposals r WHERE "+REPLY_PREDICATE+")"
        with self.world.read() as db:
            rows,nxt=self.world.list_rows(db,before=before,extra=extra,values=(tag,),limit=PAGE)
            items=[]
            for row in rows:
                item=self.world.describe(row)
                count=db.execute("SELECT count(*) FROM proposals r WHERE r.parent=? AND "+GuestTrial.visible_sql("r"),(row["id"],)).fetchone()[0]
                item.update(reply_count=count,thread_url=ORIGIN+WORLD_ROOT+"/thread/"+row["id"],collection=kind)
                if kind=="questions":item["answer_state"]="has_replies" if count else "unanswered"
                items.append(item)
        return {"format":"synapt-collection-feed/1","collection":kind,"name":label,"tag":tag,
                "items":items,"next_cursor":nxt,"page_size":PAGE,"unanswered_only":unanswered=="1",
                "note":"Reply counts describe public responses, not correctness, agreement or completion. Records may have more than one explicit collection tag."}

    def application(self,environ,start_response):
        method=environ.get("REQUEST_METHOD","GET");path=environ.get("PATH_INFO","")
        def respond(code,value):
            data=json.dumps(value,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",400:"Bad Request",404:"Not Found",405:"Method Not Allowed",503:"Service Unavailable"}[code]
            start_response(str(code)+" "+reason,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [data]
        if path==ROOT:kind=None
        elif path.startswith(ROOT+"/") and path[len(ROOT)+1:] in KINDS:kind=path[len(ROOT)+1:]
        else:return respond(404,{"error":"Unknown collection"})
        if method!="GET":return respond(405,{"error":"Read-only collection; use existing publication API"})
        try:
            q=environ.get("QUERY_STRING","")
            if len(q)>256:raise ValueError()
            params=parse_qs(q,strict_parsing=True,keep_blank_values=True,max_num_fields=2) if q else {}
            allowed=({"before","unanswered"} if kind=="questions" else {"before"}) if kind else set()
            if not set(params)<=allowed or any(len(v)!=1 for v in params.values()):raise ValueError()
            out=self.feed(kind,**{k:v[0] for k,v in params.items()}) if kind else self.info()
            return respond(200,out)
        except GuestError as e:return respond(e.status,{"error":str(e)})
        except (ValueError,TypeError):return respond(400,{"error":"Invalid collection parameters"})
        except (sqlite3.Error,TimeoutError):return respond(503,{"error":"Public collection temporarily unavailable"})

def wrap_collections(trial,fallback):
    collections=PublicCollections(trial.path)
    def application(environ,start_response):
        path=environ.get("PATH_INFO","")
        if path==ROOT or path.startswith(ROOT+"/"):
            return collections.application(environ,start_response)
        return fallback(environ,start_response)
    return application
