#!/usr/bin/env python3
"""Academy search-only update, with exact preimages, backup and regression acceptance."""
import argparse,datetime,fcntl,hashlib,json,os,shutil,subprocess,tempfile,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
M=Path("/opt/synaptnode/mcp-discovery")
PY=M/"venv/bin/python"
SERVICE="synaptnode-discovery-mcp.service"
BASE={
 M/"knowledge_tools.py":"cc887609e27b3b1b0283afebf62ec862698c5a94ba6079c490752c9e6ef80f71",
 M/"read_refs.py":"228dc24fa55e495041e4ac50a1457f03925330e9b703e1d8925b53b41f714092",
 M/"synapt_core.py":"8f279a02fbef4f04d13c8e78f2d5857e874fc0d5438fd42c70d90d26d055474a",
 M/"reference_docs.py":"8210c7c7b13e599e20059095c87de40c5b4d898f366c21b4c9f3102944cf0a56",
 M/"proof_search.py":"c52440190a79463225c091f1c79f0b432b4ee1fc26d7dc79dfa18f9c52737c17",
 M/"proof_ledger.py":"d57ff2df61c09be1b8af994e0ed088f314786632d6ec10a7d60684bdc98cb329",
 M/"synapt_mcp.py":"4e79f6d6aa0905252fecc92b847c20f31dd68df0ecfd0b5dc5f841a240539390",
 M/"mcp_telemetry.py":"1c8677e79ddc2786f5b7d0daf06be4df96375ccdde0c43e60502f7248a3d8a25",
 Path("/var/www/synaptnode-core-v1/unified-search/catalog/manifest.json"):"e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1",
 Path("/var/www/synaptnode-proof-v2/index.json"):"096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81",
 Path("/etc/nginx/sites-available/synaptnode.com"):"5df27a0421cc12257d761bc2dcf69a69b0b2ba00123841b10068f35bfa911325",
 Path("/var/www/synaptnode-discovery/sitemap.xml"):"e8c543937290ae329b225b9b4db9fbf42401265d1897e3b81c640213bb9f5390",
}
NEW={"academy_docs.py":"1ef18b4e0c7a4ff8c07524824cbc0a9298b373f4","knowledge_tools.py":"08cb9d1802ce3d385b89e261d5b4ba444b66928c"}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def regular(p):
    need(p.is_file() and not p.is_symlink(),"Missing regular file "+str(p))
    with p.open("rb") as f:b=f.read(4_000_001)
    need(len(b)<=4_000_000,"File too large "+str(p))
    return b
def run(*a,timeout=60,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def active():
    for s in ("nginx","synaptnode-guest-trial.service",SERVICE):run("systemctl","is-active","--quiet",s)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-academy-mcp-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def save(p,v):atomic(p,(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode(),0o600)
def main(apply):
    need(os.geteuid()==0 and run("hostname").decode().strip()=="183263.com","Wrong host")
    need(shutil.disk_usage("/").free>2*1024**3,"Insufficient rollback space")
    qa=json.loads(regular(HERE/"QA_ACCEPTANCE.json"))
    need(qa["status"]=="OFFLINE_TESTS_PASS" and qa["results"]["total"]==40,"Offline acceptance missing")
    post={M/n:regular(HERE/n) for n in NEW}
    for p,b in post.items():need(blob(b)==NEW[p.name],"Candidate changed "+p.name);compile(b,str(p),"exec")
    with open("/run/lock/synaptnode-content.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);active()
        old={p:regular(p) for p in BASE}
        for p,b in old.items():need(sha(b)==BASE[p],"Installed preimage changed "+str(p))
        need(not (M/"academy_docs.py").exists() and not (M/"academy_docs.py").is_symlink(),"Academy module already exists")
        # Use the installed Python environment without installing dependencies.
        for n in ("test_knowledge_tools.py","test_readrefs.py","test_academy_docs.py","test_actual_public_files.py"):
            subprocess.run([str(PY),"-B",str(HERE/n)],cwd=HERE,check=True,timeout=60)
        print("ACADEMY_MCP_PREFLIGHT_PASS",json.dumps({"old_and_new_tests":40,"actual_public_catalog":True,"runtime_files":2,"deployment":"NOT_DEPLOYED_BY_PREFLIGHT"}),flush=True)
        if not apply:return
        backup=Path("/root/synaptnode-backups")/("academy-mcp-v1-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        backup.mkdir(mode=0o700)
        pre={p:old.get(p) for p in post}
        for p,b in pre.items():
            if b is not None:atomic(backup/(p.name+".pre"),b,0o600)
        save(backup/"manifest.json",{"files":[{"path":str(p),"backup":p.name+".pre" if pre[p] is not None else None,"pre":sha(pre[p]) if pre[p] is not None else None,"post":sha(b)} for p,b in post.items()]})
        unit=run("systemctl","cat",SERVICE)
        changed=[]
        try:
            for p,b in old.items():need(regular(p)==b,"Concurrent change "+str(p))
            for p,b in post.items():
                need((regular(p) if p.exists() else None)==pre[p],"Concurrent change "+str(p))
                atomic(p,b);changed.append(p)
            run("systemctl","restart",SERVICE);time.sleep(2);active()
            subprocess.run([str(PY),"-B",str(HERE/"test_academy_live.py")],cwd=HERE,check=True,timeout=180)
            for p,b in old.items():
                if p not in post:need(regular(p)==b,"Original resource changed "+str(p))
            for p,b in post.items():need(regular(p)==b,"Installed bytes differ "+str(p))
            need(run("systemctl","cat",SERVICE)==unit,"Unit changed");active()
            receipt={"status":"ACADEMY_MCP_LIVE_PASS","runtime_files":2,"fixture_tests":40,"mcp_tools":16,"actual_editorial_records":41,"academy_language_records":16,"actual_catalog_records":1166,"read_reference_roundtrips":True,"catalog_and_proof_unchanged":True,"nginx_and_sitemap_unchanged":True,"production_test_submissions":0,"error_reduction_measured":False,"backup":str(backup)}
            save(backup/"receipt.json",receipt);print("ACADEMY_MCP_LIVE_PASS",json.dumps(receipt),flush=True)
        except BaseException:
            for p in reversed(changed):
                if regular(p)==post[p]:
                    if pre[p] is None:p.unlink()
                    else:atomic(p,pre[p])
                else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
            if changed:run("systemctl","restart",SERVICE)
            print("ACADEMY_MCP_ROLLBACK",str(backup),flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");a=p.parse_args();main(a.apply)
