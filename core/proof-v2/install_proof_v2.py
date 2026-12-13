#!/usr/bin/env python3
"""Transactional Proof V2 publication; preserve the immutable Core V1 catalog."""
import argparse,datetime,fcntl,hashlib,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
import xml.etree.ElementTree as ET
O="https://synaptnode.com"
ROOT=Path("/var/www/synaptnode-proof-v2")
CORE=Path("/var/www/synaptnode-core-v1")
CAT=CORE/"unified-search/catalog"
M=Path("/opt/synaptnode/mcp-discovery")
PY=M/"venv/bin/python"
SVC="synaptnode-discovery-mcp.service"
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
SERVICES=("nginx","synaptnode.service",SVC,"synaptnode-guest-trial.service","synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
PIN="096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"
NEW={
 "proof_ledger.py":"d57ff2df61c09be1b8af994e0ed088f314786632d6ec10a7d60684bdc98cb329",
 "build_proof.py":"593b3998a38e599035d8ccbaf8d44e71163c0e3b40e9fdb56c55e4b7616a6a3a",
 "proof_search.py":"c52440190a79463225c091f1c79f0b432b4ee1fc26d7dc79dfa18f9c52737c17",
 "test_proof.py":"f7fa735bd0e607eb0d069d01448bc2b1c5c65596988f7c86e2a75af0b4111bf9",
 "search_v2.js":"cad47ab411c0929c22c269d8169c1cabdf6d028c72178fc91ba7099805a3f7bd",
 "test_mcp_proof_live.py":"7acb632c7961c375fe58e06e203850fa1f419e47a5017a40f805c07a7fb91239",
}
STATIC={
 "atlas-source-snapshot-v1/v1/index.html":"3b8e3ae9a88df95fb888aac7a1f490bb33ae8f15134ecc1632fb99323f069bbc",
 "atlas-source-snapshot-v1/v1/index.json":"b6d6327bbb82c6e6a0cc053dab7bd5fa52f1712d90369c3138645f5619116443",
 "citation-integrity-v1/v1/index.html":"4b74d17bf347ac3cb4fd982124ee2e231ad936fe5f227ab6902484f33327aa71",
 "citation-integrity-v1/v1/index.json":"d2e2f5529c89d356a93b5dc66942e32d9a8ddea0971420bee338ae1afb26c60c",
 "core-deployment-r2/v1/index.html":"91abcf49460a6f255094cb0064e2698ffe1d60656b6f38da343daf05afc3d069",
 "core-deployment-r2/v1/index.json":"6726bb7339f1c6238f86222ad82f8b4ff214a580504f5318583aaebb17018ce3",
 "index.html":"01619bbb2131d4bad37b5facc4eba923e8727c1e2a844511cc167f6306041dca",
 "index.json":PIN,
 "overlay.json":"408ff94dd345143a2ffa3ba370a69811b704adcfceba131578f6ccab40a5c05f",
 "projects-deployment-v1/v1/index.html":"8ada59b03471beba50ce6fdcb95316ecf379cb4a6be38bf9e4ab7ed81877703e",
 "projects-deployment-v1/v1/index.json":"1946e2250016ede09bf808dda4fdd5bac59e2c3e793b44258a9f8c338dee039e",
 "reference-docs-candidate-v1/v1/index.html":"66d7ee86d8f809cc70dcf7675b613ffda23a65cd03c6d8dca236bfcdf182cbf0",
 "reference-docs-candidate-v1/v1/index.json":"4ba85be1371d68bb9c6206fa81b1aecb6dce45448c6a0f227ebd8cca668f7bff",
 "reference-docs-candidate-v1/v2/index.html":"2c9a86f13ee8ee007174f11c9ad620e5aae8441d4c600d44f1c6dda49345c747",
 "reference-docs-candidate-v1/v2/index.json":"f55f061518f7c203b7423931af835345472012e1dd6a85ca8c4e089f5cd1974a",
}
BASE={
 SITE:"a7ddbdff28dd9ded402f60ec10d50e7d66b3051ad933c1f31626528c4394bf21",
 CATEGORY:"62c7d59768bb5407122be1b20feb069aa29b1f88539913f9c9269230a92a3086",
 LLMS:"d7267ed9a11b9633f4bc4fb619b5cc69de8790cea67da3d536b30d0ca2ea9635",
 SITEMAP:"af2ed1fc3a7e71d762fa66d145b3db305e66682a84506828c466bad9a9479374",
 M/"synapt_mcp.py":"272c9594086c143d5fb676eb3e9ae135e3ebd4d9f8cc562fe0224d8f4b18267a",
 M/"synapt_core.py":"a7688e53f149f10b3f9484a581f406b2d21d3ab7f63784a7608c641df1671d26",
 CORE/"unified-search/search.js":"970a861efcba9dfe747bd31c97a5bd876bb1ff32e7e327441b1e07e10c7fa77a",
 CORE/"unified-search/index.html":"2ffff06a248f553f157dd46cf722a421fc49a188c55b134c4eddb2ab4fa10a2f",
 CORE/"unified-search/index.json":"3a471325bd8ac2ce53ebc9708b4b651b75cb64196cb1796e4b09078fc9ded1f6",
 CORE/"proof/index.html":"8e44d223e7f5bde478a2ee4b21d140d53933636e5e38dcd11761971e6dba343c",
 CAT/"manifest.json":"e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1",
 CAT/"proof-000.jsonl":"f97d23ed945f3ac277092a37c162bdc5010d939e2cf59ee1696e8ea270409080",
}
CORE_RECEIPT=Path("/root/synaptnode-backups/core-v1-20261213T134228Z/receipt.json")
PROJECT_RECEIPT=Path("/root/synaptnode-backups/projects-v1-20261213T142657Z/receipt.json")
def need(ok,message):
    if not ok:raise RuntimeError(message)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    return p.read_bytes()
def run(*a,timeout=60,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synaptproof-",dir=p.parent)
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
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12","-fsS","-A","SynaptNode-Stats-Test/proof-v2",O+path,timeout=15)
    need(len(b)<=cap,"Unexpected response size")
    return b
def build(src,work,cat,apply=False):
    for name,pin in NEW.items():need(sha(regular(src/name))==pin,"Source pin mismatch "+name)
    out=work/"public"
    args=[sys.executable,"-B",str(src/"build_proof.py"),str(cat/"proof-000.jsonl"),str(cat/"manifest.json"),str(out)]
    if apply:args+=["--core-receipt",str(CORE_RECEIPT),"--projects-receipt",str(PROJECT_RECEIPT)]
    subprocess.run(args,cwd=src,check=True,timeout=30)
    need({p.relative_to(out).as_posix():sha(regular(p)) for p in out.rglob("*") if p.is_file()}==STATIC,"Static proof pins differ")
    print("PROOF_STATIC_PINS_PASS",len(STATIC),flush=True)
    return out
def routes():
    out={}
    for rel in sorted(STATIC):
        route="/proof/v2/"+rel
        if rel.endswith("index.html"):route=route[:-len("index.html")]
        out[route]=(rel,"text/html" if rel.endswith(".html") else "application/json")
    return out
def config(r):
    lines=[]
    for route,(rel,mime) in r.items():
        html=mime=="text/html";dest="/_synapt_proof_v2/"+rel if html else route
        if html:lines+=["    location = "+route+" { rewrite ^ "+dest+" last; }","    location = "+route[:-1]+" { return 308 "+O+route+"; }"]
        lines+=["    location = "+dest+" {"]
        if html:lines.append("        internal;")
        lines+=["        alias "+str(ROOT/rel)+";","        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }",
                '        add_header Strict-Transport-Security "max-age=86400" always;',
                "        add_header X-Content-Type-Options nosniff always;",
                "        add_header Content-Security-Policy \"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'\" always;","    }"]
    return ("\n".join(lines)+"\n").encode()
def install(src,work,public):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    status();run("nginx","-t")
    old={p:regular(p) for p in BASE}
    for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
    reuse=ROOT.exists()
    if reuse:
        need(ROOT.is_dir() and not ROOT.is_symlink(),"Invalid retained public root")
        actual={}
        for p in ROOT.rglob("*"):
            need(not p.is_symlink() and (p.is_dir() or p.is_file()),"Invalid retained public path")
            if p.is_file():actual[p.relative_to(ROOT).as_posix()]=sha(regular(p))
        need(actual==STATIC,"Retained artifact differs")
    else:need(not ROOT.is_symlink(),"Unexpected root symlink")
    for n in ("proof_ledger.py","proof_search.py"):need(not (M/n).exists() and not (M/n).is_symlink(),"Proof module already present")
    tests=work/"tests";tests.mkdir()
    for n in ("proof_ledger.py","build_proof.py","proof_search.py","test_proof.py"):(tests/n).write_bytes(regular(src/n))
    (tests/"synapt_core.py").write_bytes(old[M/"synapt_core.py"])
    subprocess.run([str(PY),"-B",str(tests/"test_proof.py"),str(CAT)],cwd=tests,check=True,timeout=60)
    # Build with exact receipts again while holding the existing publication lock.
    build(src,work/"second",CAT,True)
    unit=run("systemctl","cat",SVC)
    core=M/"synapt_core.py";main=M/"synapt_mcp.py"
    newcore=replace(old[core],b"    catalog=CoreIndex(root)\n",b"    from proof_search import ProofAwareIndex\n    catalog=ProofAwareIndex(root,manifest_pin='"+PIN.encode()+b"')\n")
    newmain=replace(old[main],b'"proof":ORIGIN+"/proof/","projects":ORIGIN+"/projects/",',b'"proof":ORIGIN+"/proof/","proof_ledger":ORIGIN+"/proof/v2/","proof_ledger_manifest":ORIGIN+"/proof/v2/index.json","projects":ORIGIN+"/projects/",')
    compile(newcore,str(core),"exec");compile(newmain,str(main),"exec")
    r=routes()
    need(b"location = /proof/v2/" not in old[SITE],"Route conflict")
    newsite=replace(old[SITE],b"    location = /content/catalog.json {",config(r)+b"    location = /content/catalog.json {")
    labels={route:"editorial_view" for route in r}
    for route,(rel,mime) in r.items():
        if mime=="text/html":labels["/_synapt_proof_v2/"+rel]="editorial_view"
    newmap=replace(old[CATEGORY],b"    ~^/api/ protected_or_unknown_api;",("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()+b"    ~^/api/ protected_or_unknown_api;")
    newllms=old[LLMS].rstrip()+b"\n\n## Versioned proof history\n- [SynaptProof V2](https://synaptnode.com/proof/v2/)\n- [Version ledger](https://synaptnode.com/proof/v2/index.json)\n- [Current proof overlay](https://synaptnode.com/proof/v2/overlay.json)\nThe frozen Core V1 catalog remains unchanged. Search returns current proof versions; older versions retain their original scope. Hashes are integrity evidence, not proof of truth or independent certification. No guest proposals have been accepted in this release.\n"
    ET.register_namespace("",NS);sm=ET.fromstring(old[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    added=[O+route for route,(_,mime) in r.items() if mime=="text/html"]
    need(len(urls)==len(set(urls))==92 and len(added)==7 and not set(added)&set(urls),"Sitemap preimage conflict")
    for u in added:ET.SubElement(ET.SubElement(sm,"{"+NS+"}url"),"{"+NS+"}loc").text=u
    newsm=ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"
    sh=CORE/"unified-search/index.html";sj=CORE/"unified-search/index.json";ph=CORE/"proof/index.html";script=CORE/"unified-search/search.js"
    html=replace(old[sh],b'<div class="stat"><b>3</b>proof</div>',b'<div class="stat"><b>5</b>current proof versions</div>')
    html=replace(html,b'<form id="search">',b'<p>Core V1 metadata with <a href="/proof/v2/">Proof V2 history</a>. Historical catalog files remain unchanged.</p><form id="search">')
    proof_home=replace(old[ph],b"<h1>SynaptProof</h1>",b'<h1>SynaptProof</h1><p><strong><a href="/proof/v2/">Current versioned proof history (V2)</a></strong> - five current records, six revisions. The cards below are the original V1 snapshot.</p>')
    search_index=json.loads(old[sj]);search_index["combined_counts"]={**search_index["counts"],"proof":5}
    search_index["proof_ledger"]={"url":O+"/proof/v2/index.json","sha256":PIN,"overlay_url":O+"/proof/v2/overlay.json","overlay_sha256":STATIC["overlay.json"]}
    search_index["search_scope"]="Immutable Core V1 metadata supplemented with current Proof V2 revisions; original catalog counts and shards are retained."
    post={M/"proof_ledger.py":regular(src/"proof_ledger.py"),M/"proof_search.py":regular(src/"proof_search.py"),
          core:newcore,main:newmain,script:regular(src/"search_v2.js"),sh:html,sj:js(search_index),ph:proof_home,
          CATEGORY:newmap,SITE:newsite,LLMS:newllms,SITEMAP:newsm}
    pre={p:old.get(p) for p in post}
    backup=Path("/root/synaptnode-backups")/("proof-v2-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,(p,b) in enumerate(pre.items()):
        if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
    atomic(backup/"manifest.json",js({"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"public_root":str(ROOT),"public_files":STATIC}),0o600)
    changed=[];made_public=False
    try:
        for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
        if not reuse:
            temp=Path(tempfile.mkdtemp(prefix=".synapt-proof-v2-",dir=ROOT.parent))
            try:
                shutil.copytree(public,temp/"public");os.replace(temp/"public",ROOT);made_public=True
            finally:shutil.rmtree(temp)
        for p,b in post.items():
            need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p));atomic(p,b);changed.append(p)
        run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC);time.sleep(2);status()
        for attempt in range(5):
            try:need(sha(get("/proof/v2/index.json"))==PIN,"Unexpected readiness bytes");break
            except subprocess.CalledProcessError:
                if attempt==4:raise
                time.sleep(1)
        for route,(rel,_) in r.items():need(sha(get(route))==STATIC[rel],"Live proof file differs "+route)
        for route,p in (("/unified-search/",sh),("/unified-search/index.json",sj),("/unified-search/search.js",script),("/proof/",ph)):
            need(get(route)==post[p],"Updated public view differs")
        subprocess.run([str(PY),"-B",str(src/"test_mcp_proof_live.py")],check=True,timeout=180)
        need(run("systemctl","cat",SVC)==unit,"Service definition changed")
        for p in (CAT/"manifest.json",CAT/"proof-000.jsonl"):need(regular(p)==old[p],"Historical data changed")
        need(len(ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url"))==99,"Sitemap size mismatch")
        status()
        result={"status":"PASS","proof_families":5,"proof_versions":6,"accepted_guest_proposals":0,"static_files":15,"canonical_pages":7,
            "proof_tests":19,"mcp_tools":16,"historical_catalog_unchanged":True,"combined_search_records":1166,
            "sitemap_urls":99,"manifest_sha256":PIN,"backup":str(backup),"registry_modified":False}
        atomic(backup/"receipt.json",js(result),0o600);print("SYNAPTPROOF_V2_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:
                if pre[p] is None:p.unlink()
                else:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",SVC)
        print("PROOF_V2_ROLLBACK",str(backup),"public_artifact_retained",made_public,flush=True);raise
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--catalog",type=Path,default=CAT);p.add_argument("--apply",action="store_true");a=p.parse_args()
    src=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="synapt-proof-v2-") as d:
        work=Path(d);public=build(src,work,a.catalog,a.apply)
        if a.apply:
            need(a.catalog==CAT,"Unexpected live catalog path");install(src,work,public)
if __name__=="__main__":main()
