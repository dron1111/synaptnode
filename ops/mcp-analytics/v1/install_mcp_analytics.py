#!/usr/bin/env python3
"""Transactional install of fixed-category telemetry on the existing MCP service."""
import fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path

BASE=Path("/opt/synaptnode/mcp-discovery")
MAIN=BASE/"synapt_mcp.py"
PY=BASE/"venv/bin/python"
SVC="synaptnode-discovery-mcp.service"
SERVICES=(SVC,"synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-a2a.service","nginx","synaptnode-observatory-live.timer")
REV="b12da55b49d804b05561deee57001911cf5d8f7b"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/ops/mcp-analytics/v1/"
MAIN_SHA="bffe58c726103ebc983f26420911d87178c4f618f15865e06ca20be51c6ae087"
BLOBS={"mcp_telemetry.py":"2c96af889ca22ab42a3ed60c0dbd1bd9e6acb4b4",
       "test_mcp_telemetry.py":"1d1e3cae6c38923f94ffebb34def0b2c691c4ee4",
       "report_mcp_telemetry.py":"e526b8f50193ceb492be01202043eaadeac7b91e",
       "test_report_mcp_telemetry.py":"78ef6c8484abeff0ed8c785f6e870c8cd7ae983b"}
def run(*a,timeout=40,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def sha(b):return hashlib.sha256(b).hexdigest()
def regular(p):
    assert p.is_file() and not p.is_symlink(),p
    return p.read_bytes()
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
def receipt(p,data):
    atomic(p,(json.dumps(data,indent=2,ensure_ascii=False)+"\n").encode(),0o600)
def main():
    lock=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
    old=regular(MAIN);assert sha(old)==MAIN_SHA,"MCP source changed"
    unit=run("systemctl","cat",SVC)
    pinned={p:sha(regular(p)) for p in (BASE/"knowledge_tools.py",BASE/"research_tools.py",BASE/"test_mcp_research_live.py",
           Path("/etc/nginx/sites-available/synaptnode.com"),Path("/opt/synaptnode/ops-v1/observatory-live-v1/observatory_live.py"))}
    assert run(PY,"-B","-c","from importlib.metadata import version;print(version('mcp'))").strip()==b"1.30.0"
    candidate={}
    with tempfile.TemporaryDirectory(prefix="synapt-mcp-metrics-") as directory:
        stage=Path(directory)
        for name,digest in BLOBS.items():
            assert not (BASE/name).exists() and not (BASE/name).is_symlink(),name
            b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
            assert 0<len(b)<=65536 and hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()==digest,name
            compile(b,name,"exec");(stage/name).write_bytes(b);candidate[name]=b
        for name in ("test_mcp_telemetry.py","test_report_mcp_telemetry.py"):
            subprocess.run([str(PY),"-B",str(stage/name)],check=True,timeout=30)
        sys.path.insert(0,str(stage))
        from mcp_telemetry import KNOWN
        assert len(KNOWN)==14
    text=old.decode()
    marker='if __name__ == "__main__":'
    assert text.count(marker)==1
    new=text.replace(marker,"from mcp_telemetry import install_mcp_telemetry\ninstall_mcp_telemetry(server)\n\n"+marker).encode()
    compile(new,str(MAIN),"exec")
    candidate[MAIN.name]=new
    backup=Path("/root/synaptnode-backups")/("mcp-analytics-v1-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    atomic(backup/MAIN.name,old,0o600)
    receipt(backup/"manifest.json",{"revision":REV,"pre_sha256":sha(old),"post_sha256":sha(new),"added_files":{n:sha(b) for n,b in candidate.items() if n!=MAIN.name},"service_definition_sha256":sha(unit),"unchanged_files":{str(p):h for p,h in pinned.items()}})
    changed=[]
    try:
        assert regular(MAIN)==old and all(sha(regular(p))==h for p,h in pinned.items())
        for name in (*BLOBS,MAIN.name):
            p=BASE/name
            if name!=MAIN.name:assert not p.exists() and not p.is_symlink()
            atomic(p,candidate[name]);changed.append(name)
        run("systemctl","restart",SVC)
        time.sleep(2)
        run("systemctl","is-active","--quiet",SVC)
        # Reuse the previously verified fourteen-tool read-only acceptance.
        subprocess.run([str(PY),"-B",str(BASE/"test_mcp_research_live.py")],check=True,timeout=90)
        # One ordinary, labelled invalid-limit check establishes error measurement.
        bad_test="""import json,urllib.request
u='https://synaptnode.com/mcp'
h={'Content-Type':'application/json','Accept':'application/json, text/event-stream','User-Agent':'SynaptNode-Stats-Test/mcp-metrics-v1','MCP-Protocol-Version':'2025-11-25'}
body={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'search_benchmark_results','arguments':{'limit':0}}}
with urllib.request.urlopen(urllib.request.Request(u,data=json.dumps(body).encode(),headers=h),timeout=12) as r:
    v=json.load(r)
assert v['result']['isError'] is True
print('LABELLED_VALIDATION_ERROR_PASS')
"""
        run(PY,"-B","-c",bad_test,timeout=20)
        time.sleep(2)
        metrics=json.loads(run(PY,"-B",BASE/"report_mcp_telemetry.py","--hours","1",timeout=35))
        assert not metrics["row_cap_reached"]
        assert all(metrics["tools"].get(n,{}).get("by_client",{}).get("test",{}).get("outcomes",{}).get("ok",0)>=1 for n in KNOWN),"Missing labelled tool acceptance metrics"
        assert metrics["tools"]["search_benchmark_results"]["by_client"]["test"]["outcomes"].get("error",0)>=1
        for s in SERVICES:run("systemctl","is-active","--quiet",s)
        assert run("systemctl","cat",SVC)==unit
        assert all(sha(regular(p))==h for p,h in pinned.items())
        result={"status":"PASS","revision":REV,"component_tests":13,"known_tools":14,"all_tool_test_metrics":True,
                "validation_error_metric":True,"test_events":metrics["test_events"],"unlabelled_events":metrics["unlabelled_events"],
                "unknown_context_events":metrics["unknown_context_events"],"operator_report":str(BASE/"report_mcp_telemetry.py"),
                "service_definition_unchanged":True,"nginx_unchanged":True,"observatory_unchanged":True,
                "backup":str(backup),"main_sha256":sha(new)}
        receipt(backup/"receipt.json",result)
        print("MCP_ANALYTICS_LIVE_PASS",json.dumps(result),flush=True)
    except BaseException:
        for name in reversed(changed):
            p=BASE/name
            if regular(p)!=candidate[name]:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",name,flush=True)
            elif name==MAIN.name:atomic(p,old)
            else:p.unlink()
        run("systemctl","restart",SVC);run("systemctl","is-active","--quiet",SVC)
        print("MCP_ANALYTICS_ROLLBACK",flush=True);raise

if __name__=="__main__":main()
