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

OBS=Path("/opt/synaptnode/ops-v1/observatory-live-v1")
METRIC_FILES={
    BASE/"mcp_telemetry.py":"f91dc238c9765882d4ef96e4758a3884268bc269b95e4fbe52df214da07c96ef",
    BASE/"test_mcp_telemetry.py":"cd07d092ede876e88fb0f5b0208d1ac19c51cc82f90ba19be30d08cddffda77d",
    BASE/"report_mcp_telemetry.py":"59fc95365907d68dadb82b1effccabb17e33f3a90395658204485c2ba7737301",
    BASE/"test_report_mcp_telemetry.py":"5c8010a0b0d3b5ae403806e2cdafda91a6877f80aee122857a0686279788967c",
    OBS/"observatory_sources.py":"fbb2d639fe874f24f632902ed6c8bd063c8a679641d1e308f03c132353e78ab5",
    OBS/"test_observatory_sources.py":"e296553189c4ee60fa028fbfb99e2167a944c5ddacb1c60d4cfb0c40e3ac848c",
}
def extend_metrics(stage):
    raw={p:regular(p) for p in METRIC_FILES}
    for p,b in raw.items():need(sha(b)==METRIC_FILES[p],"Metrics preimage changed: "+str(p))
    telemetry=BASE/"mcp_telemetry.py"; observer=OBS/"observatory_sources.py"
    def replace_one(data,before,after):
        need(data.count(before)==1,"Expected exact allowlist anchor")
        return data.replace(before,after)
    post={
        telemetry:replace_one(raw[telemetry],
            b'    "get_observatory_snapshot", "get_compatibility_report",\n})',
            b'    "get_observatory_snapshot", "get_compatibility_report",\n    "search_synapt", "get_synapt_record",\n})'),
        observer:replace_one(raw[observer],
            b'    "get_observatory_snapshot", "get_compatibility_report", "unknown",',
            b'    "get_observatory_snapshot", "get_compatibility_report", "search_synapt", "get_synapt_record", "unknown",'),
    }
    tests=stage/"metrics-tests";tests.mkdir()
    for p,b in raw.items():(tests/p.name).write_bytes(post.get(p,b))
    for name in ("test_mcp_telemetry.py","test_report_mcp_telemetry.py","test_observatory_sources.py"):
        subprocess.run([str(PY),"-B",str(tests/name)],cwd=tests,check=True,timeout=60)
    test="""from types import SimpleNamespace
from mcp import types
from mcp_telemetry import KNOWN, category, install_mcp_telemetry
from report_mcp_telemetry import parse
from observatory_sources import TOOLS, project_mcp
from test_observatory_sources import mcp, NOW
from copy import deepcopy
assert len(KNOWN)==16 and set(TOOLS)==set(KNOWN)|{'unknown'}
async def handler(request): return None
def mock(names):
    return SimpleNamespace(_mcp_server=SimpleNamespace(request_handlers={types.CallToolRequest:handler}),_tool_manager=SimpleNamespace(list_tools=lambda:[SimpleNamespace(name=n) for n in names]))
install_mcp_telemetry(mock(KNOWN))
for names in (KNOWN-{'search_synapt'},KNOWN|{'unreviewed_tool'}):
    try:install_mcp_telemetry(mock(names))
    except RuntimeError as e:assert str(e)=='MCP telemetry tool allowlist needs review'
    else:raise AssertionError('Fail closed contract lost')
for name in ('search_synapt','get_synapt_record'):
    assert category(name)==name
    assert parse('SYNAPT_MCP_METRIC_V1 '+name+' ok test lt10ms')==(name,'ok','test','lt10ms')
    r=deepcopy(mcp());r['tools'][name]=r['tools'].pop('get_public_links')
    v=project_mcp(r,NOW)
    assert v['available'] and v['tools'][name]['test']['calls']==1
assert category('unreviewed_tool')=='unknown'
assert parse('SYNAPT_MCP_METRIC_V1 unreviewed_tool ok test lt10ms') is None
print('EXACT_SIXTEEN_TOOL_TELEMETRY_AND_FAIL_CLOSED_PASS')
"""
    (tests/"test_new_tools.py").write_text(test)
    subprocess.run([str(PY),"-B",str(tests/"test_new_tools.py")],cwd=tests,check=True,timeout=60)
    return {p:raw[p] for p in post},post
