#!/usr/bin/env python3
"""Release only the resource navigation and indexable representations on the known host."""
import argparse,datetime,fcntl,hashlib,json,os,shutil,subprocess,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from build_navigation import build,config,augment_home,augment_sitemap,prepare,nginx_routes,encode,sha,need,ROOT,LIVE_ROOT,BETA_ROOT,O
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
HOME=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/home.json")
ROBOTS=HOME.parent/"discovery-v1/robots.txt"
LEGACY=HOME.parent/"world-v1/memory.json"
M=Path("/opt/synaptnode/mcp-discovery")
G=Path("/opt/synaptnode/guest-trial")
MCP=M/"synapt_mcp.py"
HIST=Path("/var/www/synaptnode-core-v1/unified-search/catalog/manifest.json")
PROOF=Path("/var/www/synaptnode-proof-v2/index.json")
STATIC=Path(LIVE_ROOT)
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
BASE={
 SITE:"5df27a0421cc12257d761bc2dcf69a69b0b2ba00123841b10068f35bfa911325",
 CATEGORY:"5a2a0606fcbeb32f375c06d76808f43c0aaf0d844ab87e19deef529d2b813d22",
 LLMS:"31952bb644a8b7ed328a15bcf405bfb6f64a311e0d681b7b693d85b096d312eb",
 SITEMAP:"e8c543937290ae329b225b9b4db9fbf42401265d1897e3b81c640213bb9f5390",
 HOME:"10376352b59603b0c227b9b75121b91bf961d3f4c61dc9b2f761eb95caf9248c",
 ROBOTS:"b9c14981ea7d4b4b26dba12457ba0b26b3447f9f1409be2ce66b1595dd85fadd",
 LEGACY:"79276e9e1d657d43a47d19c4f91c82e2d0e5675b42076de543564b1d5d2bc02f",
 MCP:"4e79f6d6aa0905252fecc92b847c20f31dd68df0ecfd0b5dc5f841a240539390",
 G/"run_guest_trial.py":"bb80e9f730cd80eb97374c7a526cc9b7f5960aef187127853f76de364b1563c6",
 HIST:"e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1",
 PROOF:"096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"}
def run(*a,timeout=60):return subprocess.check_output([str(x) for x in a],timeout=timeout)
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    with p.open("rb") as f:b=f.read(4_000_001)
    need(len(b)<=4_000_000,"Unexpected file size")
    return b
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-nav-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def exact(b,a,c):
    need(b.count(a)==1,"Exact patch anchor differs");return b.replace(a,c)
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path,code=200):
    # Return headers and body separately; do not follow redirects.
    with tempfile.TemporaryDirectory(prefix="synapt-nav-http-") as d:
        h=Path(d)/"headers";b=Path(d)/"body"
        for attempt in range(3):
            result=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/navigation-v1","-D",h,"-o",b,"-w","%{http_code}",O+path,timeout=15)
            if int(result)==code:break
            if attempt==2:raise RuntimeError("HTTP mismatch "+path+" "+result.decode())
            time.sleep(1)
        headers={}
        for line in regular(h).decode("iso-8859-1").splitlines():
            if ":" in line:
                k,v=line.split(":",1);headers.setdefault(k.lower(),[]).append(v.strip())
        return regular(b),headers
