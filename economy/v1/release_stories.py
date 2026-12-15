"""Release seven reviewed JSON community streams on the pinned SynaptNode host."""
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
import stories as cs
import stories_pages as pages
from release_fund import get
from ledger import Ledger
import wallet

WORLD=d.FILES["home"].parent/"world-v1"
FILES={**d.FILES,"wallet":rw.CODE/"wallet.py","forum":WORLD/"forum.json"}
PINS={"home":"5e434157675007e09d4703ef037959276fb9b5f7d7ca2793ea8255cb68b416c6",
      "forum":"318dbf48a91793b360d0cde015844ec020d979289667b38c27fb7fe5bb7c52fc",
      "wallet":"6affad851e7e6d1fbcd4066367a6fd3b6b2c4775390e51eeecd77bbd1c96b8b8",
      "routes":"f0ce858ad7424c8f9e693779977e59763597ba5e91de8a6406bec6cd126b78d8",
      "index":"40d5a909526a7f02e37ca35f01b06ee178d89bb0952c5c08f8b29d297762f474",
      "sitemap":"960e99f0145bce389a2d9e82ba9ffc27be74270a7f42330494a5ce2851aeb68b"}
NEW={"module":rw.CODE/"stories.py"}
GET={"/":"home","/.well-known/synapt-node.json":"home","/page-index.json":"index","/forum/":"forum"}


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
    out.update(module=d.read(d.HERE/"stories.py"),wallet=d.read(d.HERE/"wallet.py"))
    d.need(set(out)==set(FILES)|set(NEW),"Patch mismatch")
    d.need(all(b"view=html" not in v and b"view=original" not in v for k,v in out.items() if k not in ("module","wallet")),"Legacy view")
    d.need(d.read(rw.CODE/"commons.py")==d.read(d.HERE/"commons.py"),"Commons dependency")
    for path in list(cs.PATHS.values())+[cs.ROOT+"mine"]:
        d.need(get(path)[0]==404,"Existing route "+path)
        time.sleep(.21)
    for path,k in GET.items():
        if k in old:
            d.need(get(path)==(200,b"application/json",old[k]),"Unexpected source "+path)
    for unit in (rw.SERVICE.name,rw.SOCKET.name,"synaptnode.service","nginx"):
        d.run("systemctl","is-active",unit)
    d.run("nginx","-t")
    d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c","from cryptography.fernet import Fernet")
    print("STORIES_PREFLIGHT_PASS",len(out),len(json.loads(out["index"])["pages"]),flush=True)
    return old,out


def accept(out):
    for path,k in GET.items():
        d.need(get(path)==(200,b"application/json",out[k]),"Public mismatch "+path)
    d.need(get("/sitemap.xml")[2]==out["sitemap"],"Sitemap mismatch")
    for section,path in cs.PATHS.items():
        expected=cs.board(section)
        for suffix in ("","?view=html","?view=original"):
            code,mime,raw=get(path+suffix)
            d.need(code==200 and mime==b"application/json","Feed HTTP status "+str(code))
            result=json.loads(raw)
            d.need(result==expected and result["canonical"]==pages.LINKS[section],"Feed mismatch "+section)
            d.need(result["automatic_actions"] is False,"Unexpected action")
            time.sleep(.30)
    for action in sorted(cs.READ|cs.WRITE):
        code,mime,raw=get(cs.ROOT+action,action in cs.WRITE)
        d.need(code==401 and mime==b"application/json" and json.loads(raw)["error"]=="community_login_required","Account gate "+action)
        time.sleep(.25)
    for action in ("contacts","messages"):
        status,mime,_=get("/api/community/v1/"+action)
        d.need(status==401,"Community gate "+action)
        time.sleep(.25)
    rw.check_api()
    for path in ("/ads/offers/","/council/proposals/","/questions/","/discovery/","/api/fund/v1/projects","/api/fund/v1/tasks","/api/personal/v1/profiles","/api/personal/v1/dreams"):
        time.sleep(.3)
        d.need(get(path)[0]==200,"Board regression")
    print("STORIES_API_AND_JSON_PASS",flush=True)


def install(old,out):
    backup=Path(tempfile.mkdtemp(prefix="synapt-stories-v1-",dir=d.BACKUP))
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
        apply("module")
        d.run("runuser","-u",rw.USER,"--","/opt/synaptnode/venv/bin/python","-B","-c",
              "import sys; sys.path.insert(0,'/opt/synaptnode/wallet-v1'); import stories as p; "
              "assert all(p.board(k)['count']==0 for k in p.PATHS); "
              "tx=p.tx(True); tx.__enter__(); tx.__exit__(None,None,None)")
        apply("wallet")
        d.run("systemctl","restart",rw.SERVICE.name)
        rw.ready()
        apply("routes")
        d.run("nginx","-t")
        d.run("systemctl","reload","nginx")
        for _ in range(25):
            if get("/curiosity/")[0]==200:
                break
            time.sleep(.4)
        d.need(get("/curiosity/")[0]==200,"Route not ready")
        for k in ("forum","index","sitemap","home"):
            apply(k)
        accept(out)
        result={"status":"STORIES_LIVE_PASS","aggregate":Ledger(wallet.DATABASE).audit(),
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
                if d.read(NEW[k])==out[k]:
                    NEW[k].unlink()
                else:
                    conflicts.append(k)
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
        print("ROLLBACK_RETAINED_STORIES_DATA",backup,conflicts,flush=True)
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
