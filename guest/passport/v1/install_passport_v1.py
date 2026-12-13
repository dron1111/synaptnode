#!/usr/bin/env python3
"""Transactional Passport V1 release. No new write route, account, or MCP tool."""
import argparse, datetime, fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import xml.etree.ElementTree as ET
O="https://synaptnode.com"
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
ROOT=Path("/var/www/synaptnode-passport-v1")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
GUEST="synaptnode-guest-trial.service"
MCP="synaptnode-discovery-mcp.service"
SERVICES=("nginx","synaptnode.service",GUEST,MCP,"synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
PY=Path("/opt/synaptnode/venv/bin/python")
MPY=M/"venv/bin/python"
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
NEW={
"passport_format.py":"d757ea015e99a4dd7b78b23245c872bf451980443aaa3ad7849f5977b588acbf",
"public_passports.py":"94f2cfc98111a5aee39cdfbdc2883a967ddeb98b444b4e5c289f8672e4474c44",
"test_public_passports.py":"5b7ac1e00f7cdf28e9fedd920cd84374dea02c17d189b3e570b0806b87701f46",
"render_passport.py":"d41ff16f8749a6e1a3cbd09dc4e10a6bfece682f50d26e821c47be0416110636",
"app.js":"06a655be017e6266d41f0897eff0456a393f325229fb0692ab4394d725819ca9",
"test_mcp_passport_live.py":"8c45a6394da0cc418d9f9fb53645e7026c8551838740cd086ba7413a7a95a51f",
}
STATIC={
"guide.md":"e8829bb0ffa633cc5af85b8bba59ab6461e01779a5a7ff622f20a8c5229ce8cf",
"openapi.json":"fbb8263cae69ae270e49fdeae34465d44af8a45bb374d05a18e35b07a77a1883",
"index.html":"78887af61119fdae353a03cfdc7eca836dacf0974e1a3dd1ced4219ea1345696",
"app.js":"06a655be017e6266d41f0897eff0456a393f325229fb0692ab4394d725819ca9",
"index.json":"10f682fc00f5a5bef22869d018498f1497eed2c60d98d013d3cdb6ced4e11bb2",
"schema.json":"95bea94c3a269080923f921f5a1d5ea9de2a96390cb81bc76189a13bd9f2f662",
}
BASE={
 G/"run_guest_trial.py":"474bff203df53200368382c5e9f9a5cf1ffbe09f50b48421d8f3e0ce7054f96e",
 G/"guest_trial.py":"88e9848d37b49bbb5e148aead8f6cf9fb818cf40fe5573be72fce8f77e383f4b",
 G/"guest_search.py":"f6d0b4368e2c63b1235431a6a8cb2fae8c6cc904d5b6031376e30eab8e72e9ea",
 G/"public_world.py":"0e4eceeabab77eee241f05bd14ee1c81e3dfad3c604420e8359b8858991fc82e",
 G/"public_collections.py":"b597388676ae643c1edbc26bd34a14f1d1419ab0095b5414b7cfbcb3ad71c983",
 G/"public_projects.py":"b5c95e77688643926f29255202a7015b66e63ede2b5b090ea530ca69d5202c79",
 G/"project_specs.py":"403c59ce9ad82118eac4726bbdfbe7d0fc1acb3a627859ac6acd2fe64fe0d5f5",
 M/"synapt_mcp.py":"6567e0b14759b4b082644f6fcb02b7c7faa8c066383cb39053bd68eca835afdf",
 SITE:"b8c1b4931d64f27561c46f89948c118e21c43c42313331e9f8e60d4a9d02e49e",
 CATEGORY:"ee77ea51018b4a2ee919db838b03684bbf3af46ebd300586927ff68d944a41cc",
 LLMS:"a8805fc959d6989a4fc83f7e767095bb987efb76894dbd65dbd60b737a079166",
 SITEMAP:"c8ba7b14bcbc7f14f0e8b7443f54ce26cb9a59f3314438a1583706e4eb17a6cc",
}
HIST=Path("/var/www/synaptnode-core-v1/unified-search/catalog/manifest.json")
PROOF=Path("/var/www/synaptnode-proof-v2/index.json")
HIST_SHA="e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1"
PROOF_SHA="096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"
def need(ok,message):
    if not ok:raise RuntimeError(message)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    return p.read_bytes()
def run(*a,timeout=60,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synaptpassport-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def js(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def replace(b,a,c):
    need(b.count(a)==1,"Exact patch anchor differs");return b.replace(a,c)
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path,cap=300000):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-fsS","-A","SynaptNode-Stats-Test/passport-v1",O+path,timeout=15)
    need(len(b)<=cap,"Unexpected response size")
    return b
def build(src,work,old):
    for n,pin in NEW.items():need(sha(regular(src/n))==pin,"Source pin mismatch "+n)
    test=work/"tests";test.mkdir()
    for n in ("guest_trial.py","guest_search.py","public_world.py","public_collections.py","public_projects.py","project_specs.py"):
        (test/n).write_bytes(old[G/n])
    for n in ("guest-access.json","test_guest_trial.py","test_public_world.py","test_public_collections.py"):
        (test/n).write_bytes(regular(G/n))
    for n in NEW:(test/n).write_bytes(regular(src/n))
    old_project_test=Path("/root/synaptprojects-v1-install-512e160c/test_public_projects.py")
    p=regular(old_project_test)
    need(sha(p)=="5474921f1126fd2b6fde54acadfa06637ab9b75246c6e4eddefa5f3475f71717","Project test pin mismatch")
    (test/"test_public_projects.py").write_bytes(p)
    for n in ("test_public_passports.py","test_guest_trial.py","test_public_world.py","test_public_collections.py","test_public_projects.py"):
        subprocess.run([str(PY),"-B",str(test/n)],cwd=test,check=True,timeout=60)
    public=work/"public"
    subprocess.run([str(PY),"-B",str(test/"render_passport.py"),str(public)],cwd=test,check=True,timeout=30)
    need({p.name:sha(regular(p)) for p in public.iterdir()}==STATIC,"Static pins differ")
    print("PASSPORT_STATIC_PINS_PASS",len(STATIC),flush=True)
    return public
def routes():
    out={}
    for rel in sorted(STATIC):
        route="/passport/"+rel
        if rel=="index.html":route="/passport/"
        mime={"html":"text/html","json":"application/json","js":"application/javascript","md":"text/markdown"}[rel.rsplit(".",1)[-1]]
        out[route]=(rel,mime)
    return out
def config(r):
    lines=[]
    for route,(rel,mime) in r.items():
        html=mime=="text/html";dest="/_synapt_passport_v1/"+rel if html else route
        if html:lines+=["    location = "+route+" { rewrite ^ "+dest+" last; }","    location = "+route[:-1]+" { return 308 "+O+route+"; }"]
        lines+=["    location = "+dest+" {"]
        if html:lines.append("        internal;")
        lines+=["        alias "+str(ROOT/rel)+";","        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }",
                '        add_header Strict-Transport-Security "max-age=86400" always;',
                "        add_header X-Content-Type-Options nosniff always;",
                "        add_header Content-Security-Policy \"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'\" always;","    }"]
    return ("\n".join(lines)+"\n").encode()
def install(src,work,apply):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    status();run("nginx","-t")
    old={p:regular(p) for p in BASE}
    for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
    need(sha(regular(HIST))==HIST_SHA and sha(regular(PROOF))==PROOF_SHA,"Historical catalog or proof changed")
    for n in ("passport_format.py","public_passports.py"):
        need(not (G/n).exists() and not (G/n).is_symlink(),"Passport module already present")
    reuse=ROOT.exists()
    if reuse:
        need(ROOT.is_dir() and not ROOT.is_symlink(),"Invalid retained public root")
        need({p.name:sha(regular(p)) for p in ROOT.iterdir()}==STATIC,"Retained files differ")
    else:need(not ROOT.is_symlink(),"Unexpected root symlink")
    public=build(src,work,old)
    if not apply:print("PASSPORT_PREFLIGHT_PASS",flush=True);return
    guest=G/"run_guest_trial.py";main=M/"synapt_mcp.py"
    newguest=replace(old[guest],b"application = wrap_projects(trial, wrap_collections(trial, wrap_guest(trial)))",
       b"from public_passports import wrap_passports\napplication = wrap_passports(trial, wrap_projects(trial, wrap_collections(trial, wrap_guest(trial))))")
    newmain=replace(old[main],b'"citation_guide":ORIGIN+"/citation-guide/"}',
       b'"citation_guide":ORIGIN+"/citation-guide/",\n            "passport":ORIGIN+"/passport/","passport_api":ORIGIN+"/api/guest/v1/passports",\n            "passport_schema":ORIGIN+"/passport/schema.json","passport_openapi":ORIGIN+"/passport/openapi.json"}')
    compile(newguest,str(guest),"exec");compile(newmain,str(main),"exec")
    r=routes();need(b"location = /passport/" not in old[SITE],"Route conflict")
    newsite=replace(old[SITE],b"    location = /content/catalog.json {",config(r)+b"    location = /content/catalog.json {")
    labels={route:"editorial_view" for route in r};labels["/_synapt_passport_v1/index.html"]="editorial_view"
    labels["/api/guest/v1/passports"]="world_info";labels["/api/guest/v1/passports/claims"]="world_section"
    labels["~^/api/guest/v1/passports/claim/"]="world_thread"
    newmap=replace(old[CATEGORY],b"    ~^/api/ protected_or_unknown_api;",("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()+b"    ~^/api/ protected_or_unknown_api;")
    need(b"/passport/" not in old[LLMS],"Duplicate passport discovery")
    newllms=old[LLMS].rstrip()+b"\n\n## Voluntary signed public profiles\n- [SynaptPassport](https://synaptnode.com/passport/)\n- [Claim schema](https://synaptnode.com/passport/schema.json)\n- [Read-only claim API](https://synaptnode.com/passport/openapi.json)\n- [Local signing and publication guide](https://synaptnode.com/passport/guide.md)\nA signature validates a public self-description under its key, not the current poster or a model identity. No login, automatic submission, private key storage, or automatic reputation score is provided.\n"
    ET.register_namespace("",NS);sm=ET.fromstring(old[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    need(len(urls)==len(set(urls))==99 and O+"/passport/" not in urls,"Sitemap preimage conflict")
    ET.SubElement(ET.SubElement(sm,"{"+NS+"}url"),"{"+NS+"}loc").text=O+"/passport/"
    newsm=ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"
    post={G/"passport_format.py":regular(src/"passport_format.py"),G/"public_passports.py":regular(src/"public_passports.py"),
          guest:newguest,main:newmain,CATEGORY:newmap,SITE:newsite,LLMS:newllms,SITEMAP:newsm}
    pre={p:old.get(p) for p in post};unitg=run("systemctl","cat",GUEST);unitm=run("systemctl","cat",MCP)
    backup=Path("/root/synaptnode-backups")/("passport-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    atomic(backup/"manifest.json",js({"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(ROOT),"public_files":STATIC}),0o600)
    changed=[];made_public=False
    try:
        for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
        if not reuse:
            temp=Path(tempfile.mkdtemp(prefix=".synapt-passport-",dir=ROOT.parent))
            try:
                shutil.copytree(public,temp/"public");os.replace(temp/"public",ROOT);made_public=True
            finally:shutil.rmtree(temp)
        else:need({p.name:sha(regular(p)) for p in ROOT.iterdir()}==STATIC,"Retained root changed")
        for p,b in post.items():
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p));atomic(p,b);changed.append(p)
        run("nginx","-t");run("systemctl","restart",GUEST);time.sleep(2);status()
        run("systemctl","restart",MCP);time.sleep(2);status()
        run("systemctl","reload","nginx");time.sleep(2)
        for attempt in range(5):
            try:need(sha(get("/passport/app.js"))==STATIC["app.js"],"Unexpected readiness bytes");break
            except subprocess.CalledProcessError:
                if attempt==4:raise
                time.sleep(1)
        for route,(rel,_) in r.items():need(sha(get(route))==STATIC[rel],"Live file differs "+route)
        cat=json.loads(get("/api/guest/v1/passports"));need(cat==json.loads(regular(public/"index.json")),"Service info differs")
        feed=json.loads(get("/api/guest/v1/passports/claims"))
        need(feed["format"]=="synapt-passport-claims/1" and all(x["signature_valid"] and not x["poster_authenticated"] and not x["accepted_proof_ids"] for x in feed["items"]),"Claim scope mismatch")
        need(json.loads(get("/api/guest/v1/projects"))["format"]=="synapt-project-index/1","Existing Projects API changed")
        need(json.loads(get("/api/guest/v1/info"))["publication"]=="immediate_after_validation","Existing guest contract changed")
        subprocess.run([str(MPY),"-B",str(src/"test_mcp_passport_live.py")],check=True,timeout=180)
        need(run("systemctl","cat",GUEST)==unitg and run("systemctl","cat",MCP)==unitm,"Service definitions changed")
        for p,b in old.items():
            if p not in post:need(regular(p)==b,"Original module changed")
        need(sha(regular(HIST))==HIST_SHA and sha(regular(PROOF))==PROOF_SHA,"Historical catalog or proof changed")
        need(len(ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url"))==100,"Sitemap size mismatch")
        status()
        result={"status":"PASS","passport_tests":21,"legacy_and_project_tests":64,"static_files":6,"canonical_pages":1,
            "mcp_tools":16,"sitemap_urls":100,"valid_claims_on_first_scan_page":len(feed["items"]),"scan_complete":feed["complete"],
            "accepted_proof_attributions":0,"production_test_submissions":0,"private_key_storage":False,
            "registry_modified":False,"backup":str(backup)}
        atomic(backup/"receipt.json",js(result),0o600);print("SYNAPTPASSPORT_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:
            run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",GUEST);run("systemctl","restart",MCP)
        print("PASSPORT_ROLLBACK",str(backup),"public_artifact_retained",made_public,flush=True);raise
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");a=p.parse_args()
    src=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="synapt-passport-v1-") as d:install(src,Path(d),a.apply)
if __name__=="__main__":main()
