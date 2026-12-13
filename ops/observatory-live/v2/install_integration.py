#!/usr/bin/env python3
"""Transactional additive Observatory integration, preserving V1 API fields."""
import fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path

OPS=Path("/opt/synaptnode/ops-v1/observatory-live-v1")
MAIN=OPS/"observatory_live.py"
ROOT=Path("/var/www/synaptnode-observatory-live-v1")
SVC="synaptnode-observatory-live.service"
TIMER="synaptnode-observatory-live.timer"
REV="2c34806c682352acd9840edd09901e208d437c79"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/ops/observatory-live/v2/"
HASHES={"observatory_sources.py":"fbb2d639fe874f24f632902ed6c8bd063c8a679641d1e308f03c132353e78ab5",
        "test_observatory_sources.py":"e296553189c4ee60fa028fbfb99e2167a944c5ddacb1c60d4cfb0c40e3ac848c"}
HIST=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1")
PINNED={
    MAIN:"7179c419f3ca99240d622c1919ecc5cb02b969e03d27b488fc7c7784fba9c7a9",
    Path("/opt/synaptnode/ops-v1/crawler-verify-v1/crawler_verify.py"):"9e5722be81d2aa06de8649096c9244585d0ded707c1c147d3ce399d7669444b9",
    Path("/opt/synaptnode/mcp-discovery/report_mcp_telemetry.py"):"59fc95365907d68dadb82b1effccabb17e33f3a90395658204485c2ba7737301",
    HIST/"observatory.json":"6df378b3407ce7258192493bda309b1dcdd2bb6ec93f14c858abf1a98f36bae1",
    HIST/"2026-12-13-v1.json":"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
    HIST/"2026-12-13-v1.csv":"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc"
}
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service",TIMER,"synaptnode-crawler-verify.timer")
def run(*a,timeout=40,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    assert p.is_file() and not p.is_symlink(),p
    return p.read_bytes()
def js(v):return (json.dumps(v,indent=2,ensure_ascii=False)+"\n").encode()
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
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12",
          "-sS","-A","SynaptNode-Stats-Test/observatory-integration-v2","-w","\n%{http_code}","https://synaptnode.com"+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert code==b"200",(path,code)
    return payload

def main():
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    assert OPS.is_dir() and not OPS.is_symlink() and ROOT.is_dir() and not ROOT.is_symlink()
    assert (ROOT/"current").is_symlink() and os.readlink(ROOT/"current") in ("slot-a","slot-b")
    status()
    for p,digest in PINNED.items():assert sha(regular(p))==digest,p
    unit=run("systemctl","cat",SVC);timer=run("systemctl","cat",TIMER)
    nginx=Path("/etc/nginx/sites-available/synaptnode.com")
    mcp=Path("/opt/synaptnode/mcp-discovery/synapt_mcp.py")
    unchanged={p:sha(regular(p)) for p in (nginx,mcp)}
    old=regular(MAIN)
    candidate={}
    with tempfile.TemporaryDirectory(prefix="synapt-observatory-v2-") as directory:
        stage=Path(directory)
        for name,digest in HASHES.items():
            assert not (OPS/name).exists() and not (OPS/name).is_symlink(),name
            b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
            assert sha(b)==digest,name
            compile(b,name,"exec");(stage/name).write_bytes(b);candidate[name]=b
        subprocess.run(["python3","-B",str(stage/"test_observatory_sources.py")],check=True,timeout=25)
        sys.path.insert(0,str(stage))
        from observatory_sources import collect_sources
        initial=collect_sources()
        assert initial["crawler_verification"]["available"] and initial["mcp_tool_usage"]["available"],"Source reports unavailable before installation"
        print("BOTH_AGGREGATE_SOURCES_PASS",flush=True)
    text=old.decode()
    marker="from pathlib import Path\n"
    assert text.count(marker)==1
    text=text.replace(marker,marker+"from observatory_sources import collect_sources, augment_html\n")
    marker="    h=render(v)\n"
    assert text.count(marker)==1
    text=text.replace(marker,"    h=augment_html(render(v),v)\n")
    marker="    v=project(json.loads(result.stdout))\n"
    assert text.count(marker)==1
    text=text.replace(marker,marker+"    v.update(collect_sources())\n")
    new=text.encode();compile(new,str(MAIN),"exec")
    candidate[MAIN.name]=new
    backup=Path("/root/synaptnode-backups")/("observatory-integration-v2-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    atomic(backup/MAIN.name,old,0o600)
    atomic(backup/"manifest.json",js({"revision":REV,"pre_sha256":sha(old),"post_sha256":sha(new),"added_files":{n:sha(b) for n,b in candidate.items() if n!=MAIN.name},"historical_hashes":{str(p):h for p,h in PINNED.items() if p!=MAIN},"service_sha256":sha(unit),"timer_sha256":sha(timer)}),0o600)
    changed=[]
    try:
        assert regular(MAIN)==old
        for name in (*HASHES,MAIN.name):
            p=OPS/name
            if name!=MAIN.name:assert not p.exists() and not p.is_symlink()
            atomic(p,candidate[name]);changed.append(name)
        # No timer, unit, network, or permissions changes. A oneshot start is serialized by systemd.
        run("systemctl","start",SVC,timeout=55)
        assert run("systemctl","show",SVC,"-p","Result","--value").strip()==b"success"
        current=ROOT/"current"
        first=os.readlink(current)
        v=json.loads(regular(current/"live.json"))
        if "crawler_verification" not in v:
            # A pre-existing scheduled run may have completed with the old generator.
            run("systemctl","start",SVC,timeout=55)
            first=os.readlink(current);v=json.loads(regular(current/"live.json"))
        assert v["format"]=="synapt-observatory-live/1" and v["refresh_interval_seconds"]==900
        assert v["crawler_verification"]["available"] and v["mcp_tool_usage"]["available"],"Restricted service could not collect both sources"
        assert len(v["mcp_tool_usage"]["tools"])==15
        run("systemctl","start",SVC,timeout=55)
        assert run("systemctl","show",SVC,"-p","Result","--value").strip()==b"success"
        v=json.loads(get("/observatory/live.json"))
        assert v["crawler_verification"]["available"] and v["mcp_tool_usage"]["available"]
        h=get("/observatory/live/")
        assert b"Crawler origin-range evidence" in h and b"MCP tool usage" in h and b"not a tracked conversion funnel" in h
        assert v["measured_utc"].encode() in h
        assert all(sha(regular(p))==digest for p,digest in PINNED.items() if p!=MAIN)
        assert all(sha(regular(p))==digest for p,digest in unchanged.items())
        assert run("systemctl","cat",SVC)==unit and run("systemctl","cat",TIMER)==timer
        assert sha(get("/observatory/index.json"))==PINNED[HIST/"observatory.json"]
        assert sha(get("/dataset/2026-12-13-v1.json"))==PINNED[HIST/"2026-12-13-v1.json"]
        status()
        c=v["crawler_verification"];m=v["mcp_tool_usage"]
        r={"status":"PASS","revision":REV,"component_tests":12,"real_refreshes_verified":2,
           "both_sources_available":True,"crawler_claim_categories":len(c["by_claim"]),
           "mcp_known_tools":len(m["tools"])-1,"crawler_observations":c["by_outcome"],"crawler_test_requests":c["test_requests"],
           "mcp_unlabelled_events":m["unlabelled_events"],"mcp_test_events":m["test_events"],"mcp_unknown_context_events":m["unknown_context_events"],
           "measured_utc":v["measured_utc"],"historical_data_unchanged":True,"nginx_unchanged":True,"mcp_source_unchanged":True,
           "service_and_timer_unchanged":True,"backup":str(backup),"main_sha256":sha(new)}
        atomic(backup/"receipt.json",js(r),0o600)
        print("OBSERVATORY_INTEGRATION_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for name in reversed(changed):
            p=OPS/name
            if regular(p)!=candidate[name]:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",name,flush=True)
            elif name==MAIN.name:atomic(p,old)
            else:p.unlink()
        run("systemctl","start",SVC,timeout=55)
        print("OBSERVATORY_INTEGRATION_ROLLBACK",flush=True);raise

if __name__=="__main__":main()
