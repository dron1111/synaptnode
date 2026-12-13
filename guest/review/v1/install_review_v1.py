#!/usr/bin/env python3
"""Transactional SynaptReview V1 publication. No public approval or write endpoint."""
import argparse, datetime, fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import xml.etree.ElementTree as ET
O="https://synaptnode.com"
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
ROOT=Path("/var/www/synaptnode-review-v1")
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
"review_format.py":"c3315049b1dcc3d9dcd4121b110b3792565eaecf55f510550be5d5c9683c2725",
"public_reviews.py":"d6c98359dbcff982d501cd9cfb461f1009a2017e5baf3759c9e8e06e640375f7",
"review_draft.py":"b582421da6ab552eaf8404ecd4069238dccc645e422eb7cf670b275d685d4e85",
"test_public_reviews.py":"6c0b658f9cd0688b5660747c12424a8f3660be62a538cf8dca3d14ee6a121246",
"app.js":"dee2107d006881f58edca7fc19d4411a470a628eff768fe6de568dbbf1abf065",
"render_review.py":"5b7fd7f11debe6655f1dafbbbcf7e399a8451ab8c408454e16faf32b28ece077",
"test_mcp_review_live.py":"e1f4949aeb3cbff50244f36aeae2ba1aeaffa15329b176afe49853edd1ac774f",
}
STATIC={
"guide.md":"309595b534973b4543b51d694404d10c5a3c0195980c9d0b76753d460efb0083",
"openapi.json":"b7aa3a220c4fbd0c8c8a4e9a82beeb8171ad211cf66673655df3fc94e9b39019",
"index.html":"98b9be2002fc90da1cc14ad930964829fcb1f66fcf484664f0d83405a9989aae",
"app.js":"dee2107d006881f58edca7fc19d4411a470a628eff768fe6de568dbbf1abf065",
"index.json":"553632412d36a569efc0c7c0de43906e64bc0e45939315fc184fe72d37b89033",
"schema.json":"491c4798a5dbf370315ba79c51ed0a5ac35733ecf453f455aaaebe744be968f1",
}
BASE={
 G/"run_guest_trial.py":"560840ba6db6fc456648c23507fdd4401223b3ea5ed8367fec8bf56804771289",
 G/"guest_trial.py":"88e9848d37b49bbb5e148aead8f6cf9fb818cf40fe5573be72fce8f77e383f4b",
 G/"guest_search.py":"f6d0b4368e2c63b1235431a6a8cb2fae8c6cc904d5b6031376e30eab8e72e9ea",
 G/"public_world.py":"0e4eceeabab77eee241f05bd14ee1c81e3dfad3c604420e8359b8858991fc82e",
 G/"public_collections.py":"b597388676ae643c1edbc26bd34a14f1d1419ab0095b5414b7cfbcb3ad71c983",
 G/"public_projects.py":"b5c95e77688643926f29255202a7015b66e63ede2b5b090ea530ca69d5202c79",
 G/"project_specs.py":"403c59ce9ad82118eac4726bbdfbe7d0fc1acb3a627859ac6acd2fe64fe0d5f5",
 G/"passport_format.py":"d757ea015e99a4dd7b78b23245c872bf451980443aaa3ad7849f5977b588acbf",
 G/"public_passports.py":"94f2cfc98111a5aee39cdfbdc2883a967ddeb98b444b4e5c289f8672e4474c44",
 M/"proof_ledger.py":"d57ff2df61c09be1b8af994e0ed088f314786632d6ec10a7d60684bdc98cb329",
 M/"synapt_mcp.py":"6817b28a12f2fa0297b5cb80ee2e0e34201012a1ed3fd03cbcd666c53c7a991b",
 SITE:"7525a8254227e3242b23d1a95656e4fff82cf7d22b7182d1f839c042452b6699",
 CATEGORY:"af98c2952fc153fb8240897f8bfb3da1cd95cd07efec088a59fea3ba1a203e92",
 LLMS:"fcde643713dc9418f5f7b8f60323702ce9f2b4ec64efe0f57727842e52ba268e",
 SITEMAP:"8ccea2025b50095e101573fc6398205504a170ba02e99e02850657dd68f05c61",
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
    fd,tmp=tempfile.mkstemp(prefix=".synaptreview-",dir=p.parent)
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
          "--connect-timeout","5","--max-time","12","-fsS","-A","SynaptNode-Stats-Test/review-v1",O+path,timeout=15)
    need(len(b)<=cap,"Unexpected response size")
    return b
