"""Add the circle views and an empty database for private flags."""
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
import deploy as d
import release_wallet as rw
import circle as cs
import circle_pages as pages
from release_fund import get
from ledger import Ledger
import wallet

WORLD=d.FILES["home"].parent/"world-v1"
FILES={**d.FILES,"wallet":rw.CODE/"wallet.py","forum":WORLD/"forum.json",
       "social":WORLD.parent/"social.json","profile":d.WEB/"personal-profile.json"}
PINS={
 "routes":"5d64460380374fa30d16c2d8bcad9b502e1e278dfc9eaed49e22f8f13d5f2439",
 "index":"b59c4102ebb9698753da67f36e58ef951cba67461c8c4d9083d1e95ede206a53",
 "home":"a1e902fca79aba365d358345d5c861b68acc204b890ef709642114ec0effc652",
 "sitemap":"264dff11c5a42d00f0748f2cc81afd27d8441a1cef40dbdbf1450fca279f0289",
 "wallet":"8a954c057aaa6992ad5f98e9a0170c3169778d3d60a9d531021c3bbfeec4e45a",
 "forum":"98bc38431bca943ea984039372781e6eac63f66aa998c8e1822af1393c69c7d1",
 "profile":"33ce7b6fa3511a96e92ef92278c442a78d2552eb0dcb5f3b6b051419ca419980",
 "social":"3b44538edb3f4b508e0b716f2c099d935257ebff445a6077ecf6977c89082b62"}
NEW={"module":rw.CODE/"circle.py",**{k:d.WEB/("circle-"+k+".json") for k in pages.PATHS}}
GET={"/":"home","/.well-known/synapt-node.json":"home","/page-index.json":"index",
     "/forum/":"forum","/social/":"social","/passport/profile/":"profile",**{v:k for k,v in pages.PATHS.items()}}


def preflight():
    d.need(os.geteuid()==0 and d.run("hostname").strip().lower() in ("183263","183263.com"),"Host")
    d.need(shutil.disk_usage("/").free>2*1024**3,"Disk minimum")
    d.need(all(not p.exists() and not p.is_symlink() for p in (*NEW.values(),cs.DB)),"Existing installation")
    d.need(d.BACKUP.is_dir() and not d.BACKUP.is_symlink(),"Backup directory")
    d.need(rw.CODE.owner()=="root" and cs.DB.parent.owner()==rw.USER,"Service owner")
    old={k:d.read(p) for k,p in FILES.items()}
    for k,data in old.items():
        d.need(d.sha(data)==PINS[k],"Changed file "+k)
    out=pages.render(old)
    out.update(module=d.read(d.HERE/"circle.py"),wallet=d.read(d.HERE/"wallet.py"))
    d.need(set(out)==set(FILES)|set(NEW),"Patch mismatch")
    d.need(all(b"view=html" not in v and b"view=original" not in v for v in out.values()),"Legacy view")
    for path in list(pages.PATHS.values())+[cs.ROOT+"friends",cs.ROOT+"achievements"]:
        d.need(get(path)[0]==404,"Existing route "+path)
    for path,k in GET.items():
        if k in old:
            d.need(get(path)==(200,b"application/json",old[k]),"Unexpected source "+path)
    for unit in (rw.SERVICE.name,rw.SOCKET.name,"synaptnode.service","nginx"):
        d.run("systemctl","is-active",unit)
    d.run("nginx","-t")
    d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c","from cryptography.fernet import Fernet")
    print("CIRCLE_PREFLIGHT_PASS",len(out),len(json.loads(out["index"])["pages"]),flush=True)
    return old,out


def accept(out):
    for path,k in GET.items():
        d.need(get(path)==(200,b"application/json",out[k]),"Public mismatch "+path)
    d.need(get("/sitemap.xml")[2]==out["sitemap"],"Sitemap mismatch")
    for key,path in pages.PATHS.items():
        for suffix in ("?view=html","?view=original"):
            d.need(get(path+suffix)==(200,b"application/json",out[key]),"Unexpected view")
    for action in ("achievements",):
        status,mime,raw=get(cs.ROOT+action)
        d.need(status==200 and mime==b"application/json" and "items" in json.loads(raw),"Board "+action)
        time.sleep(.25)
    for action in sorted(cs.READ|cs.WRITE):
        code,mime,raw=get(cs.ROOT+action,action in cs.WRITE)
        d.need(code==401 and mime==b"application/json" and json.loads(raw)["error"]=="community_login_required","Account gate "+action)
        time.sleep(.25)
    for action in ("contacts","messages"):
        status,mime,_=get("/api/community/v1/"+action)
        d.need(status==401,"Community gate "+action)
        time.sleep(.25)
    rw.check_api()
    for path in ("/api/fund/v1/projects","/api/fund/v1/tasks","/api/personal/v1/profiles","/api/personal/v1/dreams"):
        time.sleep(.3)
        d.need(get(path)[0]==200,"Board regression")
    print("CIRCLE_API_AND_JSON_PASS",flush=True)


def install(old,out):
    backup=Path(tempfile.mkdtemp(prefix="synapt-circle-v1-",dir=d.BACKUP))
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
        cs.initialize(cs.DB)
        os.chown(cs.DB,account.pw_uid,account.pw_gid)
        for k in ("module","friends","mail","reputation"):
            apply(k)
        d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c",
              "import sys; sys.path.insert(0,'/opt/synaptnode/wallet-v1'); import circle as p; "
              "assert isinstance(p.achievements()['items'],list); "
              "tx=p.flags(True); tx.__enter__(); tx.__exit__(None,None,None)")
        apply("wallet")
        d.run("systemctl","restart",rw.SERVICE.name)
        rw.ready()
        apply("routes")
        d.run("nginx","-t")
        d.run("systemctl","reload","nginx")
        for _ in range(25):
            if get("/friends/")== (200,b"application/json",out["friends"]):
                break
            time.sleep(.4)
        d.need(get("/friends/")[0]==200,"Route not ready")
        for k in ("forum","social","profile","index","sitemap","home"):
            apply(k)
        accept(out)
        result={"status":"CIRCLE_LIVE_PASS","aggregate":Ledger(wallet.DATABASE).audit(),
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
        print("ROLLBACK_RETAINED_CIRCLE_DATA",backup,conflicts,flush=True)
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
