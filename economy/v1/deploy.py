#!/usr/bin/env python3
"""Install an empty private ledger and publish static, audited metadata only."""
import argparse, datetime as dt, fcntl, hashlib, json, os, shutil, stat, subprocess, tempfile, time
from pathlib import Path
from ledger import Ledger
import public as pub

ORIGIN=pub.ORIGIN
HERE=Path(__file__).resolve().parent
CODE=Path("/opt/synaptnode/economy-v1")
DATA=Path("/var/lib/synaptnode-economy-v1")
WEB=Path("/var/www/synaptnode-economy-v1")
BACKUP=Path("/root/synaptnode-backups")
LOCK=Path("/run/lock/synaptnode-content.lock")
FILES={"routes":Path("/etc/nginx/snippets/synaptnode-machine-pages-v1-routes.conf"),
       "index":Path("/var/www/synaptnode-machine-pages-v1/page-index.json"),
       "home":Path("/var/www/synaptnode-public-content/20261213-content-research-v1/home.json"),
       "sitemap":Path("/var/www/synaptnode-discovery/sitemap.xml")}
PINS={"routes":"89433179d909050d20c343e316a63397c67b8183dc7bf467d70f07ef32327b81",
      "index":"19d420b760797f5518031f88e3c43923b6567c876e4bda82b7aedc16512294fc",
      "home":"c51375141123e18932bc2bb800535138a054728db19adea0200b4bd3597d24a9",
      "sitemap":"1e3c1dacd267b8a2a827ddb74810793f283d68ed17e9ff11c2672fd4536aff6d"}
PUBLIC={"/economy/":"economy.json","/economy/policy.json":"policy.json","/economy/summary.json":"summary.json"}
META={"/page-index.json":"index","/":"home","/.well-known/synapt-node.json":"home","/sitemap.xml":"sitemap"}
SOURCE=("ledger.py","policy.json","cli.py","public.py")
UA="SynaptNode-Stats-Test/economy-v1"

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):
    s=p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and p.resolve()==p and s.st_size<=524288,"Unexpected file "+str(p))
    return p.read_bytes()
def run(*a,timeout=30):return subprocess.run(a,check=True,timeout=timeout,text=True,capture_output=True).stdout
def get(path,method="GET"):
    need(path in PUBLIC or path in META or path in ("/human/","/captcha/","/_synapt_economy_v1/economy.json"),"Unexpected public path")
    args=["curl","--silent","--show-error","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","4","--max-time","12","--max-filesize","524288","-A",UA,"-w","\n%{http_code}\t%{content_type}"]
    if method=="HEAD":args.append("--head")
    if method=="POST":args.extend(["-X","POST","--data",""])
    raw=subprocess.check_output(args+[ORIGIN+path],timeout=15)
    data,meta=raw.rsplit(b"\n",1);status,mime=meta.decode().split("\t",1)
    return int(status),mime.split(";",1)[0].strip(),data
def config(root=WEB):
    lines=["\n# SynaptCoin closed-loop economy metadata V1",
           "location = /economy/ { rewrite ^ /_synapt_economy_v1/economy.json last; }"]
    for path,name in PUBLIC.items():
        internal=path=="/economy/"
        lines.extend(["location = "+("/_synapt_economy_v1/economy.json" if internal else path)+" {"])
        if internal:lines.append("    internal;")
        lines.extend(["    alias "+str(root/name)+";","    types {}","    default_type application/json;","    charset utf-8;",
         "    limit_except GET { deny all; }",'    add_header Strict-Transport-Security "max-age=86400" always;',
         "    add_header X-Content-Type-Options nosniff always;",
         '    add_header Content-Security-Policy "default-src \'none\'; base-uri \'none\'; frame-ancestors \'none\'" always;',
         '    add_header Cache-Control "no-store" always;',"}"])
    return ("\n".join(lines)+"\n").encode()
