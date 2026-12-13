#!/usr/bin/env python3
"""Publish the SynaptNode practical guides as a separate static release.

Only the existing SynaptNode vhost, category map, llms.txt and sitemap
are changed. Existing articles, datasets, services and access policies
remain untouched. --render is a local, offline rendering check.
"""
import argparse
import fcntl
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

O="https://synaptnode.com"
ROOT=Path("/var/www/synaptnode-practical-guides-v1")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
REV="ecd8557b5ba96e03275d823b7540eb4b40263cc8"
SOURCE="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/content/practical-guides/v1/guides.json"
SOURCE_SHA="5973c9a72da5908be6761e4aca4d2f6ac84c17491e44eb43a5beff41dd8d5c3c"
CODE_URL="https://github.com/dron1111/synaptnode/blob/"+REV+"/content/practical-guides/v1/guides.json"
SLUGS=("mcp-read-only","a2a-agent-card","read-observatory")
EXPECTED={SITE:"e323c4944ce933e4ed6ea44334c41df6475e3b565b63fae616d51e963fcefea0",
          CATEGORY:"fdf4bdfb0a71a6592477459bc80a54179706d760ed1f0f73324b653cea652a27",
          LLMS:"21077e47a7e213a6cdcaf7f37b5207ee2dffa25a4b1c6abd087d12a4e3228b6d",
          SITEMAP:"a7a6d33dd3908ac8b722b972940fafe65713a7f0c6015523debc30121fe02baf"}
HIST=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1")
PINNED={HIST/"dataset-manifest.json":"4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d",
        HIST/"2026-12-13-v1.json":"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
        HIST/"2026-12-13-v1.csv":"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc",
        Path("/opt/synaptnode/mcp-discovery/synapt_mcp.py"):"fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966",
        Path("/opt/synaptnode/ops-v1/observatory-live-v1/observatory_live.py"):"4c80518b2c8af53bdc61b2dccb7938954d7c8b036f01ad94edb83d55deec2ab9",
        Path("/var/www/synaptnode-citation-kit-v1/index.html"):"7fde3fc1591c35d3ac8bd113246186f7f1f16fe19c65fd5c4afc63d0be1d1d8c"}
