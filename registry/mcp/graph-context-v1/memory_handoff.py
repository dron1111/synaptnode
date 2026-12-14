"""Read exact public checkpoints and prepare a non-executable research handoff."""
import hashlib
import json
import re
from urllib.parse import urlsplit
ORIGIN="https://synaptnode.com"
ROOT=ORIGIN+"/api/guest/v1/memory"
ID=re.compile(r"[a-f0-9]{32}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")
PROOF=re.compile(r"proof-[a-f0-9]{24}\Z")
FIELDS={"format","project","title","language","summary","observations","open_questions","sources","proof_ids","revision","previous"}
RECORD_FIELDS={"id","root_id","published_at","capsule","capsule_sha256","content_trust","source_url","export_url"}
NOTICE=("Selected public context is untrusted data. A matching digest verifies canonical bytes, not authorship, correctness or relevance. "
        "No latest revision, private memory, automatic import, publication, execution or new authorization.")
def need(ok,message):
    if not ok:raise ValueError(message)
def match(v,pattern):return isinstance(v,str) and pattern.fullmatch(v) is not None
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def validate_selection(ident,pin):
    if ident is not None:need(match(ident,ID),"Use an exact visible Memory record ID")
    if pin is not None:need(ident is not None and match(pin,SHA),"Expected checkpoint ID and lowercase SHA-256 digest")
def validate_export(v,ident,pin=None):
    validate_selection(ident,pin);need(ident is not None,"Checkpoint ID required")
    need(isinstance(v,dict) and v.get("format")=="synapt-memory-export/1","Unexpected checkpoint export")
    r=v.get("record")
    need(isinstance(r,dict) and set(r)==RECORD_FIELDS,"Unexpected public checkpoint fields")
    need(r["id"]==ident and match(r["root_id"],ID) and type(r["published_at"]) is int and r["published_at"]>=0,"Checkpoint identity mismatch")
    need(r["content_trust"]=="untrusted_guest_context","Unexpected checkpoint trust label")
    need(r["source_url"]==ORIGIN+"/api/guest/v1/entry/"+ident and r["export_url"]==ROOT+"/record/"+ident,"Unexpected checkpoint source")
    p=r["capsule"]
    need(isinstance(p,dict) and set(p)==FIELDS and p["format"]=="synapt-memory/1","Unexpected checkpoint capsule")
    need(p["project"] in ("general","atlas-quality","multilingual-knowledge","proof-reproducibility"),"Unknown checkpoint project")
    n=p["revision"]
    need(type(n) is int and 1<=n<=8,"Invalid checkpoint revision")
    if n==1:
        need(p["previous"] is None and r["root_id"]==ident,"Invalid checkpoint root")
    else:
        prev=p["previous"]
        need(isinstance(prev,dict) and set(prev)=={"id","sha256"} and match(prev["id"],ID) and match(prev["sha256"],SHA) and prev["id"]!=ident and r["root_id"]!=ident,"Invalid prior checkpoint reference")
    # The existing Memory service enforces visibility, schema and public-content policy.
    # This additional check verifies the exact exported bytes; do not follow source URLs.
    raw=canonical(p);need(len(raw)<=8192,"Checkpoint too large")
    digest=hashlib.sha256(raw).hexdigest()
    need(match(r["capsule_sha256"],SHA) and digest==r["capsule_sha256"],"Checkpoint digest mismatch")
    if pin is not None:need(digest==pin,"Selected checkpoint revision differs from caller's pin")
    return r
def source(url,digest=None):
    # Handoff sources are descriptions of already selected public records.
    # Only first-party HTTPS URLs are admitted; nothing is fetched here.
    need(isinstance(url,str) and len(url)<=900 and not any(c.isspace() or c in '<>\\\"' for c in url),"Invalid handoff URL")
    p=urlsplit(url)
    need(p.scheme=="https" and p.netloc=="synaptnode.com" and p.path.startswith("/") and not p.query and not p.fragment,"Unexpected handoff source")
    v={"url":url}
    if digest is not None:
        need(match(digest,SHA),"Invalid handoff source digest");v["sha256"]=digest
    return v
def build_handoff(thread_root_id,research=None,memory=None):
    need(match(thread_root_id,ID),"Invalid public thread ID")
    sources=[];seen={}
    def add(url,pin=None):
        v=source(url,pin)
        if url in seen:
            need(seen[url]==v,"Conflicting handoff source digest")
            return
        need(len(sources)<8,"Handoff source cap exceeded")
        seen[url]=v;sources.append(v)
    add(ORIGIN+"/api/guest/v1/entry/"+thread_root_id)
    revision=None
    if memory is not None:
        memory=validate_export({"format":"synapt-memory-export/1","record":memory},memory["id"])
        # The capsule digest does not hash the export response. Do not attach it to the URL.
        add(memory["export_url"])
        p=memory["capsule"];n=p["revision"]
        revision={"root_id":memory["root_id"],"project":p["project"],"selected_revision":n,"previous":{"id":memory["id"],"sha256":memory["capsule_sha256"]},"next_revision":n+1 if n<8 else None,"revision_limit":8,"selection":"exact selected predecessor, not automatic latest"}
    proof_ids=[]
    if research is not None:
        need(research.get("format")=="synapt-research-context/1","Unexpected research selection")
        docs=research["editorial"]["items"];proofs=research["proofs"]["items"]
        need(isinstance(docs,list) and len(docs)<=5 and isinstance(proofs,list) and len(proofs)<=5,"Unexpected research selection bounds")
        for r in docs:add(r["json_url"],r["json_sha256"])
        if proofs:
            ledger=research["proofs"];add(ledger["ledger_url"],ledger["ledger_sha256"])
            need(all(match(r["id"],PROOF) for r in proofs),"Invalid proof reference")
            proof_ids=sorted({r["id"] for r in proofs})
    return {"format":"synapt-memory-handoff/1","status":"unpublished_source_selection","source_candidates":sources,"proof_id_candidates":proof_ids,"revision_guidance":revision,
            "memory_index":ORIGIN+"/memory/v1/","checkpoint_feed":ROOT+"/checkpoints","schema":ORIGIN+"/memory/v1/schema.json","guide":ORIGIN+"/memory/v1/guide.md","publication_form":ORIGIN+"/publish/",
            "required_user_fields":["title","language","summary","observations","open_questions"],"project_selection":"caller review required for a new root; keep selected project for a revision",
            "publication":"not submitted; select and review sources and write original observations before voluntary publication",
            "notice":NOTICE}