def atomic(p,raw,attrs=None,mode=0o644):
    fd,tmp=tempfile.mkstemp(prefix=".economy-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw);stream.flush()
            if attrs:
                os.fchown(stream.fileno(),attrs.st_uid,attrs.st_gid)
                os.fchmod(stream.fileno(),stat.S_IMODE(attrs.st_mode))
            else:os.fchmod(stream.fileno(),mode)
            os.fsync(stream.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def accept(docs):
    for p,n in PUBLIC.items():
        code,mime,raw=get(p)
        need((code,mime,raw)==(200,"application/json",docs[n]),"Public mismatch "+p+" HTTP "+str(code)+" "+mime)
    need(get("/economy/","HEAD")[:2]==(200,"application/json"),"HEAD mismatch")
    need(get("/economy/","POST")[0] in (403,405),"Unexpected write route")
    need(get("/_synapt_economy_v1/economy.json")[0]==404,"Internal path exposed")
def wait_ready(docs):
    deadline=time.monotonic()+15
    while True:
        try:accept(docs);return
        except (RuntimeError,subprocess.SubprocessError) as error:
            if time.monotonic()>=deadline:raise RuntimeError("Not ready: "+str(error))
            time.sleep(.5)
def preflight():
    need(os.geteuid()==0 and run("hostname").strip().lower() in ("183263","183263.com"),"Unexpected host")
    need(shutil.disk_usage("/").free>=2*1024**3,"Disk minimum")
    need(all(not p.exists() and not p.is_symlink() for p in (CODE,DATA,WEB)),"Existing economy paths; stop")
    need(BACKUP.is_dir() and not BACKUP.is_symlink(),"Backup directory")
    old={k:read(p) for k,p in FILES.items()}
    for k,data in old.items():need(sha(data)==PINS[k],"Production preimage differs "+k)
    for p,k in META.items():need(get(p)[0]==200 and get(p)[2]==old[k],"Public preimage differs "+p)
    for p in PUBLIC:need(get(p)[0]==404,"Public route exists "+p)
    keep={p:get(p) for p in ("/human/","/captcha/")}
    need(all(v[:2]==(200,"application/json") for v in keep.values()),"Previous sections unavailable")
    run("nginx","-t")
    out=pub.extend(json.loads(old["index"]),json.loads(old["home"]),old["sitemap"])
    out["routes"]=old["routes"]+config()
    need(len(out["index"])<=524288,"Directory size limit")
    return old,out,keep
def install(old,out,keep):
    attrs={k:p.lstat() for k,p in FILES.items()}
    backup=Path(tempfile.mkdtemp(prefix="synapt-economy-v1-",dir=BACKUP))
    manifest={}
    for k,p in FILES.items():
        need(read(p)==old[k],"Concurrent edit")
        q=backup/(k+".pre")
        atomic(q,old[k],mode=0o600);need(read(q)==old[k],"Backup mismatch")
        manifest[k]={"target":str(p),"backup":q.name,"before":sha(old[k]),"after":sha(out[k])}
    atomic(backup/"plan.json",pub.encode(manifest),mode=0o600)
    changed=[];created=[];reload_attempted=False
    try:
        for folder,mode in ((CODE,0o700),(DATA,0o700),(WEB,0o755)):
            folder.mkdir(mode=mode);created.append(folder);folder.chmod(mode)
        for n in SOURCE:atomic(CODE/n,read(HERE/n),mode=0o600)
        ledger=Ledger(DATA/"synapt-economy.sqlite3");genesis=ledger.init()
        need(genesis["wallets"]==genesis["issued"]==genesis["ledger_entries"]==0,"Nonempty genesis")
        docs=pub.documents(ledger)
        for n,raw in docs.items():atomic(WEB/n,raw)
        need(read(FILES["routes"])==old["routes"],"Concurrent route edit")
        atomic(FILES["routes"],out["routes"],attrs["routes"]);changed.append("routes")
        run("nginx","-t");reload_attempted=True;run("systemctl","reload","nginx")
        wait_ready(docs)
        for k in ("index","home","sitemap"):
            need(read(FILES[k])==old[k],"Concurrent metadata edit")
            atomic(FILES[k],out[k],attrs[k]);changed.append(k)
        for p,k in META.items():need(get(p)[0]==200 and get(p)[2]==out[k],"Public metadata mismatch "+p)
        accept(docs)
        for p,v in keep.items():need(get(p)==v,"Previous pilot changed "+p)
        need(ledger.audit()["ledger_entries"]==0,"Unexpected genesis activity")
        receipt={"format":"synapt-economy-install/1","status":"LIVE_PASS","utc":dt.datetime.now(dt.timezone.utc).isoformat(),
                 "pages":json.loads(out["index"])["counts"]["pages"],"genesis":genesis,"backup":str(backup),
                 "preimages":manifest,"public_files":{n:sha(raw) for n,raw in docs.items()},
                 "scope":"Private operator-only ledger and public static snapshot. No account enrollment, wallet credits, money, or public mutation endpoints."}
        atomic(backup/"receipt.json",pub.encode(receipt),mode=0o600)
        print("SYNAPT_ECONOMY_LIVE_PASS",json.dumps(receipt),flush=True)
    except BaseException:
        conflicts=[]
        for k in reversed(changed):
            try:
                need(read(FILES[k])==out[k],"Concurrent modification")
                saved=read(backup/manifest[k]["backup"]);need(saved==old[k],"Backup mismatch")
                atomic(FILES[k],saved,attrs[k])
            except (OSError,RuntimeError):conflicts.append(k)
        if "routes" not in conflicts:
            run("nginx","-t")
            if reload_attempted:run("systemctl","reload","nginx")
        # Retain new directories and the private ledger for review after a failed
        # install; do not erase accounting data, even if it should be empty.
        print("SYNAPT_ECONOMY_ROLLED_BACK",str(backup),"retained_new_dirs",[str(p) for p in created],flush=True)
        if conflicts:raise RuntimeError("Rollback requires review "+repr(conflicts))
        raise
def main(apply=False):
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old,out,keep=preflight()
        print("SYNAPT_ECONOMY_PREFLIGHT_PASS",json.loads(out["index"])["counts"],flush=True)
        if apply:install(old,out,keep)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");main(p.parse_args().apply)