SERVICES=("nginx","synaptnode.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-guest-trial.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
CSS="body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,sans-serif}main{max-width:860px;margin:auto;padding:30px 22px 60px}a{color:#8ce7bb}nav{display:flex;flex-wrap:wrap;gap:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.16}h2{font-size:23px;margin-top:30px}.muted{color:#adc9be}pre{padding:16px;border:1px solid #29483d;border-radius:8px;overflow-x:auto;font-size:13px}li{margin:8px 0}.entry{border-bottom:1px solid #29483d;padding:12px 0 20px}"
def sha(b):return hashlib.sha256(b).hexdigest()
def js(v):return (json.dumps(v,indent=2,ensure_ascii=False)+"\n").encode()
def esc(v):return html.escape(str(v),quote=True)
def regular(p):
    assert p.is_file() and not p.is_symlink(),p
    return p.read_bytes()
def run(*a,timeout=40,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def status():
    for svc in SERVICES:run("systemctl","is-active","--quiet",svc)
def get(path):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/practical-guides-v1",
          "-w","\n%{http_code}",O+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert code==b"200",(path,code)
    return payload

def link(title,url):return '<a href="'+esc(url)+'">'+esc(title)+'</a>'
def page(title,summary,canonical,body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
      '<title>'+esc(title)+' | SynaptNode</title><meta name="description" content="'+esc(summary)+'">'
      '<link rel="canonical" href="'+canonical+'"><link rel="alternate" type="application/json" href="'+canonical+'index.json">'
      '<link rel="alternate" type="text/markdown" href="'+canonical+'guide.md">'
      '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;">'
      '<style>'+CSS+'</style></head><body><main><nav>'+link("Guides",O+"/guides/")+' '+link("Library",O+"/discovery/")+' '+link("Research",O+"/research-center/")+' '
      +link("JSON",canonical+"index.json")+' '+link("Markdown",canonical+"guide.md")+'</nav><p class="muted">SYNAPT / PRACTICAL GUIDES · 2026-12-13-v1</p>'
      '<h1>'+esc(title)+'</h1><p>'+esc(summary)+'</p>'+body+
      '<p class="muted">First-party editorial evidence. No independent certification, adoption or citation guarantee.</p></main></body></html>\n').encode()
def validate_source(b):
    if len(b)>131072 or sha(b)!=SOURCE_SHA:raise ValueError("Pinned guide source mismatch")
    d=json.loads(b)
    assert d["format"]=="synapt-practical-guides/1" and d["version"]=="2026-12-13-v1" and d["origin"]==O
    assert tuple(g["slug"] for g in d["guides"])==SLUGS
    for g in d["guides"]:
        assert re.fullmatch(r"[a-z0-9-]+",g["slug"])
        assert g["title"] and g["summary"] and g["sections"]
        for s in g["sections"]:assert s["title"] and s["paragraphs"] and all(isinstance(p,str) and p for p in s["paragraphs"])
        for title,url in g["sources"]:
            u=urlsplit(url)
            assert title and u.scheme=="https" and u.hostname and not u.username and not u.password
        code=g["code"]
        assert re.fullmatch(r"[a-z_]+\.py",code["filename"]) and code["language"]=="python"
        compile(code["text"],code["filename"],"exec")
    assert d["evidence"]["mcp"]["tool_count"]==14
    return d

def build(b):
    d=validate_source(b);files={};routes={};hub=[]
    def add(slug,title,summary,record,body,markdown):
        prefix="/guides/"+(slug+"/" if slug else "")
        canonical=O+prefix
        folder=(slug+"-" if slug else "")
        out={folder+"index.html":page(title,summary,canonical,body),
             folder+"index.json":js(record),
             folder+"guide.md":markdown.encode()}
        for name,value in out.items():assert name not in files;files[name]=value
        routes[prefix]=(folder+"index.html","text/html",canonical)
        routes[prefix+"index.json"]=(folder+"index.json","application/json",canonical)
        routes[prefix+"guide.md"]=(folder+"guide.md","text/markdown",canonical)
        assert b"<script" not in out[folder+"index.html"].lower()
        assert ('rel="canonical" href="'+canonical+'"').encode() in out[folder+"index.html"]
    for g in d["guides"]:
        canonical=O+"/guides/"+g["slug"]+"/"
        record={"format":"synapt-practical-guide/1","version":d["version"],"canonical":canonical,
                "language":"en","publisher":d["publisher"],"content_trust":d["content_trust"],
                "source_revision":REV,"source_url":CODE_URL,"authentication":"none",**g}
        record["evidence_url"]=O+"/guides/index.json"
        body=''.join('<h2>'+esc(s["title"])+'</h2>'+''.join('<p>'+esc(p)+'</p>' for p in s["paragraphs"]) for s in g["sections"])
        body+='<h2>Example: '+esc(g["code"]["filename"])+'</h2><pre><code>'+esc(g["code"]["text"])+'</code></pre>'
        body+='<h2>References</h2><ul>'+''.join('<li>'+link(t,u)+'</li>' for t,u in g["sources"])+'</ul><p>'+link("Pinned source",CODE_URL)+'</p>'
        md="# "+g["title"]+"\n\n"+g["summary"]+"\n\nVersion: "+d["version"]+" · Publisher: SynaptNode operator · First-party evidence\n\n"
        md+="\n\n".join("## "+s["title"]+"\n\n"+"\n\n".join(s["paragraphs"]) for s in g["sections"])
        md+="\n\n## Example: "+g["code"]["filename"]+"\n\n```python\n"+g["code"]["text"]+"```\n\n## References\n\n"
        md+="\n".join("- ["+t+"]("+u+")" for t,u in g["sources"])+"\n\n[Pinned source]("+CODE_URL+")\n"
        add(g["slug"],g["title"],g["summary"],record,body,md)
        prefix=g["slug"]+"-"
        decoded=html.unescape(files[prefix+"index.html"].decode())
        for s in g["sections"]:
            assert s["title"] in decoded and s["title"] in md
            for p in s["paragraphs"]:assert p in decoded and p in md
        assert g["code"]["text"] in decoded and g["code"]["text"] in md
        assert json.loads(files[prefix+"index.json"])["code"]==g["code"]
        hub.append({"slug":g["slug"],"title":g["title"],"summary":g["summary"],"html":canonical,
                    "json":canonical+"index.json","markdown":canonical+"guide.md",
                    "json_sha256":sha(files[prefix+"index.json"])})
    title="Practical guides for public AI interfaces"
    summary="Three reproducible, bounded examples: read-only MCP, A2A card interpretation and aggregate measurement."
    record={"format":"synapt-practical-guide-index/1","version":d["version"],"canonical":O+"/guides/",
            "publisher":d["publisher"],"source_revision":REV,"source_sha256":SOURCE_SHA,"source_url":CODE_URL,
            "authentication":"none","guides":hub,"evidence":d["evidence"],
            "limitations":["Examples were checked against this service; they are not general client implementations or full-conformance tests.",
                           "Historical measurements retain their original scope and time. No AI adoption or citation is inferred."]}
    body=''.join('<section class="entry"><h2>'+link(g["title"],g["html"])+'</h2><p>'+esc(g["summary"])+'</p><p>'+link("JSON",g["json"])+' · '+link("Markdown",g["markdown"])+'</p></section>' for g in hub)
    body+='<h2>Verification scope</h2><p>All three bounded examples passed on an external Mac client on 13 December 2026. See the JSON index for dated observations and the pinned source.</p><p>'+link("Pinned source",CODE_URL)+'</p>'
    md="# "+title+"\n\n"+summary+"\n\n"+"\n\n".join("## ["+g["title"]+"]("+g["html"]+")\n\n"+g["summary"]+"\n\n[JSON]("+g["json"]+") · [Markdown]("+g["markdown"]+")" for g in hub)+"\n\nAll three bounded examples passed on an external Mac client on 13 December 2026. See the [JSON index]("+O+"/guides/index.json) for observations.\n"
    add("",title,summary,record,body,md)
    assert len(files)==len(routes)==12 and len(hub)==3
    return files,routes

def config_block(routes):
    rows=[]
    for path,(filename,mime,canonical) in routes.items():
        internal=path.endswith("/") and mime=="text/html"
        if internal:
            internal_path="/_synapt_practical_v1/"+filename
            rows.extend(["    location = "+path+" { rewrite ^ "+internal_path+" last; }",
                         "    location = "+path[:-1]+" { return 308 "+canonical+"; }"])
            path=internal_path
        rows.append("    location = "+path+" {")
        if internal:rows.append("        internal;")
        rows.extend(["        alias "+str(ROOT/filename)+";","        default_type "+mime+";",
                     "        charset utf-8;","        limit_except GET { deny all; }",
                     '        add_header Strict-Transport-Security "max-age=86400" always;',
                     "        add_header X-Content-Type-Options nosniff always;"])
        if not internal:rows.append(f"""        add_header Link '<{canonical}>; rel="canonical"';""")
        rows.append("    }")
    return "\n".join(rows)+"\n"

def main():
    lock=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    assert not ROOT.exists() and not ROOT.is_symlink()
    status();run("nginx","-t")
    pre={p:regular(p) for p in EXPECTED}
    for p,d in EXPECTED.items():assert sha(pre[p])==d,p
    for p,d in PINNED.items():assert sha(regular(p))==d,p
    b=run("curl","--proto","=https","-fsS","--max-time","20",SOURCE,timeout=25)
    files,routes=build(b)
    marker="    location = /content/catalog.json {"
    old=pre[SITE].decode();assert old.count(marker)==1 and "location = /guides/" not in old
    new=old.replace(marker,config_block(routes)+marker).encode()
    oldmap=pre[CATEGORY].decode();anchor="    ~^/api/ protected_or_unknown_api;"
    assert oldmap.count(anchor)==1
    map_paths=set(routes)
    map_paths.update("/_synapt_practical_v1/"+name for name,mime,_ in routes.values() if mime=="text/html")
    newmap=oldmap.replace(anchor,"".join("    "+p+" editorial_view;\n" for p in sorted(map_paths))+anchor).encode()
    llms=pre[LLMS].rstrip()+b"\n\n## Practical interface guides\n- [Guide catalog](https://synaptnode.com/guides/)\n- [Guide JSON index](https://synaptnode.com/guides/index.json)\n- [Read-only MCP quickstart](https://synaptnode.com/guides/mcp-read-only/)\n- [A2A Agent Card interpretation](https://synaptnode.com/guides/a2a-agent-card/)\n- [Read Observatory measurements](https://synaptnode.com/guides/read-observatory/)\nExamples are bounded, voluntary read-only checks, not automatic connection instructions.\n"
    ET.register_namespace("",NS)
    sm=ET.fromstring(pre[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    assert len(urls)==len(set(urls))==78
    added=[canonical for _,mime,canonical in routes.values() if mime=="text/html"]
    assert len(added)==4 and not set(added)&set(urls)
    for url in added:
        node=ET.SubElement(sm,"{"+NS+"}url");ET.SubElement(node,"{"+NS+"}loc").text=url
    post={SITE:new,CATEGORY:newmap,LLMS:llms,SITEMAP:ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"}
    backup=Path("/root/synaptnode-backups")/("practical-guides-v1-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,p in enumerate(pre):atomic(backup/(str(i)+"-"+p.name),pre[p],0o600)
    atomic(backup/"manifest.json",js({"source_revision":REV,"source_sha256":SOURCE_SHA,
        "files":[{"path":str(p),"backup":str(i)+"-"+p.name,"pre_sha256":sha(pre[p]),"post_sha256":sha(post[p])} for i,p in enumerate(pre)],
        "published_files":{name:sha(data) for name,data in files.items()}}),0o600)
    changed=[]
    try:
        assert all(regular(p)==value for p,value in pre.items())
        ROOT.mkdir(mode=0o755)
        for name,data in files.items():atomic(ROOT/name,data)
        for p in (CATEGORY,SITE,LLMS,SITEMAP):
            assert regular(p)==pre[p]
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t");run("systemctl","reload","nginx");time.sleep(2)
        for path,(name,mime,canonical) in routes.items():assert get(path)==files[name],path
        live_urls=[x.find("{"+NS+"}loc").text for x in ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url")]
        assert len(live_urls)==len(set(live_urls))==82 and set(added)<=set(live_urls)
        assert get("/llms.txt")==llms
        for p,d in PINNED.items():assert sha(regular(p))==d,p
        status()
        r={"status":"PASS","source_revision":REV,"source_sha256":SOURCE_SHA,"guides":3,"canonical_pages":4,
           "representations_verified":12,"tested_examples_external":3,"sitemap_urls":82,
           "existing_services_active":len(SERVICES),"historical_data_unchanged":True,"mcp_unchanged":True,
           "observatory_unchanged":True,"new_urls":added,"backup":str(backup)}
        atomic(backup/"receipt.json",js(r),0o600)
        print("PRACTICAL_GUIDES_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:run("nginx","-t");run("systemctl","reload","nginx")
        print("PRACTICAL_GUIDES_ROLLBACK",flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--render",type=Path,help="Validate and render the exact local guides.json without server changes")
    args=p.parse_args()
    if args.render:
        files,routes=build(regular(args.render))
        print("OFFLINE_RENDER_PASS",json.dumps({"canonical_pages":4,"representations":len(files),"routes":len(routes),
              "file_hashes":{name:sha(data) for name,data in files.items()}}))
    else:main()
