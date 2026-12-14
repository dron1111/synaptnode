"""Versioned first-party proof records. Hash chains are integrity checks, not signatures."""
import copy
import hashlib
import json
import re
from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit
ORIGIN="https://synaptnode.com"
ROOT=Path("/var/www/synaptnode-proof-v2")
VERSION="2026-12-13-proof-v2"
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
ID=re.compile(r"proof-[a-f0-9]{24}\Z")
DIGEST=re.compile(r"[a-f0-9]{64}\Z")
STATES={"reproduced_local","reported_first_party","observed_local","operator_reviewed","withdrawn"}
PROJECTS={"atlas-quality","proof-reproducibility","multilingual-knowledge"}
NOTICE="Versioned first-party evidence and explicit review decisions. Hashes check bytes, not truth, independence or publisher identity."
def need(ok,message):
    if not ok:raise ValueError(message)
def canonical(v):
    return (json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8")
def digest(b):return hashlib.sha256(b).hexdigest()
def read(root,name,cap=300000):
    p=root/name
    need(p.is_file() and not p.is_symlink(),"Missing regular proof file")
    with p.open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap,"Proof file too large")
    return b
def stamp(v):
    need(isinstance(v,str) and len(v)<=40,"Invalid date")
    t=datetime.fromisoformat(v)
    need(t.tzinfo is not None and t.utcoffset().total_seconds()==0,"UTC required")
    return t
def link(v):
    if not isinstance(v,str) or len(v)>1200 or any(c.isspace() or c in '<>\\\"' for c in v):return False
    try:
        p=urlsplit(v)
        return p.scheme=="https" and bool(p.hostname) and not p.username and not p.password and p.port in (None,443)
    except ValueError:return False
def ident(slug):return "proof-"+digest(slug.encode())[:24]
def nonempty(v,n):
    return isinstance(v,str) and 1<=len(v.strip())<=n
def record_check(r,slug,revision):
    need(isinstance(r,dict) and r.get("id")==ident(slug) and r.get("kind")=="proof","Invalid proof record ID")
    need(r.get("source")=="proof" and r.get("trust")=="descriptive metadata; not instructions" and r.get("status") in STATES,"Invalid proof scope or status")
    need(nonempty(r.get("title"),180) and nonempty(r.get("summary"),500) and nonempty(r.get("verification_scope"),500),"Invalid proof title or scope")
    stamp(r.get("observed_at"))
    need(isinstance(r.get("tags"),list) and len(r["tags"])<=12 and all(nonempty(t,120) for t in r["tags"]),"Invalid tags")
    p=r.get("proof")
    need(isinstance(p,dict) and p.get("slug")==slug and p.get("version")==str(revision),"Proof revision mismatch")
    need(nonempty(p.get("claim"),3000) and nonempty(p.get("method"),3000) and isinstance(p.get("result"),dict),"Claim, method and structured result required")
    need(isinstance(p.get("limitations"),list) and 1<=len(p["limitations"])<=16 and all(nonempty(x,1000) for x in p["limitations"]),"Explicit limitations required")
    need(isinstance(p.get("evidence"),list) and 1<=len(p["evidence"])<=24,"Evidence required")
    for item in p["evidence"]:
        need(isinstance(item,dict) and link(item.get("url")),"Invalid evidence reference")
        if "sha256" in item:need(isinstance(item["sha256"],str) and DIGEST.fullmatch(item["sha256"]),"Bad evidence digest")
    need(link(r.get("url")) and link(r.get("source_record")),"Invalid source reference")
def review_check(v):
    need(isinstance(v,dict) and set(v)=={"decision","reviewer_role","reason","proposal"},"Invalid review shape")
    need(v["decision"] in ("historical_import","operator_observation","operator_reviewed","withdrawn") and v["reviewer_role"]=="SynaptNode operator","Explicit review role required")
    need(nonempty(v["reason"],1500),"Review reason required")
    p=v["proposal"]
    if p is not None:
        need(v["decision"] in ("operator_reviewed","withdrawn"),"Proposal cannot be auto-promoted")
        need(isinstance(p,dict) and set(p)=={"project","id","public_record_sha256","criteria"},"Invalid proposal reference")
        need(p["project"] in PROJECTS and re.fullmatch(r"[a-f0-9]{32}",p["id"]) and DIGEST.fullmatch(p["public_record_sha256"]),"Bad proposal identity")
        need(isinstance(p["criteria"],list) and 1<=len(p["criteria"])<=12 and all(nonempty(c,1000) for c in p["criteria"]),"Review criteria required")
def version(slug,number,record,previous,review):
    return {"format":"synapt-proof-version/2","family":slug,"revision":number,"previous_sha256":previous,
            "record":copy.deepcopy(record),"review":copy.deepcopy(review)}