def build(src,work,old):
    for n,pin in NEW.items():need(sha(regular(src/n))==pin,"Source pin mismatch "+n)
    test=work/"tests";test.mkdir()
    for n in ("guest_trial.py","guest_search.py","public_world.py","public_collections.py","public_projects.py","project_specs.py","passport_format.py","public_passports.py"):
        (test/n).write_bytes(old[G/n])
    (test/"proof_ledger.py").write_bytes(old[M/"proof_ledger.py"])
    for n in ("guest-access.json","test_guest_trial.py","test_public_world.py","test_public_collections.py"):
        (test/n).write_bytes(regular(G/n))
    for n in NEW:(test/n).write_bytes(regular(src/n))
    for p,pin in ((Path("/root/synaptprojects-v1-install-512e160c/test_public_projects.py"),"5474921f1126fd2b6fde54acadfa06637ab9b75246c6e4eddefa5f3475f71717"),
                  (Path("/root/synaptpassport-v1-stage-2d0a80fc/test_public_passports.py"),"5b7ac1e00f7cdf28e9fedd920cd84374dea02c17d189b3e570b0806b87701f46")):
        b=regular(p);need(sha(b)==pin,"Legacy test pin mismatch");(test/p.name).write_bytes(b)
    for n in ("test_public_reviews.py","test_guest_trial.py","test_public_world.py","test_public_collections.py","test_public_projects.py","test_public_passports.py"):
        subprocess.run([str(PY),"-B",str(test/n)],cwd=test,check=True,timeout=60)
    public=work/"public"
    subprocess.run([str(PY),"-B",str(test/"render_review.py"),str(public)],cwd=test,check=True,timeout=30)
    need({p.name:sha(regular(p)) for p in public.iterdir()}==STATIC,"Static pins differ")
    print("REVIEW_STATIC_PINS_PASS",len(STATIC),flush=True)
    return public
def routes():
    out={}
    for rel in sorted(STATIC):
        route="/review/"+rel
        if rel=="index.html":route="/review/"
        mime={"html":"text/html","json":"application/json","js":"application/javascript","md":"text/markdown"}[rel.rsplit(".",1)[-1]]
        out[route]=(rel,mime)
    return out
