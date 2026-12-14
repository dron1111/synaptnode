#!/usr/bin/env python3
"""Transactional beta publication on the previously accepted SynaptNode host only."""
import argparse, datetime, fcntl, hashlib, json, os, shutil, subprocess, tempfile, time
from pathlib import Path
from build_man_beta import prepare, nginx_routes, encode, sha, need, exact, OLD_GUEST, NEW_GUEST, OLD_LINKS, NEW_LINKS, NEW_LLMS, LIVE_ROOT
O="https://synaptnode.com"
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
ROOT=Path(LIVE_ROOT)
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
LEGACY=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/world-v1/memory.json")
HIST=Path("/var/www/synaptnode-core-v1/unified-search/catalog/manifest.json")
PROOF=Path("/var/www/synaptnode-proof-v2/index.json")
GUEST="synaptnode-guest-trial.service"
MCP="synaptnode-discovery-mcp.service"
SERVICES=("nginx","synaptnode.service",GUEST,MCP,"synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
BASE={
 G/"run_guest_trial.py":"0c62729fd121dfb600939f96732c1b7b528ef3db6d981480d8c3d1beff30e0e0",
 G/"guest_trial.py":"88e9848d37b49bbb5e148aead8f6cf9fb818cf40fe5573be72fce8f77e383f4b",
 G/"guest_search.py":"f6d0b4368e2c63b1235431a6a8cb2fae8c6cc904d5b6031376e30eab8e72e9ea",
 G/"public_world.py":"0e4eceeabab77eee241f05bd14ee1c81e3dfad3c604420e8359b8858991fc82e",
 G/"public_collections.py":"b597388676ae643c1edbc26bd34a14f1d1419ab0095b5414b7cfbcb3ad71c983",
 G/"public_projects.py":"b5c95e77688643926f29255202a7015b66e63ede2b5b090ea530ca69d5202c79",
 G/"project_specs.py":"403c59ce9ad82118eac4726bbdfbe7d0fc1acb3a627859ac6acd2fe64fe0d5f5",
 G/"passport_format.py":"d757ea015e99a4dd7b78b23245c872bf451980443aaa3ad7849f5977b588acbf",
 G/"public_passports.py":"94f2cfc98111a5aee39cdfbdc2883a967ddeb98b444b4e5c289f8672e4474c44",
 G/"review_format.py":"c3315049b1dcc3d9dcd4121b110b3792565eaecf55f510550be5d5c9683c2725",
 G/"public_reviews.py":"d6c98359dbcff982d501cd9cfb461f1009a2017e5baf3759c9e8e06e640375f7",
 M/"proof_ledger.py":"d57ff2df61c09be1b8af994e0ed088f314786632d6ec10a7d60684bdc98cb329",
 M/"synapt_mcp.py":"15fdf7aa3a7de8f6feaf3f1e0e82ad7f0f60844092328e9e74b165a951eb4547",
 SITE:"5ab9cdd410ee73826fa536dc2d9ed2d4a0d11726845913eab825688fce98a5cf",
 CATEGORY:"1dc116fdab00e8cb8ddb9ba61714d5f9b844581f54a55da460a5ca34eaf1a05d",
 LLMS:"86380b6fe132c843db9e06d0e34e4daa8c3165cb21e989617e852513dc47b141",
 SITEMAP:"e8c543937290ae329b225b9b4db9fbf42401265d1897e3b81c640213bb9f5390",
 LEGACY:"79276e9e1d657d43a47d19c4f91c82e2d0e5675b42076de543564b1d5d2bc02f",
 HIST:"e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1",
 PROOF:"096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81",
}
def run(*a,timeout=60):return subprocess.check_output([str(x) for x in a],timeout=timeout)
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    with p.open("rb") as f:b=f.read(4_000_001)
    need(len(b)<=4_000_000,"Unexpected file size")
    return b
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-man-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path,cap=300000):
    last=None
    for attempt in range(3):
        try:
            b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12","-fsS","-A","SynaptNode-Stats-Test/man-public-beta",O+path,timeout=15)
            need(len(b)<=cap,"Unexpected response size")
            return b
        except subprocess.CalledProcessError as e:last=e;time.sleep(1)
    raise last
def check_preserved(old,post):
    for p,b in old.items():
        if p not in post:need(regular(p)==b,"Preserved file changed "+str(p))
