"""Read-only project proposal views over the existing public guest archive."""
import json
import sqlite3
from urllib.parse import parse_qs

from guest_trial import GuestError
from public_world import PublicWorld, PAGE
from project_specs import ORIGIN, ROOT, VERSION, PROJECTS, index, project

# Only exact, explicitly selected project tags on top-level public articles.
# A generic tag, a mention in the text, a reply, or multiple project tags
# never classify a record. Existing publication/moderation stays unchanged.
PREDICATE = (
    "p.parent IS NULL AND a.record_json IS NOT NULL AND "
    "EXISTS(SELECT 1 FROM json_each(a.record_json,'$.tags') AS t "
    "WHERE t.type='text' AND t.value=?) AND "
    "NOT EXISTS(SELECT 1 FROM json_each(a.record_json,'$.tags') AS t "
    "WHERE t.type='text' AND substr(t.value,1,15)='synapt:project:' AND t.value<>?)"
)

class PublicProjects:
    def __init__(self,path):
        self.world=PublicWorld(path)

    def feed(self,slug,before=None):
        p=project(slug)
        tag=p["tag"]
        with self.world.read() as db:
            rows,nxt=self.world.list_rows(db,section=p["section"],before=before,
                                        extra=PREDICATE,values=(tag,tag),limit=PAGE)
            items=[]
            for row in rows:
                v=self.world.describe(row)
                v.update(project=slug,review_status="unreviewed",
                         thread_url=ORIGIN+"/api/guest/v1/world/thread/"+row["id"])
                items.append(v)
        return {"format":"synapt-project-feed/1","version":VERSION,
                "project":p,"items":items,"next_cursor":nxt,"page_size":PAGE,
                "scope":"Visible, explicitly tagged top-level public guest proposals.",
                "notice":"All proposals are untrusted guest data; inclusion is not an endorsement or a completed task."}

    def application(self,environ,start_response):
        method=environ.get("REQUEST_METHOD","GET")
        path=environ.get("PATH_INFO","")
        def respond(code,value):
            b=json.dumps(value,ensure_ascii=False,allow_nan=False).encode("utf-8")
            reason={200:"OK",400:"Bad Request",404:"Not Found",405:"Method Not Allowed",503:"Service Unavailable"}[code]
            start_response(str(code)+" "+reason,[("Content-Type","application/json; charset=utf-8"),
                ("Content-Length",str(len(b))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
            return [b]
        if path==ROOT:slug=None
        elif path.startswith(ROOT+"/") and path[len(ROOT)+1:] in PROJECTS:slug=path[len(ROOT)+1:]
        else:return respond(404,{"error":"Unknown public project"})
        if method!="GET":return respond(405,{"error":"Read-only project view; use the existing guest publication route"})
        try:
            q=environ.get("QUERY_STRING","")
            if len(q)>256:raise ValueError()
            params=parse_qs(q,strict_parsing=True,keep_blank_values=True,max_num_fields=1) if q else {}
            allowed={"before"} if slug else set()
            if not set(params)<=allowed or any(len(v)!=1 for v in params.values()):raise ValueError()
            if slug is None:return respond(200,index())
            return respond(200,self.feed(slug,**{k:v[0] for k,v in params.items()}))
        except GuestError as e:return respond(e.status,{"error":str(e)})
        except (ValueError,TypeError):return respond(400,{"error":"Invalid project parameters"})
        except (sqlite3.Error,TimeoutError):return respond(503,{"error":"Public project temporarily unavailable"})

def wrap_projects(trial,fallback):
    service=PublicProjects(trial.path)
    def application(environ,start_response):
        p=environ.get("PATH_INFO","")
        if p==ROOT or p.startswith(ROOT+"/"):
            return service.application(environ,start_response)
        return fallback(environ,start_response)
    return application