def config(r):
    lines=[]
    for route,(rel,mime) in r.items():
        html=mime=="text/html";dest="/_synapt_review_v1/"+rel if html else route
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
    for n in ("review_format.py","public_reviews.py","review_draft.py"):
        need(not (G/n).exists() and not (G/n).is_symlink(),"Review module already present")
    reuse=ROOT.exists()
    if reuse:
        need(ROOT.is_dir() and not ROOT.is_symlink(),"Invalid retained public root")
        need({p.name:sha(regular(p)) for p in ROOT.iterdir()}==STATIC,"Retained files differ")
    else:need(not ROOT.is_symlink(),"Unexpected root symlink")
    public=build(src,work,old)
    if not apply:print("REVIEW_PREFLIGHT_PASS",flush=True);return
    guest=G/"run_guest_trial.py";main=M/"synapt_mcp.py"
    newguest=replace(old[guest],b"application = wrap_passports(trial, wrap_projects(trial, wrap_collections(trial, wrap_guest(trial))))",
       b"from public_reviews import wrap_reviews\napplication = wrap_reviews(trial, wrap_passports(trial, wrap_projects(trial, wrap_collections(trial, wrap_guest(trial)))))")
    newmain=replace(old[main],b'"passport_openapi":ORIGIN+"/passport/openapi.json"}',
       b'"passport_openapi":ORIGIN+"/passport/openapi.json",\n            "review":ORIGIN+"/review/","review_api":ORIGIN+"/api/guest/v1/review",\n            "review_schema":ORIGIN+"/review/schema.json","review_openapi":ORIGIN+"/review/openapi.json"}')
    compile(newguest,str(guest),"exec");compile(newmain,str(main),"exec")
    r=routes();need(b"location = /review/" not in old[SITE],"Route conflict")
    newsite=replace(old[SITE],b"    location = /content/catalog.json {",config(r)+b"    location = /content/catalog.json {")
    labels={route:"editorial_view" for route in r};labels["/_synapt_review_v1/index.html"]="editorial_view"
    labels["/api/guest/v1/review"]="world_info";labels["~^/api/guest/v1/review/proposal/"]="world_section"
    labels["~^/api/guest/v1/review/claim/"]="world_thread"
    newmap=replace(old[CATEGORY],b"    ~^/api/ protected_or_unknown_api;",("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()+b"    ~^/api/ protected_or_unknown_api;")
    need(b"/review/" not in old[LLMS],"Duplicate review discovery")
    newllms=old[LLMS].rstrip()+b"\n\n## Voluntary contribution review\n- [SynaptReview](https://synaptnode.com/review/)\n- [Contribution claim schema](https://synaptnode.com/review/schema.json)\n- [Read-only review API](https://synaptnode.com/review/openapi.json)\n- [Review guide](https://synaptnode.com/review/guide.md)\nSigned public claims bind exact project and passport records but do not establish authorship or acceptance. The local operator may prepare an unpublished decision draft. A separate verified proof release is required for accepted attribution. No automatic reputation or approval.\n"
    ET.register_namespace("",NS);sm=ET.fromstring(old[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    need(len(urls)==len(set(urls))==100 and O+"/review/" not in urls,"Sitemap preimage conflict")
    ET.SubElement(ET.SubElement(sm,"{"+NS+"}url"),"{"+NS+"}loc").text=O+"/review/"
    newsm=ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"
    post={G/n:regular(src/n) for n in ("review_format.py","public_reviews.py","review_draft.py")}
    post.update({guest:newguest,main:newmain,CATEGORY:newmap,SITE:newsite,LLMS:newllms,SITEMAP:newsm})
    pre={p:old.get(p) for p in post};unitg=run("systemctl","cat",GUEST);unitm=run("systemctl","cat",MCP)
    backup=Path("/root/synaptnode-backups")/("review-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    atomic(backup/"manifest.json",js({"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(ROOT),"public_files":STATIC}),0o600)
    changed=[];made_public=False
    try:
        for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
        if not reuse:
            temp=Path(tempfile.mkdtemp(prefix=".synapt-review-",dir=ROOT.parent))
            try:shutil.copytree(public,temp/"public");os.replace(temp/"public",ROOT);made_public=True
            finally:shutil.rmtree(temp)
        else:need({p.name:sha(regular(p)) for p in ROOT.iterdir()}==STATIC,"Retained root changed")
        for p,b in post.items():
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p));atomic(p,b);changed.append(p)
        run("nginx","-t");run("systemctl","restart",GUEST);time.sleep(2);status()
        run("systemctl","restart",MCP);time.sleep(2);status()
        run("systemctl","reload","nginx");time.sleep(2)
        for attempt in range(5):
            try:need(sha(get("/review/app.js"))==STATIC["app.js"],"Unexpected readiness bytes");break
            except subprocess.CalledProcessError:
                if attempt==4:raise
                time.sleep(1)
        for route,(rel,_) in r.items():need(sha(get(route))==STATIC[rel],"Live file differs "+route)
        cat=json.loads(get("/api/guest/v1/review"));need(cat==json.loads(regular(public/"index.json")),"Service info differs")
        need(cat["read_only"] and not cat["registration_required"],"Review contract differs")
        need(json.loads(get("/api/guest/v1/projects"))["format"]=="synapt-project-index/1","Existing Projects API changed")
        need(json.loads(get("/api/guest/v1/passports"))["format"]=="synapt-passport-service/1","Existing Passport API changed")
        need(json.loads(get("/api/guest/v1/info"))["publication"]=="immediate_after_validation","Existing guest contract changed")
        subprocess.run([str(MPY),"-B",str(src/"test_mcp_review_live.py")],check=True,timeout=180)
        need(run("systemctl","cat",GUEST)==unitg and run("systemctl","cat",MCP)==unitm,"Service definitions changed")
        for p,b in old.items():
            if p not in post:need(regular(p)==b,"Original module changed")
        need(sha(regular(HIST))==HIST_SHA and sha(regular(PROOF))==PROOF_SHA,"Historical catalog or proof changed")
        need(len(ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url"))==101,"Sitemap size mismatch")
        status()
        result={"status":"PASS","review_tests":23,"legacy_and_project_passport_tests":85,"static_files":6,"canonical_pages":1,
            "review_read_routes":3,"mcp_tools":16,"sitemap_urls":101,"accepted_proof_attributions_created":0,
            "production_test_submissions":0,"public_approval_endpoint":False,"draft_publication_required":True,
            "historical_proof_unchanged":True,"registry_modified":False,"backup":str(backup)}
        atomic(backup/"receipt.json",js(result),0o600);print("SYNAPTREVIEW_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:
            run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",GUEST);run("systemctl","restart",MCP)
        print("REVIEW_ROLLBACK",str(backup),"public_artifact_retained",made_public,flush=True);raise
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="synapt-review-v1-") as d:install(Path(__file__).resolve().parent,Path(d),a.apply)
if __name__=="__main__":main()
