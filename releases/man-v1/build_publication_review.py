#!/usr/bin/env python3
"""Build a deterministic, local-only, publication-review ZIP.
This tool never connects to or modifies a running service.
"""
import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parent
LIMIT=4_000_000
ORIGIN="https://synaptnode.com"
MIME={".html":"text/html; charset=utf-8",".json":"application/json; charset=utf-8",".js":"application/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".md":"text/markdown; charset=utf-8"}
CSP="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
READ_PATHS=("/api/guest/v1/memory","/api/guest/v1/memory/checkpoints","/api/guest/v1/memory/record/{public_record_id}","/api/guest/v1/memory/history/{root_id}")

def need(ok,message):
    if not ok: raise ValueError(message)

def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def encode(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")
def read(name):
    p=PurePosixPath(name)
    need(not p.is_absolute() and p.parts and str(p)==name and all(x not in ("",".","..") for x in p.parts),"Unexpected source path")
    current=ROOT
    for part in p.parts:
        current=current/part
        need(not current.is_symlink(),"Unexpected source symlink")
    need(stat.S_ISREG(current.stat().st_mode) and current.stat().st_size<=LIMIT,"Unexpected source file")
    with current.open("rb") as f:b=f.read(LIMIT+1)
    need(len(b)<=LIMIT,"Source too large")
    return b

def plan():
    manifest=json.loads(read("manifest.json"))
    qa=json.loads(read("QA_ACCEPTANCE.json"))
    need(manifest["deployment"]=="NOT_DEPLOYED" and qa["status"]=="OFFLINE_TESTS_PASS" and qa["deployment"]=="NOT_DEPLOYED","Missing offline acceptance")
    need(qa["tested_candidate_commit"]=="4af1ac7114ad4111ba18e8c5b27324c6234c33df","Unexpected accepted candidate")
    data={};routes={};canonical=[]
    def route(url,name,mime,primary):
        need(url not in routes,"Duplicate route")
        routes[url]={"file":name,"mime":mime,"sha256":sha(data[name]),"canonical":primary}
    for e in manifest["files"]:
        if e["role"] not in ("public_asset","runtime_candidate"):continue
        name=e["target"];b=read(name)
        need(name not in data and len(b)==e["bytes"] and blob(b)==e["git_blob"],"Source pin differs: "+name)
        data[name]=b
        if e["role"]!="public_asset":continue
        need(re.fullmatch(r"public/(memory|academy|network)/[A-Za-z0-9._/-]+",name),"Unexpected static scope")
        url="/"+name[len("public/"):]
        ext=PurePosixPath(name).suffix
        need(ext in MIME,"Unsupported MIME")
        primary=url[:-len("index.html")] if url.endswith("/index.html") else url
        route(url,name,MIME[ext],primary)
        if primary!=url:route(primary,name,MIME[ext],primary)
        if ext==".html":canonical.append(primary)
    compose="runtime/guest/compose_guest.py"
    c=read(compose)
    need(blob(c)=="ecb4176263f4b80456161b5ead4ca391d71531d1" and c==read("qa/guest/compose_guest.py"),"Composition pin differs")
    data[compose]=c
    need(sum(n.startswith("public/") for n in data)==43 and sum(n.startswith("runtime/") for n in data)==3,"Payload counts")
    need(len(routes)==48 and len(canonical)==21 and len(set(canonical))==21,"Route counts")
    need("/" not in routes and "/llms.txt" not in routes and "/sitemap.xml" not in routes,"Existing root route must be preserved")
    # Discovery remains a separate release decision; no candidate URL is indexed.
    redirect={p[:-1]:p for p in routes if p.endswith("/")}
    need(len(redirect)==5 and not set(redirect)&set(routes),"Unexpected directory alias")
    data["route-contract.json"]=encode({"format":"synapt-publication-route-contract/1","deployment":"NOT_DEPLOYED",
        "static":routes,"directory_redirects":redirect,"memory_get":list(READ_PATHS),"existing_write_route":"/api/guest/v1/proposals","new_write_routes":0,
        "headers":{"X-Content-Type-Options":"nosniff","Content-Security-Policy":CSP,"X-Robots-Tag":"noindex, nofollow","Cache-Control":"no-store"},
        "sitemap_candidates":sorted(canonical),"sitemap_modified":False,"indexing_requires_separate_live_acceptance":True,
        "scope":"Declarative contract for review and local staging. Not a server configuration or deployment authorization."})
    data["offline-acceptance.json"]=encode(qa)
    data["README.md"]=read("PUBLICATION_REVIEW.md")
    inventory={name:{"bytes":len(b),"sha256":sha(b)} for name,b in sorted(data.items())}
    data["publication-manifest.json"]=encode({"format":"synapt-publication-review-package/1","deployment":"NOT_DEPLOYED",
        "source_candidate_commit":qa["tested_candidate_commit"],"payload_files":46,"static_files":43,"runtime_files":3,
        "static_read_routes":48,"directory_redirects":5,"memory_read_routes":4,"canonical_page_candidates":21,
        "mcp_tool_count_expected":16,"files":inventory,
        "limitations":"No server state, production data, credentials, activation script or automatic external calls. All candidate status labels retained."})
    return data

def build(path):
    data=plan()
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,b in sorted(data.items()):
            i=zipfile.ZipInfo(name,date_time=(2026,12,14,0,0,0))
            i.create_system=3;i.external_attr=(0o100644<<16);i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with path.open("rb") as f:b=f.read()
    return {"status":"PUBLICATION_REVIEW_ZIP_READY","deployment":"NOT_DEPLOYED","files":len(data),"bytes":len(b),"sha256":sha(b)}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("zip",type=Path);a=p.parse_args()
    print(json.dumps(build(a.zip),sort_keys=True),flush=True)
