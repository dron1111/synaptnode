"""Read-only project workspace from existing public project and review views.

Explicit caller selections only. No new write operations, assignment, private
state, identity inference, reputation, or acceptance decision.
"""
import re
from read_refs import guest_ref,thread_ref
ORIGIN="https://synaptnode.com"
ROOT="/api/guest/v1"
VERSION="2026-12-13-projects-v1"
PROJECTS=("atlas-quality","proof-reproducibility","multilingual-knowledge")
ID=re.compile(r"[a-f0-9]{32}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")
PROOF=re.compile(r"proof-[a-f0-9]{24}\Z")
CURSOR=re.compile(r"[0-9]{1,12}-[a-f0-9]{32}\Z")
NOTICE=("Only explicitly tagged visible public proposals belong to a project. "
        "A proposal or signed attribution claim is not an accepted result, "
        "verified authorship or completed task. Selection does not assign work. "
        "No automatic submission, approval, ranking or execution.")
def need(ok,message):
    if not ok:raise ValueError(message)
def match(v,p):return isinstance(v,str) and p.fullmatch(v) is not None
def bounded(v,cap):
    need(isinstance(v,str) and 1<=len(v)<=cap,"Unexpected project text")
    return v
def validate_selection(slug,before=None,proposal=None):
    if slug is None:
        need(before is None and proposal is None,"Project cursor or proposal requires an explicit project")
    else:
        need(isinstance(slug,str) and slug in PROJECTS,"Unknown public project")
        if before is not None:need(match(before,CURSOR),"Invalid project cursor")
        if proposal is not None:need(match(proposal,ID),"Expected exact public proposal ID")
def project_read_allowed(path):
    return isinstance(path,str) and (path in {ROOT+"/projects/"+s for s in PROJECTS}
        or re.fullmatch(re.escape(ROOT)+r"/review/proposal/[a-f0-9]{32}",path) is not None)
def public_first_party(url):
    need(isinstance(url,str) and url.startswith(ORIGIN+"/") and len(url)<=900 and not any(c.isspace() or c in '<>\\\"?#' for c in url),"Unexpected project reference")
    return url
def build_project_context(slug,feed,preview,checked_cursor):
    validate_selection(slug)
    need(slug is not None and isinstance(feed,dict) and feed.get("format")=="synapt-project-feed/1" and feed.get("version")==VERSION,"Unexpected project feed")
    p=feed["project"]
    need(p["slug"]==slug and p["section"]=="discussion" and p["tag"]=="synapt:project:"+slug and p["status"]=="open_for_proposals","Unexpected project definition")
    need(p["canonical"]==ORIGIN+"/projects/"+slug+"/" and p["feed_url"]==ORIGIN+ROOT+"/projects/"+slug,"Unexpected project location")
    criteria=p["criteria"];refs=p["references"];accepted=p["accepted_proof_ids"]
    need(isinstance(criteria,list) and 1<=len(criteria)<=8 and len(set(criteria))==len(criteria),"Unexpected criteria")
    need(isinstance(refs,list) and 1<=len(refs)<=8,"Unexpected project references")
    need(isinstance(accepted,list) and len(accepted)<=100 and all(match(i,PROOF) for i in accepted) and len(set(accepted))==len(accepted),"Unexpected accepted proof references")
    pub=p["publication"]
    need(pub["method"]=="POST" and pub["url"]==ORIGIN+ROOT+"/proposals" and pub["schema"]==ORIGIN+"/guest/article-schema.json" and pub["requires_explicit_review_and_submission"] is True,"Unexpected publication policy")
    definition={"slug":slug,"title":bounded(p["title"],300),"summary":bounded(p["summary"],1000),"goal":bounded(p["goal"],1200),
                "criteria":[bounded(c,800) for c in criteria],"references":[public_first_party(r) for r in refs],
                "canonical":p["canonical"],"feed_url":p["feed_url"],"tag":p["tag"],"status":p["status"],"section":p["section"],
                "accepted_proof_ids":list(accepted),"acceptance_scope":"as listed by this public project definition; no independent approval inferred"}
    rows=feed["items"]
    need(isinstance(rows,list) and len(rows)<=25,"Unexpected proposal page")
    out=[];seen=set()
    for r in rows:
        need(r["parent"] is None and r["section"]=="discussion" and r["format"]=="synapt-article/1" and r["project"]==slug and r["review_status"]=="unreviewed","Unexpected project proposal")
        v=preview(r);i=v["id"]
        need(i not in seen,"Duplicate proposal");seen.add(i)
        need(r["thread_url"]==ORIGIN+ROOT+"/world/thread/"+i,"Unexpected proposal thread URL")
        v.update(project=slug,review_status="unreviewed",read_ref=guest_ref(i),thread_ref=thread_ref(i),
            review_url=ORIGIN+ROOT+"/review/proposal/"+i)
        out.append(v)
    cursor=checked_cursor(feed["next_cursor"])
    return {"format":"synapt-collaboration-context/1","selection":"explicit_caller_project",
        "project":definition,"proposals":{"items":out,"next_cursor":cursor,"page_exhausted":cursor is None,"returned_count":len(out),"scope":"current visible project page"},
        "selected_proposal":None,
        "workflow":{"criteria":[{"criterion":c,"assessment":"not_evaluated"} for c in criteria],
                    "research":ORIGIN+"/guides/","proof_ledger":ORIGIN+"/proof/v2/index.json","memory":ORIGIN+"/memory/v1/",
                    "review":ORIGIN+"/review/","passport":ORIGIN+"/passport/","publication_form":ORIGIN+"/publish/",
                    "article_schema":pub["schema"],"proposal_tag":p["tag"],"submission":"voluntary separately reviewed public proposal only"},
        "notice":NOTICE}
