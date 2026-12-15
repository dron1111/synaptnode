"""Incremental, pinned rollout. No account creation, credits or external posts."""
from pathlib import Path
import argparse
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time

import deploy as d
import fund
import fund_pages as pages
import release_wallet as rw
import wallet
from ledger import Ledger

HUMAN=Path("/var/www/synaptnode-human-v1")
FILES={**d.FILES,"maps":Path("/etc/nginx/snippets/synaptnode-machine-pages-v1-maps.conf"),
       "human":HUMAN/"human.json","captcha":HUMAN/"captcha.json","economy":d.WEB/"economy.json",
       "wallet":rw.CODE/"wallet.py","ledger":rw.CODE/"ledger.py","operator":d.CODE/"ledger.py"}
PINS={
 "routes":"30fcad286d601e0b5edb098abcf34ec3d5870c71b5ef2bad4af4766fe34b4020",
 "maps":"df7fc2c1b3111ac2767fd3e07f6d865f8bbe86038724e05fffcf3940aa3bb7ae",
 "index":"b6a96a570a74cff2bd7b9d702e83d565edac8c9cd39ce74f3e211a4bff130a5a",
 "home":"9dc67cc42611808bef6dbe63aa72f1c4d0dd973dc82f950c3986bb1449ff5866",
 "sitemap":"3e2d13003767a0f27ebddb0e0506d33ed83e355f5ac560832344c636190bac15",
 "economy":"4ea1782424a80ea6b9e74b56a4295834a7f9646e545548d59b23c4587f535b65",
 "human":"0175b54a377a891fb83692f551e4d8b9692b9ea9ce045d400beeea610345b132",
 "captcha":"cbc884f676ca44dd8a7f289c23012750b12c847025163c1f2c558f4ece8ed052",
 "ledger":"87a965cd10b72cc7e16d85c2692262248662bf56a8fee9faf690cda7aecc4125",
 "wallet":"eaf9c188ac5d86d5cd7b6d57072dddd7cb47eb8155336ee99a30503417c4ae24"}
PINS["operator"]=PINS["ledger"]
NEW={"fund":d.WEB/"fund.json","module":rw.CODE/"fund.py"}
SERVICE=rw.SERVICE.name
GET={"/":"home","/.well-known/synapt-node.json":"home","/page-index.json":"index",
     "/human/":"human","/captcha/":"captcha","/economy/":"economy","/fund/":"fund"}


def get(path,post=False):
    args=["curl","-sS","--max-time","8","--max-filesize","1048576","--noproxy","*",
          "--resolve","synaptnode.com:443:127.0.0.1","-A","SynaptNode-Stats-Test/fund-json",
          "-w","\n%{http_code} %{content_type}"]
    if post:
        args+=["-H","Content-Type: application/json","--data","{}"]
    raw,meta=subprocess.check_output(args+[pages.O+path],timeout=10).rsplit(b"\n",1)
    return int(meta[:3]),meta[4:].split(b";",1)[0],raw


