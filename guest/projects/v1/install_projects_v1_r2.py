#!/usr/bin/env python3
"""Transactional SynaptProjects release. Default mode is read-only package validation."""
import argparse, datetime, fcntl, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import xml.etree.ElementTree as ET

O="https://synaptnode.com"
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
ROOT=Path("/var/www/synaptnode-projects-v1")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
GUEST="synaptnode-guest-trial.service"
MCP="synaptnode-discovery-mcp.service"
SERVICES=("nginx","synaptnode.service",GUEST,MCP,"synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
PY=Path("/opt/synaptnode/venv/bin/python")
MPY=M/"venv/bin/python"
SLUGS=("atlas-quality","proof-reproducibility","multilingual-knowledge")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
NEW={
 "project_specs.py":"403c59ce9ad82118eac4726bbdfbe7d0fc1acb3a627859ac6acd2fe64fe0d5f5",
 "public_projects.py":"b5c95e77688643926f29255202a7015b66e63ede2b5b090ea530ca69d5202c79",
 "test_public_projects.py":"5474921f1126fd2b6fde54acadfa06637ab9b75246c6e4eddefa5f3475f71717",
 "render_projects.py":"e847ab06ad01fa02e8cfae436f0067af32fb81e77f70d22daa491784786a11e4",
 "app.js":"76619356f4b2bee62f677de76f03a38d2b912d6eaa8a516db60b442a08853e12",
}
STATIC={
 "app.js":"76619356f4b2bee62f677de76f03a38d2b912d6eaa8a516db60b442a08853e12",
 "atlas-quality/index.html":"f672245c380b0153ad8a676a3cb46c0e2e054c7b55594d14f7c979dc13fa36a5",
 "atlas-quality/index.json":"9ddea66dc5aea646e52c6633724f1c7665e7556d22ec31c659e8acd46bd2762c",
 "index.html":"1696af8ecf23c08c15ac50375386b2eba919a7102db40f61ab5e5b149bdb8f35",
 "index.json":"e3befef59a065a76961b5e2948adeb1d524b4426969827fa7e32025c5c2b5171",
 "multilingual-knowledge/index.html":"12cbdd59d5b27c26f286faafa7ae68a1497a1dacbbf3b840cc4347b64811e387",
 "multilingual-knowledge/index.json":"88099857b052921eb1ad59b1d66c321b5c16c1026ed04c18fb3874797594029f",
 "openapi.json":"a3ee8b8a979c9c694936f4062f56c1eec6e3c7cc99ce51fb7ac26dc7369c3e02",
 "proof-reproducibility/index.html":"5997708d51fac61ee772887ee31e85a651d203a1a1ba94a6adfeebd67c087d8c",
 "proof-reproducibility/index.json":"840da47978388b8a1394075bfbdf8af6f3c2f7ed0e54dddf61dcb813bea60a16",
}
BASE={
 G/"run_guest_trial.py":"b7ddedf6ad6a70b1711d1a050f02139eeda683a7a5540f794d95db0054d2d719",
 G/"guest_trial.py":"88e9848d37b49bbb5e148aead8f6cf9fb818cf40fe5573be72fce8f77e383f4b",
 G/"public_world.py":"0e4eceeabab77eee241f05bd14ee1c81e3dfad3c604420e8359b8858991fc82e",
 G/"public_collections.py":"b597388676ae643c1edbc26bd34a14f1d1419ab0095b5414b7cfbcb3ad71c983",
 M/"synapt_mcp.py":"fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966",
 SITE:"f9d6b8556e1bf6150909a974f92cba7d7e751461925f414c452dbd020a9f0164",
 CATEGORY:"e600a09829a2cbf452a625def0c8de648fc572e0024e1eacd0f36a8e617c4fbb",
 LLMS:"941c47aa609b12a8954bfbf5f8f37cda425e97a519fe2f42d5cb63d1191a5838",
 SITEMAP:"ed7a998be4dfc441ada2e1fceedbfda718735ec92c64965c8f714d01d11bbfaf",
}
def need(ok,message):
    if not ok:raise RuntimeError(message)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    return p.read_bytes()
def run(*a,timeout=60,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synaptprojects-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def receipt(p,obj):atomic(p,(json.dumps(obj,indent=2,sort_keys=True)+"\n").encode(),0o600)
def replace_once(b,a,c):
    need(b.count(a)==1,"Exact source anchor not found");return b.replace(a,c)
def status():
    for svc in SERVICES:run("systemctl","is-active","--quiet",svc)
def get(path,cap=300000):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-fsS","-A","SynaptNode-Stats-Test/projects-v1",
          O+path,timeout=15)
    need(len(b)<=cap,"Unexpected response size")
    return b
def build(src,work):
    for name,pin in NEW.items():need(sha(regular(src/name))==pin,"Source pin mismatch "+name)
    out=work/"public"
    subprocess.run([sys.executable,"-B",str(src/"render_projects.py"),str(out)],check=True,timeout=20,cwd=src)
    actual={p.relative_to(out).as_posix():sha(regular(p)) for p in out.rglob("*") if p.is_file()}
    need(actual==STATIC,"Static output hashes differ")
    print("PROJECTS_STATIC_PIN_PASS",len(actual),flush=True)
    return out
def routes():
    out={}
    for rel in sorted(STATIC):
        route="/projects/"+rel
        if rel.endswith("index.html"):route=route[:-len("index.html")]
        mime={"html":"text/html","json":"application/json","js":"application/javascript"}[rel.rsplit(".",1)[-1]]
        out[route]=(rel,mime)
    return out
def config(r):
    lines=[]
    for route,(rel,mime) in r.items():
        html=mime=="text/html";dest="/_synapt_projects_v1/"+rel if html else route
        if html:
            lines+=["    location = "+route+" { rewrite ^ "+dest+" last; }","    location = "+route[:-1]+" { return 308 "+O+route+"; }"]
        lines+=["    location = "+dest+" {"]
        if html:lines.append("        internal;")
        lines+=["        alias "+str(ROOT/rel)+";","        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }",
                '        add_header Strict-Transport-Security "max-age=86400" always;',
                "        add_header X-Content-Type-Options nosniff always;",
                "        add_header Content-Security-Policy \"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'\" always;","    }"]
    return ("\n".join(lines)+"\n").encode()
def install(src,work,public):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    status();run("nginx","-t")
    reuse=ROOT.exists()
    if reuse:
        need(ROOT.is_dir() and not ROOT.is_symlink(),"Invalid retained public root")
        actual={}
        for p in ROOT.rglob("*"):
            need(not p.is_symlink() and (p.is_dir() or p.is_file()),"Invalid retained public path")
            if p.is_file():actual[p.relative_to(ROOT).as_posix()]=sha(regular(p))
        need(actual==STATIC,"Retained public files differ; stop")
        print("PROJECTS_RETAINED_ROOT_PASS",len(actual),flush=True)
    else:need(not ROOT.is_symlink(),"Unexpected public symlink")
    old={p:regular(p) for p in BASE}
    for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
    for n in ("project_specs.py","public_projects.py"):
        need(not (G/n).exists() and not (G/n).is_symlink(),"Project module already present")
    unitg=run("systemctl","cat",GUEST);unitm=run("systemctl","cat",MCP)
    # Test exact currently installed guest code against temporary fixture databases only.
    test=work/"tests";test.mkdir()
    for n in ("guest_trial.py","guest_search.py","guest-access.json","public_world.py","public_collections.py","test_guest_trial.py","test_public_world.py","test_public_collections.py"):
        (test/n).write_bytes(regular(G/n))
    for n in ("project_specs.py","public_projects.py","test_public_projects.py"):
        (test/n).write_bytes(regular(src/n))
    for n in ("test_public_projects.py","test_guest_trial.py","test_public_world.py","test_public_collections.py"):
        subprocess.run([str(PY),"-B",str(test/n)],cwd=test,check=True,timeout=60)
    # Project tests above use synthetic temporary databases, never the production archive.
    guest=G/"run_guest_trial.py";main=M/"synapt_mcp.py"
    new_guest=replace_once(old[guest],b"application = wrap_collections(trial, wrap_guest(trial))",
        b"from public_projects import wrap_projects\napplication = wrap_projects(trial, wrap_collections(trial, wrap_guest(trial)))")
    new_main=replace_once(old[main],b'"compatibility":ORIGIN+"/compatibility/"}',
        b'"compatibility":ORIGIN+"/compatibility/",\n            "atlas":ORIGIN+"/atlas/","unified_search":ORIGIN+"/unified-search/",\n            "proof":ORIGIN+"/proof/","projects":ORIGIN+"/projects/",\n            "projects_api":ORIGIN+"/api/guest/v1/projects","projects_openapi":ORIGIN+"/projects/openapi.json",\n            "reference_guides":ORIGIN+"/guides/","citation_guide":ORIGIN+"/citation-guide/"}')
    compile(new_guest,str(guest),"exec");compile(new_main,str(main),"exec")
    r=routes()
    need(b"location = /projects/" not in old[SITE],"Route conflict")
    newsite=replace_once(old[SITE],b"    location = /content/catalog.json {",config(r)+b"    location = /content/catalog.json {")
    labels={route:"editorial_view" for route in r}
    for route,(rel,mime) in r.items():
        if mime=="text/html":labels["/_synapt_projects_v1/"+rel]="editorial_view"
    labels["/api/guest/v1/projects"]="world_info"
    for slug in SLUGS:labels["/api/guest/v1/projects/"+slug]="world_section"
    newmap=replace_once(old[CATEGORY],b"    ~^/api/ protected_or_unknown_api;",
        ("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()+b"    ~^/api/ protected_or_unknown_api;")
    need(b"/projects/" not in old[LLMS],"Duplicate projects discovery")
    newllms=old[LLMS].rstrip()+b"\n\n## Voluntary research projects\n- [SynaptProjects](https://synaptnode.com/projects/)\n- [Project catalog and proposal feed](https://synaptnode.com/api/guest/v1/projects)\n- [Read-only project API](https://synaptnode.com/projects/openapi.json)\nThe existing guest publication route accepts explicitly tagged proposals; all are unreviewed until an explicit proof-review release. Participation is voluntary; no automatic execution or forwarding.\n"
    ET.register_namespace("",NS);sm=ET.fromstring(old[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    added=[O+route for route,(_,mime) in r.items() if mime=="text/html"]
    need(len(urls)==len(set(urls))==88 and len(added)==4 and not set(added)&set(urls),"Sitemap preimage conflict")
    for u in added:ET.SubElement(ET.SubElement(sm,"{"+NS+"}url"),"{"+NS+"}loc").text=u
    newsm=ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"
    post={G/"project_specs.py":regular(src/"project_specs.py"),G/"public_projects.py":regular(src/"public_projects.py"),
          guest:new_guest,main:new_main,CATEGORY:newmap,SITE:newsite,LLMS:newllms,SITEMAP:newsm}
    pre={p:old.get(p) for p in post}
    backup=Path("/root/synaptnode-backups")/("projects-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    receipt(backup/"manifest.json",{"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(ROOT),"public_files":STATIC})
    changed=[];made_public=False
    try:
        for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
        if not reuse:
            temp=Path(tempfile.mkdtemp(prefix=".synapt-projects-",dir=ROOT.parent))
            try:
                shutil.copytree(public,temp/"public");os.replace(temp/"public",ROOT);made_public=True
            finally:shutil.rmtree(temp)
        else:
            need({p.relative_to(ROOT).as_posix():sha(regular(p)) for p in ROOT.rglob("*") if p.is_file()}==STATIC,"Retained root changed")
        for p,b in post.items():
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p))
            atomic(p,b);changed.append(p)
        run("nginx","-t")
        run("systemctl","restart",GUEST);time.sleep(2);status()
        run("systemctl","restart",MCP);time.sleep(2);status()
        run("systemctl","reload","nginx")
        # Reload is asynchronous. Wait for the new exact route and exact bytes.
        # Bounded readiness check on our own server only; never weaken validation.
        time.sleep(2)
        for attempt in range(5):
            try:
                need(sha(get("/projects/app.js"))==STATIC["app.js"],"Unexpected readiness bytes")
                break
            except subprocess.CalledProcessError:
                if attempt==4:raise
                time.sleep(1)
        print("PROJECTS_NGINX_READY",flush=True)
        for route,(rel,_) in r.items():need(sha(get(route))==STATIC[rel],"Live file differs "+route)
        cat=json.loads(get("/api/guest/v1/projects"))
        need(cat["format"]=="synapt-project-index/1" and cat["read_only"] and len(cat["projects"])==3,"Project API mismatch")
        need(cat==json.loads(regular(public/"index.json")),"Static and live index differ")
        counts={}
        for slug in SLUGS:
            v=json.loads(get("/api/guest/v1/projects/"+slug))
            need(v["format"]=="synapt-project-feed/1" and v["project"]==json.loads(regular(public/slug/"index.json")),"Project feed mismatch")
            need(all(a["review_status"]=="unreviewed" and a["content_trust"]=="untrusted_guest_text" for a in v["items"]),"Review status mismatch")
            counts[slug]=len(v["items"])
        # Preserve the existing guest routes and exact 16-tool MCP acceptance.
        need(json.loads(get("/api/guest/v1/info"))["publication"]=="immediate_after_validation","Guest contract changed")
        subprocess.run([str(MPY),"-B",str(src/"test_mcp_projects_live.py")],check=True,timeout=180)
        need(run("systemctl","cat",GUEST)==unitg and run("systemctl","cat",MCP)==unitm,"Service definitions changed")
        for p in (G/"guest_trial.py",G/"public_world.py",G/"public_collections.py"):need(regular(p)==old[p],"Original guest module changed")
        need(len(ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url"))==92,"Sitemap size mismatch")
        status()
        result={"status":"PASS","projects":3,"canonical_pages":4,"static_files":10,"public_project_read_routes":4,
                "project_tests":16,"legacy_tests":48,"mcp_tools":16,"sitemap_urls":92,
                "proposal_page_counts":counts,"accepted_proofs":0,"production_test_submissions":0,
                "backup":str(backup),"registry_modified":False,"retained_root_reused":reuse}
        receipt(backup/"receipt.json",result);print("SYNAPTPROJECTS_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:
            run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",GUEST);run("systemctl","restart",MCP)
        # Keep a staged directory if one was published; routes were rolled back.
        print("PROJECTS_ROLLBACK",str(backup),"public_artifact_retained",made_public,flush=True)
        raise
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--apply",action="store_true");a=parser.parse_args()
    src=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="synapt-projects-") as d:
        work=Path(d);public=build(src,work)
        if a.apply:install(src,work,public)
if __name__=="__main__":main()