def install(expected,apply):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    payload,contract,manifest=prepare();need(sha(encode(manifest))==expected,"CI manifest pin differs")
    cfg,labels=nginx_routes(contract)
    with open("/run/lock/synaptnode-content.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        status();run("nginx","-t")
        old={p:regular(p) for p in BASE}
        for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
        need(not ROOT.exists() and not ROOT.is_symlink(),"New static root already exists; review needed")
        guest=G/"run_guest_trial.py";main=M/"synapt_mcp.py"
        post={}
        for name,b in payload.items():
            if name.startswith("runtime/guest/"):
                p=G/Path(name).name;need(not p.exists() and not p.is_symlink(),"Runtime file already exists")
                compile(b,str(p),"exec");post[p]=b
        post[guest]=exact(old[guest],OLD_GUEST,NEW_GUEST)
        post[main]=exact(old[main],OLD_LINKS,NEW_LINKS)
        compile(post[guest],str(guest),"exec");compile(post[main],str(main),"exec")
        post[SITE]=exact(old[SITE],b"    location = /content/catalog.json {",cfg+b"    location = /content/catalog.json {")
        post[CATEGORY]=exact(old[CATEGORY],b"    ~^/api/ protected_or_unknown_api;",labels+b"    ~^/api/ protected_or_unknown_api;")
        need(b"/memory/v1/" not in old[LLMS] and b"/academy/" not in old[LLMS] and b"/network/" not in old[LLMS],"Discovery conflict")
        post[LLMS]=old[LLMS].rstrip()+NEW_LLMS
        # Prior read-only acceptance script is a pinned source from this repository.
        test=Path(__file__).resolve().parents[2]/"guest/review/v1/test_mcp_review_live.py"
        tb=regular(test);need(sha(tb)=="e1f4949aeb3cbff50244f36aeae2ba1aeaffa15329b176afe49853edd1ac774f","MCP acceptance source differs")
        tb=exact(tb,b'print("REVIEW_DISCOVERY_LINKS_PASS",flush=True)',b'assert links["memory_checkpoints"]==O+"/memory/v1/" and links["academy"]==O+"/academy/" and links["network"]==O+"/network/"\n            print("MAN_DISCOVERY_LINKS_PASS",flush=True)')
        compile(tb,"test_mcp_man_live.py","exec")
        # Explicit preflight only; no running site or database writes here.
        print("MAN_PREFLIGHT_PASS",json.dumps({"static_files":43,"runtime_files":3,"legacy_memory_preserved":True,"manifest_sha256":expected,"changed_files":len(post)}),flush=True)
        if not apply:return
        backup=Path("/root/synaptnode-backups")/("man-beta-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        backup.mkdir(mode=0o700)
        pre={p:old.get(p) for p in post}
        for i,(p,b) in enumerate(pre.items()):
            if b is not None:atomic(backup/(str(i)+".pre"),b,0o600)
        atomic(backup/"manifest.json",encode({"files":[{"path":str(p),"backup":str(i)+".pre" if b is not None else None,"pre":sha(b) if b is not None else None,"post":sha(post[p])} for i,(p,b) in enumerate(pre.items())],"static_root":str(ROOT),"payload":manifest}),0o600)
        atomic(backup/"test_mcp_man_live.py",tb,0o600)
        unitg=run("systemctl","cat",GUEST);unitm=run("systemctl","cat",MCP)
        changed=[]
        try:
            for p,b in old.items():need(regular(p)==b,"Concurrent preimage change")
            with tempfile.TemporaryDirectory(prefix=".synapt-man-",dir=ROOT.parent) as d:
                stage=Path(d)/"public";stage.mkdir()
                for name,b in payload.items():
                    if name.startswith("public/"):
                        p=stage/name[7:];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o644)
                os.replace(stage,ROOT);ROOT.chmod(0o755)
            for p,b in post.items():
                need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p))
                atomic(p,b);changed.append(p)
            run("nginx","-t");run("systemctl","restart",GUEST);time.sleep(2);status()
            run("systemctl","restart",MCP);time.sleep(2);status()
            run("systemctl","reload","nginx");time.sleep(2)
            for path,spec in contract["static"].items():
                need(sha(get(path))==spec["sha256"],"Live static bytes differ "+path)
                time.sleep(.15)
            need(sha(get("/memory/"))==BASE[LEGACY],"Original Memory response changed")
            info=json.loads(get("/api/guest/v1/memory"))
            need(info==json.loads(payload["public/memory/v1/index.json"]),"Memory contract differs")
            feed=json.loads(get("/api/guest/v1/memory/checkpoints"));need(feed["format"]=="synapt-memory-feed/1","Memory feed differs")
            # No public fixture writes. Existing real record details are not read here.
            for path in ("/api/guest/v1/info","/api/guest/v1/projects","/api/guest/v1/passports","/api/guest/v1/review"):
                need(isinstance(json.loads(get(path)),dict),"Existing route unavailable")
                time.sleep(.35)
            subprocess.run([str(M/"venv/bin/python"),"-B",str(backup/"test_mcp_man_live.py")],check=True,timeout=180)
            check_preserved(old,post)
            need(run("systemctl","cat",GUEST)==unitg and run("systemctl","cat",MCP)==unitm,"Unit files changed")
            status()
            receipt={"status":"MAN_PUBLIC_BETA_PASS","deployment":"PUBLIC_BETA","static_files":43,"static_read_routes":48,"memory_read_contract_and_feed":"PASS","mcp_tools":16,"legacy_memory_preserved":True,"sitemap_changed":False,"indexing":"noindex_until_separate_acceptance","production_test_submissions":0,"catalog_and_proof_unchanged":True,"manifest_sha256":expected,"backup":str(backup)}
            atomic(backup/"receipt.json",encode(receipt),0o600);print("MAN_PUBLIC_BETA_PASS",json.dumps(receipt),flush=True)
        except BaseException:
            for p in reversed(changed):
                if regular(p)==post[p]:
                    if pre[p] is None:p.unlink()
                    else:atomic(p,pre[p])
                else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
            if changed:
                run("nginx","-t");run("systemctl","reload","nginx");run("systemctl","restart",GUEST);run("systemctl","restart",MCP)
            print("MAN_ROLLBACK",str(backup),"static_root_retained",flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--expected-manifest-sha",required=True);p.add_argument("--apply",action="store_true");a=p.parse_args()
    install(a.expected_manifest_sha,a.apply)
