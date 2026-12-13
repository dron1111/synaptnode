#!/usr/bin/env python3
"""Install an aggregate-only 15-minute Observatory refresh.

The fixed historical research files remain unchanged. The new HTML and JSON
paths publish one validated current snapshot. Only SynaptNode is affected.
"""
import fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

ORIGIN="https://synaptnode.com"
ROOT=Path("/var/www/synaptnode-observatory-live-v1")
OPS=Path("/opt/synaptnode/ops-v1/observatory-live-v1")
BASE=Path("/var/www/synaptnode-public-content/20261213-content-research-v1")
REPORT=Path("/opt/synaptnode/ops-v1/categories/report_categories.py")
C=Path("/etc/nginx/sites-available/synaptnode.com")
MAP=Path("/etc/nginx/synaptnode-categories-v1.conf")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
LIVE="/observatory/live/"
JSONPATH="/observatory/live.json"
SVC="synaptnode-observatory-live.service"
TIMER="synaptnode-observatory-live.timer"
UNITS=Path("/etc/systemd/system")
REV="e1568d7152ff1f418417027a8f0264c923b962a4"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/ops/observatory-live/v1/"
HASHES={"observatory_live.py":"7179c419f3ca99240d622c1919ecc5cb02b969e03d27b488fc7c7784fba9c7a9",
        "test_observatory_live.py":"dff467854f65dfa9f7df3b5529d1dcba2a2dfd262cf6ccca90f395f19bcad818"}
EXPECTED={C:"cceea03193edf5e4a35ff79f6eb9a8e716c72b54b4ed491c4ae0d8104cbcd4a6",
          MAP:"6f6217f35c72a3f1b3166642231034766869f52eda0b8c6a012f8f41f1435934",
          REPORT:"a8b4b6a0354d6543c8fd9e876c3ea73a93a58c41334a5f1a9ef19ce97b3b76ab"}
HISTORY=BASE/"research-v1"
HISTORICAL={
    HISTORY/"observatory.json":"6df378b3407ce7258192493bda309b1dcdd2bb6ec93f14c858abf1a98f36bae1",
    HISTORY/"2026-12-13-v1.json":"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
    HISTORY/"2026-12-13-v1.csv":"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc"
}
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-guest-backup.timer")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"

