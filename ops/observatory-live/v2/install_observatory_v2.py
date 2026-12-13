#!/usr/bin/env python3
"""Install additive crawler and MCP aggregates into the existing Observatory refresh.

No new endpoint, timer, access rule, service privilege, or individual visitor data.
"""
import fcntl, hashlib, json, os, shutil, subprocess, tempfile
from datetime import datetime, timezone
from pathlib import Path

BASE=Path("/opt/synaptnode/ops-v1/observatory-live-v1")
MAIN=BASE/"observatory_live.py"
ROOT=Path("/var/www/synaptnode-observatory-live-v1")
SVC="synaptnode-observatory-live.service"
TIMER="synaptnode-observatory-live.timer"
REV="61aac6e17fc9982000554e167d860b4380aec230"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/ops/observatory-live/v2/"
HASHES={"observatory_live.py":"94a7f54d5b529b6203205c964e6000a124e883231d77fb7f290a75733d11471e",
        "observatory_engagement.py":"bf057040a680b7b4d2e4505475357b8c679a191c831820074a7fdca86eeb26be",
        "test_observatory_engagement.py":"1e853e295eaf0de87c2a574dd9286389e3c787fab45122adf83525067dcfea9b"}
EXPECTED={
 MAIN:"7179c419f3ca99240d622c1919ecc5cb02b969e03d27b488fc7c7784fba9c7a9",
 BASE/"test_observatory_live.py":"dff467854f65dfa9f7df3b5529d1dcba2a2dfd262cf6ccca90f395f19bcad818",
 Path("/opt/synaptnode/ops-v1/crawler-verify-v1/crawler_verify.py"):"9e5722be81d2aa06de8649096c9244585d0ded707c1c147d3ce399d7669444b9",
 Path("/opt/synaptnode/mcp-discovery/report_mcp_telemetry.py"):"59fc95365907d68dadb82b1effccabb17e33f3a90395658204485c2ba7737301",
 Path("/opt/synaptnode/mcp-discovery/mcp_telemetry.py"):"f91dc238c9765882d4ef96e4758a3884268bc269b95e4fbe52df214da07c96ef",
 Path("/opt/synaptnode/mcp-discovery/synapt_mcp.py"):"fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966",
 Path("/etc/nginx/sites-available/synaptnode.com"):"e4bc9239baca0d09062f55e18456c9bc851f5157409c20685625639f7fed589a",
 Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1/observatory.json"):"6df378b3407ce7258192493bda309b1dcdd2bb6ec93f14c858abf1a98f36bae1",
 Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1/2026-12-13-v1.json"):"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
 Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1/2026-12-13-v1.csv"):"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc"
}
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service",TIMER,"synaptnode-crawler-verify.timer")

def run(*a,timeout=40,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def sha(b):return hashlib.sha256(b).hexdigest()
def js(v):return (json.dumps(v,indent=2,ensure_ascii=False)+"\n").encode()
def regular(p):
    assert p.is_file() and not p.is_symlink(),p
    return p.read_bytes()
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
    run("systemctl","is-enabled","--quiet",TIMER)
def get(path):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/observatory-v2",
          "-w","\n%{http_code}","https://synaptnode.com"+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert code==b"200",(path,code)
    return payload

def main():
    lock=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    status()
    for p,d in EXPECTED.items():assert sha(regular(p))==d,p
    for name in HASHES:
        if name!=MAIN.name:assert not (BASE/name).exists() and not (BASE/name).is_symlink()
    unit=run("systemctl","cat",SVC);timer=run("systemctl","cat",TIMER)
    original=regular(MAIN)
    candidate={}
    with tempfile.TemporaryDirectory(prefix="synapt-observatory-v2-") as d:
        stage=Path(d)
        for name,digest in HASHES.items():
            b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
            assert sha(b)==digest
            compile(b,name,"exec");(stage/name).write_bytes(b);candidate[name]=b
        (stage/"test_observatory_live.py").write_bytes(regular(BASE/"test_observatory_live.py"))
        subprocess.run(["python3","-B","-m","unittest","-v"],cwd=stage,check=True,timeout=30)
    backup=Path("/root/synaptnode-backups")/("observatory-v2-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    atomic(backup/MAIN.name,original,0o600)
    atomic(backup/"manifest.json",js({"source_revision":REV,"pre_sha256":sha(original),
           "post_sha256":HASHES,"existing_files":{str(p):h for p,h in EXPECTED.items()},
           "service_definition_sha256":sha(unit),"timer_definition_sha256":sha(timer)}),0o600)
    changed=[]
    try:
        assert all(sha(regular(p))==h for p,h in EXPECTED.items())
        for name in ("observatory_engagement.py","test_observatory_engagement.py",MAIN.name):
            p=BASE/name
            if name!=MAIN.name:assert not p.exists() and not p.is_symlink()
            atomic(p,candidate[name]);changed.append(name)
        run("systemctl","start",SVC,timeout=55)
        assert run("systemctl","show",SVC,"-p","Result","--value").strip()==b"success"
        current=ROOT/"current"
        assert current.is_symlink() and os.readlink(current) in ("slot-a","slot-b")
        v=json.loads(get("/observatory/live.json"))
        assert v["format"]=="synapt-observatory-live/1" and v["refresh_interval_seconds"]==900
        assert (datetime.now(timezone.utc)-datetime.fromisoformat(v["measured_utc"])).total_seconds()<120
        c=v["crawler_verification"];m=v["mcp_tool_usage"]
        assert c["status"]==m["status"]=="ok",(c["status"],m["status"])
        assert m["known_tools"]==14 and len(m["by_tool"])==14
        assert c["source_lists"]["total"]==8
        h=get("/observatory/live/")
        assert b"Crawler origin range matching" in h and b"MCP tool handler usage" in h
        assert b"Do not divide or join them" in h
        status()
        assert run("systemctl","cat",SVC)==unit and run("systemctl","cat",TIMER)==timer
        assert all(sha(regular(p))==digest for p,digest in EXPECTED.items() if p!=MAIN)
        result={"status":"PASS","revision":REV,"component_tests":24,"real_refresh_verified":True,
                "same_endpoint":True,"timer_unchanged":True,"service_definition_unchanged":True,
                "nginx_unchanged":True,"mcp_unchanged":True,"historical_data_unchanged":True,
                "measured_utc":v["measured_utc"],"crawler_requests":c["non_test_requests"],
                "crawler_by_outcome":c["by_outcome"],"mcp_unlabelled_calls":m["unlabelled_calls"],
                "mcp_test_calls":m["test_calls"],"mcp_unknown_context_calls":m["unknown_context_calls"],
                "next_refresh":run("systemctl","show",TIMER,"-p","NextElapseUSecRealtime","--value").decode().strip(),
                "backup":str(backup)}
        atomic(backup/"receipt.json",js(result),0o600)
        print("OBSERVATORY_V2_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for name in reversed(changed):
            p=BASE/name
            if regular(p)!=candidate[name]:
                print("CONCURRENT_CHANGE_REVIEW_REQUIRED",name,flush=True)
                break
            if name==MAIN.name:atomic(p,original)
            else:p.unlink()
        if regular(MAIN)==original:run("systemctl","start",SVC,timeout=55)
        print("OBSERVATORY_V2_ROLLBACK",flush=True);raise

if __name__=="__main__":main()