def retained_public_matches(stage):
    if not PUBLIC.exists():
        need(not PUBLIC.is_symlink(),"Unexpected public symlink")
        return False
    need(PUBLIC.is_dir() and not PUBLIC.is_symlink(),"Invalid retained public root")
    expected={p.relative_to(stage/"public").as_posix():p for p in (stage/"public").rglob("*") if p.is_file()}
    actual={}
    for p in PUBLIC.rglob("*"):
        need(not p.is_symlink() and (p.is_dir() or p.is_file()),"Unexpected retained path")
        if p.is_file():actual[p.relative_to(PUBLIC).as_posix()]=p
    need(set(actual)==set(expected) and all(regular(actual[n])==regular(expected[n]) for n in expected),"Retained rollback root differs; stop")
    print("RETAINED_PUBLIC_ROOT_EXACT_MATCH",len(actual),flush=True)
    return True
def refresh_metrics():
    run("systemctl","start","synaptnode-observatory-live.service",timeout=75)
    need(run("systemctl","show","synaptnode-observatory-live.service","-p","Result","--value").strip()==b"success","Observatory refresh failed")
    v=json.loads(live_get("/observatory/live.json",250000))
    m=v["mcp_tool_usage"]
    need(m["available"] and len(m["tools"])==17,"Observatory 16+unknown contract not met")
    for name in ("search_synapt","get_synapt_record"):
        need(m["tools"][name]["test"]["outcomes"]["ok"]>=1,"Missing test metric: "+name)
    return v["measured_utc"]

def install(stage):
    import fcntl
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong deployment host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    status();run("nginx","-t")
    reuse_public=retained_public_matches(stage)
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
    metric_pre,metric_post=extend_metrics(stage)
    route_map=routes(stage)
    pre={p:regular(p) for p in (SITE,CATEGORY,LLMS,SITEMAP,BASE/"knowledge_tools.py")}
    pre[ref]=regular(ref) if ref.exists() else None;pre[core]=None
    pre.update(metric_pre)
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
    post.update(metric_post)
    unit=run("systemctl","cat",SVC)
    backup=Path("/root/synaptnode-backups")/("core-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    receipt(backup/"manifest.json",{"archive_sha256":ARCHIVE_SHA,"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(PUBLIC),"service_unit_sha256":sha(unit)})
    changed=[];made_public=False
    try:
        for p,b in pre.items():need((regular(p) if p.exists() else None)==b,"Concurrent file change")
        if reuse_public:
            need(retained_public_matches(stage),"Retained root changed")
        else:
            temp=Path(tempfile.mkdtemp(prefix=".synaptcore-",dir=PUBLIC.parent))
            try:
                shutil.copytree(stage/"public",temp/"public")
                os.replace(temp/"public",PUBLIC);made_public=True
            finally:shutil.rmtree(temp)
        for p in (ref,core,BASE/"knowledge_tools.py",*metric_post,CATEGORY,SITE,LLMS,SITEMAP):
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change")
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC);time.sleep(2);status()
        for route,(rel,mime) in route_map.items():
            b=regular(stage/"public"/rel);need(live_get(route,len(b))==b,"Public readback mismatch "+route)
        subprocess.run([str(PY),"-B",str(stage/"runtime/test_mcp_core_live.py")],check=True,timeout=180)
        observed_utc=refresh_metrics()
        need(run("systemctl","cat",SVC)==unit,"Service definition changed")
        need(sha(regular(BASE/"synapt_mcp.py"))==OLD_MAIN,"MCP entrypoint changed")
        status()
        r={"status":"PASS","public_files":32,"canonical_pages":6,"mcp_tools":16,"backup":str(backup),"archive_sha256":ARCHIVE_SHA,"guest_database_modified":False,"registry_modified":False,"telemetry_allowlist_reviewed":True,"observatory_refreshed_utc":observed_utc,"reused_exact_rollback_root":reuse_public}
        receipt(backup/"receipt.json",r);print("SYNAPTCORE_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:
            run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC)
            try:run("systemctl","start","synaptnode-observatory-live.service",timeout=75)
            except Exception:print("OBSERVATORY_REFRESH_REVIEW_REQUIRED",flush=True)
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