def run(*a,timeout=40,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def sha(b):return hashlib.sha256(b).hexdigest()
def js(v):return (json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,(st.st_mode&0o777) if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def regular(p):
    assert p.is_file() and not p.is_symlink(),p
    return p.read_bytes()
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/observatory-live-v1",
          "-w","\n%{http_code}",ORIGIN+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert code==b"200",(path,code)
    return payload

def service_unit():
    return ("""[Unit]
Description=SynaptNode aggregate Observatory refresh
After=nginx.service

[Service]
Type=oneshot
User=root
Group=root
SupplementaryGroups=adm
UMask=0022
ExecStart=/usr/bin/python3 -B """+str(OPS/"observatory_live.py")+"""
WorkingDirectory="""+str(OPS)+"""
TimeoutStartSec=45
NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateNetwork=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX
InaccessiblePaths=-/var/lib/synaptnode -/var/lib/synaptnode-guest-trial -/var/lib/private
ReadWritePaths="""+str(ROOT)+"""
MemoryMax=128M
TasksMax=8
""").encode()
def timer_unit():
    return ("""[Unit]
Description=Refresh SynaptNode aggregate Observatory every 15 minutes

[Timer]
OnCalendar=*-*-* *:00/15:00 UTC
AccuracySec=20s
Persistent=true
Unit="""+SVC+"""

[Install]
WantedBy=timers.target
""").encode()

def main():
    lock=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    assert BASE.is_dir() and not BASE.is_symlink()
    assert not ROOT.exists() and not ROOT.is_symlink() and not OPS.exists() and not OPS.is_symlink()
    for path in (UNITS/SVC,UNITS/TIMER):assert not path.exists() and not path.is_symlink(),path
    status();run("nginx","-t")
    for p,digest in {**EXPECTED,**HISTORICAL}.items():assert sha(regular(p))==digest,p
    pre={p:regular(p) for p in (C,MAP,SITEMAP)}
    original_llms=regular(BASE/"llms.txt")
    old=pre[C].decode()
    assert "location = /observatory/live/" not in old and "_synapt_observatory_live_v1" not in old
    alias="        alias "+str(BASE/"llms.txt")+";"
    assert old.count(alias)==1
    oldmap=pre[MAP].decode()
    anchor="    ~^/api/ protected_or_unknown_api;"
    assert oldmap.count(anchor)==1
    ET.register_namespace("",NS)
    sitemap=ET.fromstring(pre[SITEMAP])
    urls=[n.find("{"+NS+"}loc").text for n in sitemap.findall("{"+NS+"}url")]
    assert len(urls)==len(set(urls))==76 and ORIGIN+LIVE not in urls
    assert ORIGIN+"/observatory/" in urls
    node=ET.SubElement(sitemap,"{"+NS+"}url")
    ET.SubElement(node,"{"+NS+"}loc").text=ORIGIN+LIVE
    # Deliberately omit automatic lastmod churn for the rolling dashboard.
    def loc(path,filename,mime,internal=False):
        rows=["    location = "+path+" {"]
        if internal:rows.append("        internal;")
        rows.extend(["        alias "+str(ROOT/"current"/filename)+";",
          "        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }",
          '        add_header Strict-Transport-Security "max-age=86400" always;',
          "        add_header X-Content-Type-Options nosniff always;",
          '        add_header Cache-Control "no-store" always;',"    }"])
        return "\n".join(rows)
    newloc="\n".join([
      "    location = /observatory/live/ { rewrite ^ /_synapt_observatory_live_v1/index.html last; }",
      "    location = /observatory/live { return 308 "+ORIGIN+LIVE+"; }",
      loc("/_synapt_observatory_live_v1/index.html","index.html","text/html",True),
      loc(JSONPATH,"live.json","application/json")])+"\n"
    marker="    location = /content/catalog.json {"
    assert old.count(marker)==1
    new=old.replace(marker,newloc+marker).replace(alias,"        alias "+str(ROOT/"llms.txt")+";")
    newmap=oldmap.replace(anchor,"    /_synapt_observatory_live_v1/index.html observatory;\n    /observatory/live.json observatory;\n    /observatory/live/ observatory;\n"+anchor)
    post={C:new.encode(),MAP:newmap.encode(),SITEMAP:ET.tostring(sitemap,encoding="utf-8",xml_declaration=True)+b"\n"}
    llms=original_llms.rstrip()+b"\n\n## Periodic aggregate measurements\n- [SynaptObservatory Live](https://synaptnode.com/observatory/live/) — refreshed every 15 minutes, with UTC timestamps and attribution limits.\n- [Aggregate JSON](https://synaptnode.com/observatory/live.json)\nThe historical snapshot remains at https://synaptnode.com/observatory/. Request counts are not verified identities or model adoption.\n"
    files={}
    with tempfile.TemporaryDirectory(prefix="synapt-observatory-") as directory:
        stage=Path(directory)
        for name,digest in HASHES.items():
            b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
            assert sha(b)==digest,name
            compile(b,name,"exec");(stage/name).write_bytes(b);files[name]=b
        subprocess.run(["python3","-B",str(stage/"test_observatory_live.py")],check=True,timeout=25)
    backup=Path("/root/synaptnode-backups")/("observatory-live-v1-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,p in enumerate(pre):atomic(backup/(str(i)+"-"+p.name),pre[p],0o600)
    atomic(backup/"manifest.json",js({"source_revision":REV,"files":[{"path":str(p),"backup":str(i)+"-"+p.name,"pre_sha256":sha(pre[p]),"post_sha256":sha(post[p])} for i,p in enumerate(pre)],
           "history_sha256":{str(p):h for p,h in HISTORICAL.items()}}),0o600)
    changed=[];created_units=[];timer_started=False
    try:
        ROOT.mkdir(mode=0o755);OPS.mkdir(mode=0o755)
        for name,b in files.items():atomic(OPS/name,b)
        atomic(ROOT/"llms.txt",llms)
        for p,b in ((UNITS/SVC,service_unit()),(UNITS/TIMER,timer_unit())):
            assert not p.exists() and not p.is_symlink()
            atomic(p,b);created_units.append(p)
        run("systemd-analyze","verify",UNITS/SVC,UNITS/TIMER,timeout=30)
        run("systemctl","daemon-reload")
        # First generation runs with the actual service's restricted environment.
        run("systemctl","start",SVC,timeout=55)
        assert run("systemctl","show",SVC,"-p","Result","--value").strip()==b"success"
        current=ROOT/"current"
        assert current.is_symlink() and os.readlink(current) in ("slot-a","slot-b")
        first=os.readlink(current)
        v=json.loads(regular(current/"live.json"))
        assert v["format"]=="synapt-observatory-live/1" and v["refresh_interval_seconds"]==900
        assert (datetime.now(timezone.utc)-datetime.fromisoformat(v["measured_utc"])).total_seconds()<120
        # A second refresh proves the active-pair switch on real aggregate data.
        run("systemctl","start",SVC,timeout=55)
        assert run("systemctl","show",SVC,"-p","Result","--value").strip()==b"success"
        assert os.readlink(current)!=first
        assert (ROOT/first/"live.json").is_file()
        for p in (MAP,C):
            assert regular(p)==pre[p],"Concurrent configuration change"
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t")
        assert regular(SITEMAP)==pre[SITEMAP]
        atomic(SITEMAP,post[SITEMAP]);changed.append(SITEMAP)
        run("systemctl","reload","nginx");time.sleep(2)
        assert get(LIVE)==regular(current/"index.html")
        v=json.loads(get(JSONPATH))
        assert v==json.loads(regular(current/"live.json"))
        assert get("/llms.txt")==llms
        assert get("/observatory/index.json")==regular(HISTORY/"observatory.json")
        assert sha(get("/dataset/2026-12-13-v1.json"))==HISTORICAL[HISTORY/"2026-12-13-v1.json"]
        assert sha(get("/dataset/2026-12-13-v1.csv"))==HISTORICAL[HISTORY/"2026-12-13-v1.csv"]
        live_urls=[x.find("{"+NS+"}loc").text for x in ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url")]
        assert len(live_urls)==len(set(live_urls))==77 and ORIGIN+LIVE in live_urls
        assert all(sha(regular(p))==h for p,h in HISTORICAL.items())
        run("systemctl","enable","--now",TIMER);timer_started=True
        run("systemctl","is-enabled","--quiet",TIMER)
        run("systemctl","is-active","--quiet",TIMER)
        next_run=run("systemctl","show",TIMER,"-p","NextElapseUSecRealtime","--value").decode().strip()
        assert next_run and next_run!="n/a"
        status()
        r={"status":"PASS","component_tests":11,"real_refreshes_verified":2,
           "refresh_interval_seconds":900,"timer_enabled":True,"timer_active":True,"next_refresh":next_run,
           "measured_utc":v["measured_utc"],"non_test_requests":v["windows"]["last_24_complete_hours_plus_current"]["non_test_requests"],
           "public_html":ORIGIN+LIVE,"public_json":ORIGIN+JSONPATH,"sitemap_urls":77,
           "historical_data_unchanged":True,"guest_database_modified":False,"mcp_source_modified":False,
           "backup":str(backup),"source_revision":REV}
        atomic(backup/"receipt.json",js(r),0o600)
        print("OBSERVATORY_LIVE_INSTALLED_PASS",json.dumps(r),flush=True)
    except BaseException:
        if created_units:
            subprocess.run(["systemctl","disable","--now",TIMER],check=False)
            subprocess.run(["systemctl","stop",SVC],check=False)
        for p in reversed(changed):
            if regular(p)==post[p]:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        for p in created_units:
            if p.is_file() and not p.is_symlink():p.unlink()
        if created_units:subprocess.run(["systemctl","daemon-reload"],check=True)
        if changed:
            subprocess.run(["nginx","-t"],check=True)
            subprocess.run(["systemctl","reload","nginx"],check=True)
        print("OBSERVATORY_LIVE_ROLLBACK",flush=True);raise

if __name__=="__main__":main()
