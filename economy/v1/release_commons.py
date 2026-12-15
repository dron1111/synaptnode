"""Release reviewed listings and an advisory council on the pinned SynaptNode host."""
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
import commons as cs
import commons_pages as pages
from release_fund import get
from ledger import Ledger
import wallet

WORLD=d.FILES["home"].parent/"world-v1"
FILES={**d.FILES,"wallet":rw.CODE/"wallet.py","forum":WORLD/"forum.json",
       "ads":WORLD.parent/"ads.json","market":WORLD.parent/"market.json"}
PINS={
 "routes":"af01f8ada0ebc6ded6c8f1eaaeb3973d4b2e5c49f58faa4d2e4602bfcc7509ff",
 "index":"c871d41620c7f364354e48a0dade5c9dd131a2693cbffa56240f5fd8a19ae927",
 "home":"b029c30d802ccf2271f35818cb1ea294bcf91ab3ebc7d58f2c227b3df3373db3",
 "sitemap":"e06d6f20970a50604170a09d9fc87d9ee7f77ed3474e26c29faf00ad27422814",
 "wallet":"493078a74cd6d073df45f16d9a54f57f9ea9d0c833dd05bf0b4d5b9be25c7752",
 "forum":"3cc53e4d331e04c87212ac349332f84952b7a8859a2df14652e5265c48a151bf",
 "ads":"d86591a03483586eddcefde8f7212059f8ac7c2140cc7d989e1570a2889a3dea",
 "market":"c903acf8cb1f8be901f60b31351a81161a55458f570c518fca41f9d4bfbde5ea"}
NEW={"module":rw.CODE/"commons.py","council":d.WEB/"council.json"}
GET={"/":"home","/.well-known/synapt-node.json":"home","/page-index.json":"index",
     "/forum/":"forum","/ads/":"ads","/market/":"market","/council/":"council"}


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
    out.update(module=d.read(d.HERE/"commons.py"),wallet=d.read(d.HERE/"wallet.py"))
    d.need(set(out)==set(FILES)|set(NEW),"Patch mismatch")
    d.need(all(b"view=html" not in v and b"view=original" not in v for k,v in out.items() if k not in ("module","wallet")),"Legacy view")
    for path in list(pages.PATHS.values())+[cs.ROOT+"ads",cs.ROOT+"council"]:
        d.need(get(path)[0]==404,"Existing route "+path)
    for path,k in GET.items():
        if k in old:
            d.need(get(path)==(200,b"application/json",old[k]),"Unexpected source "+path)
    for unit in (rw.SERVICE.name,rw.SOCKET.name,"synaptnode.service","nginx"):
        d.run("systemctl","is-active",unit)
    d.run("nginx","-t")
    d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c","from cryptography.fernet import Fernet")
    print("COMMONS_PREFLIGHT_PASS",len(out),len(json.loads(out["index"])["pages"]),flush=True)
    return old,out


def accept(out):
    for path,k in GET.items():
        d.need(get(path)==(200,b"application/json",out[k]),"Public mismatch "+path)
    d.need(get("/sitemap.xml")[2]==out["sitemap"],"Sitemap mismatch")
    for path in ("/ads/","/council/"):
        for suffix in ("?view=html","?view=original"):
            d.need(get(path+suffix)==(200,b"application/json",out[GET[path]]),"Legacy view")
    for action,path in cs.FEEDS.items():
        for suffix in ("","?view=html","?view=original"):
            code,mime,raw=get(path+suffix)
            d.need(code==200 and mime==b"application/json","Feed HTTP status "+str(code))
            result=json.loads(raw)
            d.need(result["canonical"]==pages.O+path and result["count"]==len(result["items"]),"Feed shape")
            d.need(result["automatic_actions"] is False,"Unexpected action")
            if action=="ads":
                d.need(result["house"]==cs.HOUSE,"First-party notices")
            time.sleep(.28)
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
    print("COMMONS_API_AND_JSON_PASS",flush=True)


def install(old,out):
    backup=Path(tempfile.mkdtemp(prefix="synapt-commons-v1-",dir=d.BACKUP))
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
        for k in ("module","council"):
            apply(k)
        d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c",
              "import sys; sys.path.insert(0,'/opt/synaptnode/wallet-v1'); import commons as p; "
              "assert p.board('ads')['count']==p.board('council')['count']==0; "
              "tx=p.tx(True); tx.__enter__(); tx.__exit__(None,None,None)")
        apply("wallet")
        d.run("systemctl","restart",rw.SERVICE.name)
        rw.ready()
        apply("routes")
        d.run("nginx","-t")
        d.run("systemctl","reload","nginx")
        for _ in range(25):
            if get("/council/")== (200,b"application/json",out["council"]):
                break
            time.sleep(.4)
        d.need(get("/council/")[0]==200,"Route not ready")
        for k in ("forum","ads","market","index","sitemap","home"):
            apply(k)
        accept(out)
        result={"status":"COMMONS_LIVE_PASS","aggregate":Ledger(wallet.DATABASE).audit(),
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
        print("ROLLBACK_RETAINED_COMMONS_DATA",backup,conflicts,flush=True)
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
