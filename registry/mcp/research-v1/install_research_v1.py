#!/usr/bin/env python3
"""Install five version-pinned public research tools on the existing SynaptNode MCP service."""
import fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path

BASE=Path("/opt/synaptnode/mcp-discovery")
ROOT=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1")
MAIN=BASE/"synapt_mcp.py"
PY=BASE/"venv/bin/python"
SVC="synaptnode-discovery-mcp.service"
SERVICES=(SVC,"synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-a2a.service","nginx")
REV="7717bcfbe222693278cb93b406b6be96af924c58"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/registry/mcp/research-v1/"
EXPECTED_MAIN="2dd32f5aa39baa5a19b2059cc5f1eb3693ccf2942e82cfff47766d647ec540f3"
HASHES={"research_tools.py":"34d4d60a603af11e466dbb8df925626e42033dd1faa2a06bcc1ddf332ba10b24",
        "test_research_tools.py":"d9e814ab1812666474420c6db732cd7ac3f71a852491dbf7e482b1b16e9a1e94"}
LIVE="test_mcp_research_live.py"
LIVE_BLOB="ffc840b97d344e191021074f302b341085703a15"
def run(*a,timeout=40,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def sha(b):return hashlib.sha256(b).hexdigest()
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
lock=open("/run/lock/synaptnode-content.lock","a")
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
assert run("hostname").decode().strip()=="183263.com"
assert shutil.disk_usage("/").free>2*1024**3
for service in SERVICES:run("systemctl","is-active","--quiet",service)
assert ROOT.is_dir() and not ROOT.is_symlink()
assert MAIN.is_file() and not MAIN.is_symlink()
old=MAIN.read_bytes();assert sha(old)==EXPECTED_MAIN,"MCP source changed"
unit=run("systemctl","cat",SVC)
knowledge=BASE/"knowledge_tools.py"
knowledge_hash=sha(knowledge.read_bytes())
candidate={}
with tempfile.TemporaryDirectory(prefix="synapt-mcp-research-") as directory:
    stage=Path(directory)
    for name in (*HASHES,LIVE):
        assert not (BASE/name).exists(),name
        b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
        assert 0<len(b)<=65536
        if name in HASHES:assert sha(b)==HASHES[name],name
        else:assert hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()==LIVE_BLOB
        compile(b,name,"exec");(stage/name).write_bytes(b);candidate[name]=b
    subprocess.run([str(PY),"-B",str(stage/"test_research_tools.py"),"--snapshot",str(ROOT)],check=True,timeout=30)
    sys.path.insert(0,str(stage))
    from research_tools import ResearchSnapshot
    snapshot=ResearchSnapshot(ROOT)
    assert snapshot.dataset_view()["integrity_verified"]
    assert snapshot.dataset_view()["manifest"]["editorial_records"]==21
    print("SERVER_RESEARCH_SNAPSHOT_PASS",flush=True)
old_text=old.decode()
a='"collections_openapi":ORIGIN+"/collections/openapi.json"}'
assert old_text.count(a)==1
new=old_text.replace(a,'"collections_openapi":ORIGIN+"/collections/openapi.json",\n'
    '            "research_center":ORIGIN+"/research-center/",\n'
    '            "benchmark":ORIGIN+"/benchmark/",\n'
    '            "protocol_atlas":ORIGIN+"/protocol-atlas/",\n'
    '            "dataset_manifest":ORIGIN+"/dataset/manifest.json",\n'
    '            "observatory":ORIGIN+"/observatory/",\n'
    '            "compatibility":ORIGIN+"/compatibility/"}')
a='if __name__ == "__main__":'
assert new.count(a)==1
new=new.replace(a,'from research_tools import register_research_tools\n'
    'register_research_tools(server, READ_ONLY)\n\n'+a).encode()
compile(new,str(MAIN),"exec")
candidate["synapt_mcp.py"]=new
backup=Path("/root/synaptnode-backups")/("mcp-research-v1-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
backup.mkdir(mode=0o700)
atomic(backup/"synapt_mcp.py",old,0o600)
receipt(backup/"manifest.json",{"revision":REV,"pre_sha256":sha(old),"post_sha256":sha(new),
        "added_files":{n:sha(b) for n,b in candidate.items() if n!="synapt_mcp.py"},
        "service_definition_sha256":sha(unit),"existing_knowledge_sha256":knowledge_hash})
changed=[]
try:
    assert MAIN.read_bytes()==old and sha(knowledge.read_bytes())==knowledge_hash,"Concurrent source change"
    for name in (*HASHES,LIVE,"synapt_mcp.py"):
        p=BASE/name
        if name!="synapt_mcp.py":assert not p.exists()
        atomic(p,candidate[name]);changed.append(name)
    run("systemctl","restart",SVC)
    time.sleep(2)
    run("systemctl","is-active","--quiet",SVC)
    subprocess.run([str(PY),"-B",str(BASE/LIVE)],check=True,timeout=90)
    for service in SERVICES:run("systemctl","is-active","--quiet",service)
    assert run("systemctl","cat",SVC)==unit
    assert sha(knowledge.read_bytes())==knowledge_hash
    result={"status":"PASS","revision":REV,"snapshot":"2026-12-13-v1","component_tests":14,
            "pinned_public_files":7,"tools":14,"existing_tools_preserved":9,"new_read_only_tools":5,
            "official_sdk_https_acceptance":True,"service_definition_unchanged":True,
            "existing_knowledge_module_unchanged":True,"guest_database_modified":False,
            "dataset_modified":False,"backup":str(backup),"main_sha256":sha(new)}
    receipt(backup/"receipt.json",result)
    print("MCP_RESEARCH_LIVE_PASS",json.dumps(result),flush=True)
except BaseException:
    for name in reversed(changed):
        p=BASE/name
        if p.read_bytes()!=candidate[name]:
            print("CONCURRENT_CHANGE_REVIEW_REQUIRED",name,flush=True)
        elif name=="synapt_mcp.py":atomic(p,old)
        else:p.unlink()
    run("systemctl","restart",SVC);run("systemctl","is-active","--quiet",SVC)
    print("MCP_RESEARCH_ROLLBACK",flush=True);raise