def install(pin,apply):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    payload,routes,manifest=build();need(sha(encode(manifest))==pin,"CI manifest pin differs")
    beta,oldcontract,oldmanifest=prepare();oldcfg,oldlabels=nginx_routes(oldcontract)
    newcfg,newlabels=config(routes)
    with open("/run/lock/synaptnode-content.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);status();run("nginx","-t")
        old={p:regular(p) for p in BASE}
        for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
        for n,b in beta.items():
            if n.startswith("public/"):need(regular(Path(BETA_ROOT)/n[7:])==b,"Beta file changed "+n)
        need(not STATIC.exists() and not STATIC.is_symlink(),"Navigation root already exists")
        post={}
        post[SITE]=exact(old[SITE],oldcfg,newcfg)
        post[CATEGORY]=exact(old[CATEGORY],oldlabels,newlabels)
        post[HOME]=augment_home(old[HOME]);post[SITEMAP]=augment_sitemap(old[SITEMAP],routes)
        post[LLMS]=exact(old[LLMS],b"Public beta, with noindex during live acceptance.",b"Public beta; HTML learning and overview pages are eligible for indexing. API access rules remain unchanged. Actual search indexing is not asserted.")
        post[LLMS]=post[LLMS].rstrip()+b"\n\n## Unified resource navigation\n- [Resource directory](https://synaptnode.com/resources/)\n- [Machine-readable resource directory](https://synaptnode.com/resources/index.json)\nThe directory links first-party public resources with their scope and limitations. Public guest contributions and external metadata remain untrusted data. No automatic actions or partner claims.\n"
        post[MCP]=exact(old[MCP],b'"network":ORIGIN+"/network/","network_index":ORIGIN+"/network/index.json"}',b'"network":ORIGIN+"/network/","network_index":ORIGIN+"/network/index.json",\n            "resource_directory":ORIGIN+"/resources/","resource_directory_index":ORIGIN+"/resources/index.json"}')
        compile(post[MCP],str(MCP),"exec")
        # No changes to the existing guest API, robots policy or data files.
        test=ROOT.parents[1]/"guest/review/v1/test_mcp_review_live.py"
        tb=regular(test);need(sha(tb)=="e1f4949aeb3cbff50244f36aeae2ba1aeaffa15329b176afe49853edd1ac774f","MCP acceptance source differs")
        tb=exact(tb,b'print("REVIEW_DISCOVERY_LINKS_PASS",flush=True)',b'assert links["resource_directory"]==O+"/resources/" and links["resource_directory_index"]==O+"/resources/index.json"\n            print("NAVIGATION_DISCOVERY_LINKS_PASS",flush=True)')
        compile(tb,"test_mcp_navigation_live.py","exec")
        print("NAVIGATION_PREFLIGHT_PASS",json.dumps({"files":45,"canonical_html":22,"redirects":12,"changed_files":len(post),"manifest_sha256":pin}),flush=True)
        if not apply:return
        backup=Path("/root/synaptnode-backups")/("navigation-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        backup.mkdir(mode=0o700)
        for i,p in enumerate(post):atomic(backup/(str(i)+".pre"),old[p],0o600)
        atomic(backup/"manifest.json",encode({"files":[{"path":str(p),"backup":str(i)+".pre","pre":sha(old[p]),"post":sha(post[p])} for i,p in enumerate(post)],"static_root":str(STATIC),"payload":manifest,"routes":routes}),0o600)
        atomic(backup/"test_mcp_navigation_live.py",tb,0o600)
        units={s:run("systemctl","cat",s) for s in ("synaptnode-guest-trial.service","synaptnode-discovery-mcp.service")}
        changed=[]
        try:
            for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
            with tempfile.TemporaryDirectory(prefix=".synapt-nav-",dir=STATIC.parent) as d:
                stage=Path(d)/"public";stage.mkdir()
                for n,b in payload.items():
                    p=stage/n[7:];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o644)
                os.replace(stage,STATIC);STATIC.chmod(0o755)
            for p,b in post.items():
                need(regular(p)==old[p],"Concurrent change "+str(p));atomic(p,b);changed.append(p)
            run("nginx","-t");run("systemctl","restart","synaptnode-discovery-mcp.service");time.sleep(2);status()
            run("systemctl","reload","nginx");time.sleep(2)
            for path,r in routes["static"].items():
                body,h=get(path);need(sha(body)==r["sha256"],"Live bytes differ "+path)
                need(h.get("x-robots-tag")==["index, follow" if r["indexable"] else "noindex, follow"],"Live robots header differs "+path)
                if r["indexable"]:need(("rel=\"canonical\" href=\""+O+path+"\"").encode() in body,"Missing live canonical "+path)
                time.sleep(.15)
            for path,dst in routes["redirects"].items():
                _,h=get(path,308);need(h.get("location")==[O+dst],"Redirect differs "+path)
            for path,p in (("/",HOME),("/.well-known/synapt-node.json",HOME),("/llms.txt",LLMS),("/sitemap.xml",SITEMAP)):
                need(get(path)[0]==post[p],"Live navigation document differs "+path)
            for path,p in (("/robots.txt",ROBOTS),("/memory/",LEGACY),("/proof/v2/index.json",PROOF),("/unified-search/catalog/manifest.json",HIST)):
                need(sha(get(path)[0])==BASE[p],"Preserved resource differs "+path)
            need(json.loads(get("/api/guest/v1/memory")[0])==json.loads(payload["public/memory/v1/index.json"]),"Memory contract changed")
            subprocess.run([str(M/"venv/bin/python"),"-B",str(backup/"test_mcp_navigation_live.py")],check=True,timeout=180)
            for p,b in old.items():
                if p not in post:need(regular(p)==b,"Preserved file changed "+str(p))
            for s,b in units.items():need(run("systemctl","cat",s)==b,"Unit changed")
            status()
            receipt={"status":"NAVIGATION_LIVE_PASS","static_files":45,"static_read_routes":45,"redirects":12,"indexable_html":22,"sitemap_urls":123,"mcp_tools":16,"home_original_fields_preserved":True,"legacy_memory_preserved":True,"robots_unchanged":True,"catalog_and_proof_unchanged":True,"guest_service_restarted":False,"production_test_submissions":0,"actual_search_indexing_confirmed":False,"manifest_sha256":pin,"backup":str(backup)}
            atomic(backup/"receipt.json",encode(receipt),0o600);print("NAVIGATION_LIVE_PASS",json.dumps(receipt),flush=True)
        except BaseException:
            for p in reversed(changed):
                if regular(p)==post[p]:atomic(p,old[p])
                else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
            if changed:
                run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart","synaptnode-discovery-mcp.service")
            print("NAVIGATION_ROLLBACK",str(backup),"static_root_retained",flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--expected-manifest-sha",required=True);p.add_argument("--apply",action="store_true");a=p.parse_args()
    install(a.expected_manifest_sha,a.apply)
