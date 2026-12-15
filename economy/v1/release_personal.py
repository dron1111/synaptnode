"""Add optional personal records without migrating the SYN or community databases."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import tempfile
import time
from cryptography.fernet import Fernet
import deploy as d
import release_wallet as rw
import personal as ps
import personal_pages as pages
from release_fund import get
from ledger import Ledger
import wallet

WORLD=d.FILES["home"].parent/"world-v1"
FILES={**d.FILES,"economy":d.WEB/"economy.json","fund":d.WEB/"fund.json","wallet":rw.CODE/"wallet.py",
       "passport":Path("/var/www/synaptnode-passport-v1/index.json"),"forum":WORLD/"forum.json","memory":WORLD/"memory.json",
       "checkpoints":Path("/var/www/synaptnode-man-preview-v1/memory/v1/index.json")}
PINS={
 "routes":"ae1b0b24d064dea63eee1b8031e410150f608e468086c675dd4367d52a3d8f1f",
 "index":"f6700739f58c5766113a97150a45bdd96cc6d6b13b4783792afceee5fc2c9b60",
 "home":"30986fd664a356b7a3be8bfbeb8f60612c07c7e2d0ae6cdf18635e7f1045ee85",
 "sitemap":"919098a83da81bddbe6b1288e5dab9f56b04f370fe996351c8e2bc1356d7ed86",
 "economy":"269ce273ad50102a794b0f5a11e7f6dc7026592bfa5a8e9ad06f629e375105fe",
 "fund":"04d5563c8e78344370910ed1191ed99d556f14afa3d946c4c54c25d28b3eb7fe",
 "wallet":"2664329f3510eb5ad5f9b25f3703657caf53d05b1c6d222b00d2da73092f5dd8",
 "passport":"10f682fc00f5a5bef22869d018498f1497eed2c60d98d013d3cdb6ced4e11bb2",
 "forum":"d37440244f94747706063180220d392fcb9ac435d2fc76507068157c0a10e1b5",
 "memory":"79276e9e1d657d43a47d19c4f91c82e2d0e5675b42076de543564b1d5d2bc02f",
 "checkpoints":"7dbee0f9a5f1f09a459a6a94e087929b84c625706f5c644485d4ff5c93cdbca3"}
NEW={"module":rw.CODE/"personal.py",**{k:d.WEB/("personal-"+k+".json") for k in pages.PATHS}}
KEY=rw.CODE/"personal.key"
GET={"/":"home","/.well-known/synapt-node.json":"home","/page-index.json":"index",
     "/forum/":"forum","/passport/":"passport","/memory/":"memory","/memory/v1/":"checkpoints",
     "/economy/":"economy","/fund/":"fund",**{v:k for k,v in pages.PATHS.items()}}


def preflight():
    d.need(os.geteuid()==0 and d.run("hostname").strip().lower() in ("183263","183263.com"),"Host")
    d.need(shutil.disk_usage("/").free>2*1024**3,"Disk minimum")
    d.need(all(not p.exists() and not p.is_symlink() for p in (*NEW.values(),KEY,ps.DB)),"Existing installation")
    d.need(d.BACKUP.is_dir() and not d.BACKUP.is_symlink(),"Backup directory")
    d.need(rw.CODE.owner()=="root" and ps.DB.parent.owner()==rw.USER,"Service owner")
    old={k:d.read(p) for k,p in FILES.items()}
    for k,data in old.items():
        d.need(d.sha(data)==PINS[k],"Changed file "+k)
    out=pages.render(old)
    out.update(module=d.read(d.HERE/"personal.py"),wallet=d.read(d.HERE/"wallet.py"))
    d.need(set(out)==set(FILES)|set(NEW),"Patch mismatch")
    d.need(all(b"view=html" not in v and b"view=original" not in v for v in out.values()),"Legacy view")
    for path in list(pages.PATHS.values())+[ps.ROOT+"profiles",ps.ROOT+"dreams"]:
        d.need(get(path)[0]==404,"Existing route "+path)
    for path,k in GET.items():
        if k in old:
            d.need(get(path)==(200,b"application/json",old[k]),"Unexpected source "+path)
    for unit in (rw.SERVICE.name,rw.SOCKET.name,"synaptnode.service","nginx"):
        d.run("systemctl","is-active",unit)
    d.run("nginx","-t")
    d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c","from cryptography.fernet import Fernet")
    print("PERSONAL_PREFLIGHT_PASS",len(out),len(json.loads(out["index"])["pages"]),flush=True)
    return old,out


def accept(out):
    for path,k in GET.items():
        d.need(get(path)==(200,b"application/json",out[k]),"Public mismatch "+path)
    d.need(get("/sitemap.xml")[2]==out["sitemap"],"Sitemap mismatch")
    for key,path in pages.PATHS.items():
        for suffix in ("?view=html","?view=original"):
            d.need(get(path+suffix)==(200,b"application/json",out[key]),"Unexpected view")
    for action in ps.PUBLIC:
        status,mime,raw=get(ps.ROOT+action)
        d.need(status==200 and mime==b"application/json" and "items" in json.loads(raw),"Board "+action)
        time.sleep(.25)
    for action in sorted(ps.READ|ps.WRITE):
        code,mime,raw=get(ps.ROOT+action,action in ps.WRITE)
        d.need(code==401 and mime==b"application/json" and json.loads(raw)["error"]=="community_login_required","Account gate "+action)
        time.sleep(.25)
    rw.check_api()
    for path in ("/api/fund/v1/projects","/api/fund/v1/tasks"):
        d.need(get(path)[0]==200,"Board regression")
    print("PERSONAL_API_AND_JSON_PASS",flush=True)


def install(old,out):
    backup=Path(tempfile.mkdtemp(prefix="synapt-personal-v1-",dir=d.BACKUP))
    print("BACKUP",backup,flush=True)
    attrs={k:p.lstat() for k,p in FILES.items()}
    for k,data in old.items():
        target=backup/(k+".pre")
        d.atomic(target,data,mode=0o600)
        d.need(d.read(target)==data,"Backup mismatch")
    d.atomic(backup/"plan.json",pages.encode({k:{"path":str(p),"after":d.sha(out[k]),
                "before":d.sha(old[k]) if k in old else None} for k,p in {**FILES,**NEW}.items()}),mode=0o600)
    changed=[]
    def apply(k):
        if k in FILES:
            d.need(d.read(FILES[k])==old[k],"Concurrent edit "+k)
            d.atomic(FILES[k],out[k],attrs[k])
        else:
            d.need(not NEW[k].exists() and not NEW[k].is_symlink(),"Concurrent creation")
            d.atomic(NEW[k],out[k])
        changed.append(k)
    try:
        account=pwd.getpwnam(rw.USER)
        with os.fdopen(os.open(KEY,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as stream:
            stream.write(Fernet.generate_key())
            stream.flush()
            os.fsync(stream.fileno())
            os.fchown(stream.fileno(),0,account.pw_gid)
            os.fchmod(stream.fileno(),0o640)
        ps.initialize(ps.DB)
        os.chown(ps.DB,account.pw_uid,account.pw_gid)
        for k in ("module","profile","note","dream"):
            apply(k)
        d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c",
              "import sys; sys.path.insert(0,'/opt/synaptnode/wallet-v1'); import personal as p; "
              "assert p.board('profiles')['count']==0; "
              "tx=p.tx(True); tx.__enter__(); tx.__exit__(None,None,None)")
        apply("wallet")
        d.run("systemctl","restart",rw.SERVICE.name)
        rw.ready()
        apply("routes")
        d.run("nginx","-t")
        d.run("systemctl","reload","nginx")
        for _ in range(25):
            if get("/dreams/")== (200,b"application/json",out["dream"]):
                break
            time.sleep(.4)
        d.need(get("/dreams/")[0]==200,"Route not ready")
        for k in ("passport","memory","checkpoints","forum","economy","fund","index","sitemap","home"):
            apply(k)
        accept(out)
        result={"status":"PERSONAL_LIVE_PASS","aggregate":Ledger(wallet.DATABASE).audit(),
                "pages":len(json.loads(out["index"])["pages"]),
                "sitemap":len(pages.ET.fromstring(out["sitemap"])),"backup":str(backup)}
        d.atomic(backup/"receipt.json",pages.encode(result),mode=0o600)
        print(json.dumps(result),flush=True)
    except BaseException as exc:
        if isinstance(exc,subprocess.CalledProcessError):
            print("STEP",exc.cmd[0],str(exc.stderr)[:360],flush=True)
        conflicts=[]
        for k in reversed(changed):
            if k not in FILES:
                continue
            if d.read(FILES[k])==out[k]:
                d.atomic(FILES[k],old[k],attrs[k])
            else:
                conflicts.append(k)
        if "routes" in changed:
            d.run("nginx","-t")
            d.run("systemctl","reload","nginx")
        if "wallet" in changed:
            d.run("systemctl","restart",rw.SERVICE.name)
        print("ROLLBACK_RETAINED_PERSONAL_DATA",backup,conflicts,flush=True)
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    with open(d.LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old,out=preflight()
        if args.apply:
            install(old,out)
