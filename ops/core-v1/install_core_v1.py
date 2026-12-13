#!/usr/bin/env python3
"""Verify and install the pinned SynaptCore V1 candidate on the existing SynaptNode host."""
import argparse, datetime, hashlib, json, os, re, shutil, stat, subprocess, sys, tempfile, time, urllib.request, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

ARCHIVE_SHA="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f"
MANIFEST_SHA="23a721d4e249277cf1d519e2c297fcaed35034037cbcd9edc1d2ea6084f6789c"
BASE=Path("/opt/synaptnode/mcp-discovery")
PUBLIC=Path("/var/www/synaptnode-core-v1")
GUIDES=Path("/var/www/synaptnode-practical-guides-v1")
CITATION=Path("/var/www/synaptnode-citation-kit-v1")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
PY=BASE/"venv/bin/python"
SVC="synaptnode-discovery-mcp.service"
SERVICES=("nginx","synaptnode.service",SVC,"synaptnode-discovery-a2a.service","synaptnode-guest-trial.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
OLD_KNOWLEDGE="d21c647dc2377935e0e4b5dcf98ab84daef9d4248e1fcf68d28a9fbb0ea66a28"
REF_KNOWLEDGE="b0b6da6ce0aeb4e1e5090bf258b941754e8dc75bceebf6d3cd31fc3913335299"
OLD_MAIN="fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966"
ORIGIN="https://synaptnode.com"
NS="http://www.sitemaps.org/schemas/sitemap/0.9"

def need(ok,message):
    if not ok:raise RuntimeError(message)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file: "+str(p))
    return p.read_bytes()
def run(*a,timeout=60,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def allowed(name):
    if name in ("package-manifest.json","synapt_core.py","test_core.py","knowledge_tools.original.py","test_browser.js"):return True
    if name in ("runtime/"+x for x in ("knowledge_tools.py","reference_docs.py","synapt_core.py","test_reference_docs.py","verify_reference_docs.py","test_knowledge_tools.py","test_mcp_core_live.py")):return True
    return re.fullmatch(r"public/(?:atlas/index\.(?:html|json)|proof/(?:[a-z0-9-]+/)?index\.(?:html|json)|unified-search/(?:index\.(?:html|json)|search\.js|catalog/(?:manifest\.json|(?:venue|service|directory|knowledge|proof)-[0-9]{3}\.jsonl)))",name) is not None
def extract(archive,dest):
    need(sha(regular(archive))==ARCHIVE_SHA,"Archive SHA-256 mismatch")
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        need(len(names)==len(set(names))<=100 and sum(i.file_size for i in infos)<=4000000,"Archive limits")
        for i in infos:
            p=PurePosixPath(i.filename)
            need(allowed(i.filename) and not p.is_absolute() and ".." not in p.parts and not i.is_dir(),"Unexpected archive member")
            need(stat.S_IFMT(i.external_attr>>16)==stat.S_IFREG,"Non-regular archive member")
        manifest=z.read("package-manifest.json")
        need(sha(manifest)==MANIFEST_SHA,"Package manifest mismatch")
        m=json.loads(manifest)
        need(m.get("format")=="synapt-core-package/1" and set(names)==set(m["files"])|{"package-manifest.json"},"Package file set mismatch")
        for name,meta in m["files"].items():
            b=z.read(name);need(len(b)==meta["bytes"] and sha(b)==meta["sha256"],"Package digest mismatch: "+name)
            p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    return m

def atomic(path,data,mode=0o644):
    st=path.stat() if path.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synaptcore-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def receipt(path,d):atomic(path,(json.dumps(d,sort_keys=True,indent=2)+"\n").encode(),0o600)
def routes(stage):
    out={}
    for f in sorted((stage/"public").rglob("*")):
        if not f.is_file():continue
        rel=f.relative_to(stage/"public").as_posix()
        route="/"+rel
        if rel.endswith("/index.html"):route=route[:-len("index.html")]
        mime={"html":"text/html","json":"application/json","js":"application/javascript","jsonl":"application/x-ndjson"}[rel.rsplit(".",1)[-1]]
        out[route]=(rel,mime)
    need(len(out)==32,"Unexpected public route count")
    return out
def render_config(route_map):
    lines=[]
    for route,(rel,mime) in route_map.items():
        internal=mime=="text/html"
        dest="/_synapt_core_v1/"+rel if internal else route
        if internal:
            lines+=["    location = "+route+" { rewrite ^ "+dest+" last; }","    location = "+route[:-1]+" { return 308 "+ORIGIN+route+"; }"]
        lines+=["    location = "+dest+" {"]
        if internal:lines+=["        internal;"]
        lines+=["        alias "+str(PUBLIC/rel)+";","        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }",
                '        add_header Strict-Transport-Security "max-age=86400" always;',
                "        add_header X-Content-Type-Options nosniff always;",
                "        add_header Content-Security-Policy \"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'\" always;",
                "    }"]
    return "\n".join(lines)+"\n"
def status():
    for svc in SERVICES:run("systemctl","is-active","--quiet",svc)
def live_get(route,cap):
    req=urllib.request.Request(ORIGIN+route,headers={"User-Agent":"SynaptNode-Stats-Test/core-v1","Accept":"*/*"})
    with urllib.request.urlopen(req,timeout=15) as r:
        need(r.status==200,"Live response status");b=r.read(cap+1);need(len(b)<=cap,"Unexpected response size");return b
def install(stage):
    import fcntl
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong deployment host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    status();run("nginx","-t")
    need(not PUBLIC.exists() and not PUBLIC.is_symlink(),"Target already exists")
    need(sha(regular(BASE/"synapt_mcp.py"))==OLD_MAIN,"MCP entrypoint changed; rebase required")
    old_module=regular(BASE/"knowledge_tools.py")
    need(sha(old_module) in (OLD_KNOWLEDGE,REF_KNOWLEDGE),"Installed knowledge module changed; rebase required")
    ref=BASE/"reference_docs.py";core=BASE/"synapt_core.py"
    if ref.exists():need(regular(ref)==regular(stage/"runtime/reference_docs.py"),"Reference module changed")
    need(not core.exists() and not core.is_symlink(),"Core module already installed")
    # Full component tests with the existing service interpreter and exact deployed public inputs.
    subprocess.run([str(PY),"-B",str(stage/"runtime/test_knowledge_tools.py")],check=True,timeout=60)
    subprocess.run([str(PY),"-B",str(stage/"runtime/verify_reference_docs.py"),"--base-file",str(stage/"knowledge_tools.original.py"),"--guide-root",str(GUIDES),"--citation-root",str(CITATION)],check=True,timeout=60)
    subprocess.run([str(PY),"-B",str(stage/"test_core.py")],check=True,timeout=60)
    route_map=routes(stage)
    pre={p:regular(p) for p in (SITE,CATEGORY,LLMS,SITEMAP,BASE/"knowledge_tools.py")}
    pre[ref]=regular(ref) if ref.exists() else None;pre[core]=None
    old=pre[SITE].decode();anchor="    location = /content/catalog.json {"
    need(old.count(anchor)==1 and "location = /atlas/" not in old and "location = /proof/" not in old and "location = /unified-search/" not in old,"Existing route conflict")
    newsite=old.replace(anchor,render_config(route_map)+anchor).encode()
    oldmap=pre[CATEGORY].decode();anchor="    ~^/api/ protected_or_unknown_api;"
    need(oldmap.count(anchor)==1,"Category map changed")
    map_paths=set(route_map)
    for route,(rel,mime) in route_map.items():
        if mime=="text/html":map_paths.add("/_synapt_core_v1/"+rel)
    newmap=oldmap.replace(anchor,"".join("    "+p+" editorial_view;\n" for p in sorted(map_paths))+anchor).encode()
    need(b"/unified-search/" not in pre[LLMS],"LLMS already has core links")
    llms=pre[LLMS].rstrip()+b"\n\n## Unified public discovery\n- [SynaptAtlas](https://synaptnode.com/atlas/)\n- [Unified search](https://synaptnode.com/unified-search/)\n- [SynaptProof](https://synaptnode.com/proof/)\n- [Pinned catalog](https://synaptnode.com/unified-search/catalog/manifest.json)\nExternal records are descriptive references, not verified or recommended tools. Search does not contact listed providers.\n"
    ET.register_namespace("",NS);sm=ET.fromstring(pre[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    added=[ORIGIN+r for r,(_,mime) in route_map.items() if mime=="text/html"]
    need(len(urls)==len(set(urls)) and not set(added)&set(urls) and len(added)==6,"Sitemap conflict")
    for u in added:ET.SubElement(ET.SubElement(sm,"{"+NS+"}url"),"{"+NS+"}loc").text=u
    post={SITE:newsite,CATEGORY:newmap,LLMS:llms,SITEMAP:ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n",
          BASE/"knowledge_tools.py":regular(stage/"runtime/knowledge_tools.py"),ref:regular(stage/"runtime/reference_docs.py"),core:regular(stage/"runtime/synapt_core.py")}
    unit=run("systemctl","cat",SVC)
    backup=Path("/root/synaptnode-backups")/("core-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    receipt(backup/"manifest.json",{"archive_sha256":ARCHIVE_SHA,"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(PUBLIC),"service_unit_sha256":sha(unit)})
    changed=[];made_public=False
    try:
        for p,b in pre.items():need((regular(p) if p.exists() else None)==b,"Concurrent file change")
        temp=Path(tempfile.mkdtemp(prefix=".synaptcore-",dir=PUBLIC.parent))
        try:
            shutil.copytree(stage/"public",temp/"public")
            os.replace(temp/"public",PUBLIC);made_public=True
        finally:shutil.rmtree(temp)
        for p in (ref,core,BASE/"knowledge_tools.py",CATEGORY,SITE,LLMS,SITEMAP):
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change")
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC);time.sleep(2);status()
        for route,(rel,mime) in route_map.items():
            b=regular(stage/"public"/rel);need(live_get(route,len(b))==b,"Public readback mismatch "+route)
        subprocess.run([str(PY),"-B",str(stage/"runtime/test_mcp_core_live.py")],check=True,timeout=180)
        need(run("systemctl","cat",SVC)==unit,"Service definition changed")
        need(sha(regular(BASE/"synapt_mcp.py"))==OLD_MAIN,"MCP entrypoint changed")
        status()
        r={"status":"PASS","public_files":32,"canonical_pages":6,"mcp_tools":16,"backup":str(backup),"archive_sha256":ARCHIVE_SHA,"guest_database_modified":False,"registry_modified":False}
        receipt(backup/"receipt.json",r);print("SYNAPTCORE_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:
            run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC)
        # Keep the new public directory as a rollback artifact; no active routes remain.
        print("SYNAPTCORE_ROLLBACK",str(backup),"public_artifact_retained",made_public,flush=True);raise

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("archive",type=Path);parser.add_argument("--apply",action="store_true");a=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="synaptcore-package-") as directory:
        stage=Path(directory);m=extract(a.archive,stage)
        subprocess.run([sys.executable,"-B",str(stage/"test_core.py")],check=True,timeout=60)
        route_map=routes(stage);need(len(render_config(route_map))>0,"Empty route config")
        print("PACKAGE_CHECK_PASS",len(m["files"]),"files",len(route_map),"routes",flush=True)
        if a.apply:install(stage)
if __name__=="__main__":main()