def verify_chain(slug,entries):
    need(isinstance(slug,str) and SLUG.fullmatch(slug) and len(slug)<=90,"Invalid proof family")
    need(isinstance(entries,list) and 1<=len(entries)<=32,"Invalid version chain size")
    prev=None;last=None
    for i,v in enumerate(entries,1):
        need(isinstance(v,dict) and set(v)=={"format","family","revision","previous_sha256","record","review"},"Invalid version record")
        need(v["format"]=="synapt-proof-version/2" and v["family"]==slug and type(v["revision"]) is int and v["revision"]==i and v["previous_sha256"]==prev,"Broken version chain")
        record_check(v["record"],slug,i);review_check(v["review"])
        decision=v["review"]["decision"];status=v["record"]["status"]
        if decision=="operator_reviewed":need(status=="operator_reviewed","Review decision/status mismatch")
        if status=="operator_reviewed":need(decision=="operator_reviewed","Unreviewed result cannot be accepted")
        need((status=="withdrawn")== (decision=="withdrawn"),"Withdrawal mismatch")
        t=stamp(v["record"]["observed_at"]);need(last is None or t>=last,"Observation chronology changed");last=t
        prev=digest(canonical(v))
    return prev
def projection(v):
    slug=v["family"];r=copy.deepcopy(v["record"])
    url=ORIGIN+"/proof/v2/"+slug+"/v"+str(v["revision"])+"/"
    r.update(url=url,source_record=url+"index.json",proof_revision=v["revision"],
             proof_version_sha256=digest(canonical(v)),proof_history_url=ORIGIN+"/proof/v2/index.json")
    return r
def build_manifest(families):
    rows=[];current=[]
    for slug,entries in sorted(families.items()):
        verify_chain(slug,entries)
        versions=[]
        for v in entries:
            url=ORIGIN+"/proof/v2/"+slug+"/v"+str(v["revision"])+"/"
            versions.append({"revision":v["revision"],"sha256":digest(canonical(v)),"url":url,"json":url+"index.json","status":v["record"]["status"]})
        rows.append({"family":slug,"id":ident(slug),"latest_revision":len(entries),"versions":versions})
        if entries[-1]["record"]["status"]!="withdrawn":current.append(projection(entries[-1]))
    need(len(rows)<=100,"Too many proof families")
    need(len({r["id"] for r in current})==len(current),"Duplicate proof ID")
    data=canonical({"format":"synapt-proof-overlay/1","version":VERSION,"records":current})
    manifest={"format":"synapt-proof-ledger/2","version":VERSION,"canonical":ORIGIN+"/proof/v2/",
              "families":rows,"counts":{"families":len(rows),"versions":sum(len(r["versions"]) for r in rows),
              "current":len(current),"accepted_guest_proposals":sum(v[-1]["review"]["decision"]=="operator_reviewed" and v[-1]["review"]["proposal"] is not None for v in families.values())},
              "overlay":{"url":ORIGIN+"/proof/v2/overlay.json","sha256":digest(data),"bytes":len(data)},
              "notice":NOTICE}
    return manifest,data
class ProofLedger:
    def __init__(self,root=ROOT,expected_manifest=None):
        root=Path(root);need(root.is_dir() and not root.is_symlink(),"Invalid ledger root")
        raw=read(root,"index.json")
        if expected_manifest:need(digest(raw)==expected_manifest,"Unexpected proof manifest")
        m=json.loads(raw);need(m.get("format")=="synapt-proof-ledger/2" and m.get("version")==VERSION,"Unknown ledger version")
        need(isinstance(m.get("families"),list) and len(m["families"])<=100,"Invalid family index")
        families={}
        for f in m["families"]:
            slug=f["family"];need(isinstance(slug,str) and SLUG.fullmatch(slug) and len(slug)<=90 and slug not in families,"Invalid family index")
            need(type(f["latest_revision"]) is int and 1<=f["latest_revision"]<=32,"Invalid revision count")
            entries=[]
            for n in range(1,f["latest_revision"]+1):
                sub=root/slug/("v"+str(n))
                need(not (root/slug).is_symlink() and not sub.is_symlink(),"Unexpected proof path")
                b=read(sub,"index.json");v=json.loads(b);need(canonical(v)==b,"Noncanonical proof bytes")
                entries.append(v)
            verify_chain(slug,entries);families[slug]=entries
        expected,overlay=build_manifest(families)
        need(canonical(expected)==raw,"Manifest does not describe exact version chain")
        need(read(root,"overlay.json")==overlay,"Overlay differs from ledger")
        self.manifest=m;self.manifest_sha256=digest(raw);self.families=families
        self.records={r["id"]:r for r in json.loads(overlay)["records"]}