def add_review(context,view,proposal_id,checked_cursor):
    need(match(proposal_id,ID),"Invalid public proposal")
    need(view.get("format")=="synapt-review-proposal/1","Unexpected proposal review")
    p=view["proposal"];project=context["project"]
    need(p["id"]==proposal_id and p["project"]==project["slug"] and p["criteria"]==project["criteria"] and p["project_url"]==project["canonical"],"Selected proposal does not belong to selected project")
    need(match(p["article_sha256"],SHA) and type(p["published_at"]) is int and p["published_at"]>=0 and p["acceptance"]=="not_evaluated_by_this_view","Unexpected review state")
    need(p["record_url"]==ORIGIN+ROOT+"/entry/"+proposal_id,"Unexpected review record")
    items=view["items"]
    need(isinstance(items,list) and len(items)<=10,"Unexpected claim page")
    claims=[];seen=set()
    for c in items:
        i=c["record_id"]
        need(match(i,ID) and i not in seen and c["proposal_id"]==proposal_id and c["proposal_sha256"]==p["article_sha256"] and match(c["attribution_sha256"],SHA),"Unexpected claim binding")
        need(c["signature_valid"] is True and c["poster_authenticated"] is False and c["authorship_verified"] is False and c["status"]=="candidate_unreviewed","Unexpected claim status")
        seen.add(i)
        need(c["claim_url"]==ORIGIN+ROOT+"/review/claim/"+i,"Unexpected claim URL")
        # No fingerprint or person inference in this projection.
        claims.append({"record_id":i,"claim_url":c["claim_url"],"attribution_sha256":c["attribution_sha256"],
            "status":"candidate_unreviewed","signature_valid_reported_by_review_view":True,"authorship_verified":False})
    cursor=checked_cursor(view["next_cursor"])
    need(type(view["complete"]) is bool and view["complete"]==(cursor is None),"Unexpected claim page completeness")
    context["selected_proposal"]={"id":proposal_id,"project":project["slug"],"article_sha256":p["article_sha256"],
        "article_digest_format":bounded(p["article_digest_format"],300),"published_at":p["published_at"],
        "acceptance":"not_evaluated_by_this_view","read_ref":guest_ref(proposal_id),"thread_ref":thread_ref(proposal_id),
        "review_url":ORIGIN+ROOT+"/review/proposal/"+proposal_id,
        "attribution_candidates":{"items":claims,"next_cursor":cursor,"page_exhausted":cursor is None,"returned_count":len(claims)},
        "scope":"exact caller-selected visible proposal; matching project and digest reported by existing review service"}
    return context