def plan():
    d.need(os.geteuid()==0 and d.run("hostname").strip().lower() in ("183263","183263.com"),"Host")
    d.need(shutil.disk_usage("/").free>2*1024**3,"Disk minimum")
    d.need(not any(p.exists() or p.is_symlink() for p in NEW.values()),"Previous release files")
    for p in d.FILES["index"].parent.glob("page-????????????????????.json"):
        FILES[p.stem]=p
    d.need(sum(k.startswith("page-") for k in FILES)==9,"Descriptor count")
    old={k:d.read(p) for k,p in FILES.items()}
    for k,digest in PINS.items():
        d.need(d.sha(old[k])==digest,"Changed file "+k)
    for k,data in old.items():
        if k.startswith("page-"):
            x=json.loads(data)
            d.need(x["format"]=="synapt-machine-page/1" and x["canonical"].startswith(pages.O+"/") and
                   x["human_view"]==x["canonical"]+"?view=html","Descriptor format "+k)
    d.need(d.read(d.HERE/"policy.json")==d.read(rw.CODE/"policy.json")==d.read(d.CODE/"policy.json"),"Policy drift")
    d.need(d.BACKUP.is_dir() and not d.BACKUP.is_symlink(),"Backup directory")
    ledger=Ledger(wallet.DATABASE)
    initial=ledger.audit()
    with ledger.tx() as db:
        d.need(not db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'fund_%'").fetchall(),"Existing fund schema")
    d.need(get("/fund/")[0]==404 and get("/api/fund/v1/projects")[0]==404,"Existing routes")
    out={**pages.pages(old),**pages.routes(old)}
    out.update(module=d.read(d.HERE/"fund.py"),wallet=d.read(d.HERE/"wallet.py"),
               ledger=d.read(d.HERE/"ledger.py"),operator=d.read(d.HERE/"ledger.py"))
    d.need(set(out)==set(FILES)|set(NEW),"Patch mismatch")
    d.need(all(b"view=html" not in v and b"view=original" not in v for v in out.values()),"Legacy view")
    for unit in (SERVICE,rw.SOCKET.name,"synaptnode.service","nginx"):
        d.run("systemctl","is-active",unit)
    d.run("nginx","-t")
    print("FUND_PREFLIGHT_PASS",initial["wallets"],initial["issued"],len(out),flush=True)
    return old,out,ledger


def accept(out):
    for path,key in GET.items():
        d.need(get(path)==(200,b"application/json",out[key]),"Mismatch "+path)
    d.need(get("/sitemap.xml")[2]==out["sitemap"],"Sitemap mismatch")
    for action in fund.PUBLIC:
        status,mime,raw=get(fund.ROOT+action)
        d.need(status==200 and mime==b"application/json" and "items" in json.loads(raw),"Board "+action)
        time.sleep(.25)
    for action,method in fund.PRIVATE.items():
        code,_,raw=get(fund.ROOT+action,method=="POST")
        d.need(code==401 and json.loads(raw)["error"]=="community_login_required","Account gate "+action)
        time.sleep(.25)
    rw.check_api()
    for path in ("/human/","/captcha/","/publish/","/discovery/","/fund/","/academy/"):
        for suffix in ("?view=html","?view=original"):
            code,mime,raw=get(path+suffix)
            d.need(code==200 and mime==b"application/json" and json.loads(raw),"JSON route "+path)
    print("FUND_API_AND_JSON_PASS",flush=True)


def install(old,out,ledger):
    backup=Path(tempfile.mkdtemp(prefix="synapt-fund-v1-",dir=d.BACKUP))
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
    src=ledger.connect(readonly=True)
    dest=sqlite3.connect(backup/"ledger.sqlite3")
    try:
        src.backup(dest)
        d.need(dest.execute("PRAGMA quick_check").fetchone()[0]=="ok","Snapshot")
    finally:
        src.close()
        dest.close()
    (backup/"ledger.sqlite3").chmod(0o600)
    try:
        # Keep the new database schema on rollback to preserve any acknowledged submissions.
        fund.migrate(ledger)
        for key in ("module","ledger","operator","wallet","fund"):
            apply(key)
        d.run("systemctl","restart",SERVICE)
        rw.ready()
        for key in ("maps","routes"):
            apply(key)
        d.run("nginx","-t")
        d.run("systemctl","reload","nginx")
        for _ in range(25):
            if get("/fund/")== (200,b"application/json",out["fund"]):
                break
            time.sleep(.4)
        d.need(get("/fund/")[0]==200,"Route not ready")
        for key in sorted(k for k in old if k.startswith("page-"))+["captcha","human","economy","index","sitemap","home"]:
            apply(key)
        accept(out)
        result={"status":"FUND_LIVE_PASS","aggregate":ledger.audit(),"pages":len(json.loads(out["index"])["pages"]),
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
            d.run("systemctl","restart",SERVICE)
        print("ROLLBACK_RETAINED_NEW_FILES_AND_LEDGER",backup,conflicts,flush=True)
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    with open(d.LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old,out,ledger=plan()
        if args.apply:
            install(old,out,ledger)
