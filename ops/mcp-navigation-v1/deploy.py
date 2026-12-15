#!/usr/bin/env python3
"""Pinned additive MCP navigation update with a verified preimage and rollback."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.request

# The reviewed navigation and SDK acceptance sources are bundled beside this
# installer. The exact A2A shared modules are copied from their live release.
HERE=Path(__file__).resolve().parent
ROOT=Path("/opt/synaptnode/mcp-discovery")
A2A=Path("/opt/synaptnode/a2a-discovery")
BACKUPS=Path("/root/synaptnode-backups")
LOCK=Path("/run/lock/synaptnode-content.lock")
UNIT="synaptnode-discovery-mcp.service"
USER="synaptnode-discovery-mcp"
PY=ROOT/"venv/bin/python"
BASE_SHA="baa2eeb2f61b8bd259c898be1320f8ffa228c9406f5fd27d4af9d5a7cf56de9c"
TELEMETRY_SHA="1c8677e79ddc2786f5b7d0daf06be4df96375ccdde0c43e60502f7248a3d8a25"
SHARED={"gateway.py":"c37f83bc31609902dc5b28a60aa1e149bd41428048ba4bb5e22cd9e1acd4aa8a",
        "navigation.py":"941cfe2f2b94ad7e447b7b821c81fcf82d3868d3b74166509017e8e956a5ac5e"}
NEW=("gateway.py","navigation.py","navigation_contract.py")
TARGETS=("synapt_mcp.py",)+NEW
SOURCES=("navigation_contract.py","test_navigation_contract.py","sdk_acceptance.py","fixture_mcp.py")


def need(v,s):
    if not v:raise RuntimeError(s)


def sha(b):return hashlib.sha256(b).hexdigest()


def read(p):
    s=p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_size<=524288,"Unexpected file "+str(p))
    with p.open("rb") as f:b=f.read(524289)
    need(len(b)<=524288,"File too large")
    return b


def run(*a,timeout=40,**kw):
    return subprocess.run(a,check=True,timeout=timeout,**kw)


def active():
    run("systemctl","is-active","--quiet",UNIT,timeout=10)


def current():
    return {n:sha(read(ROOT/n)) if (ROOT/n).exists() or (ROOT/n).is_symlink() else "ABSENT" for n in TARGETS}


def atomic(p,b,mode=0o644,uid=0,gid=0):
    fd,tmp=tempfile.mkstemp(prefix=".mcp-nav-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,mode);os.chown(tmp,uid,gid);os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def sdk(stage,*a,capture=False):
    return run("runuser","-u",USER,"--",str(PY),"-B",str(stage/"sdk_acceptance.py"),*a,
               cwd=stage,timeout=90,capture_output=capture)


def stage_files(stage,original):
    for n,h in SHARED.items():
        b=read(A2A/n);need(sha(b)==h,"A2A shared code drift "+n)
        (stage/n).write_bytes(b)
    for n in SOURCES:
        (stage/n).write_bytes(read(HERE/n))
    os.chmod(stage,0o755)
    for p in stage.iterdir():os.chmod(p,0o644)
    # Import the exact staged helper, not a pre-existing runtime module.
    cp=run(str(PY),"-B","-c","from navigation_contract import patch_source; import sys; sys.stdout.buffer.write(patch_source(sys.stdin.buffer.read()))",
           cwd=stage,input=original,capture_output=True,timeout=15)
    candidate=cp.stdout
    (stage/"candidate_synapt_mcp.py").write_bytes(candidate);os.chmod(stage/"candidate_synapt_mcp.py",0o644)
    run("runuser","-u",USER,"--",str(PY),"-B","-m","unittest","-v","test_navigation_contract",
        cwd=stage,timeout=60)
    sdk(stage,"fixture")
    return candidate


def main(apply=False):
    need(os.geteuid()==0 and subprocess.check_output(["hostname"],text=True).strip().lower() in ("183263","183263.com"),"Wrong host")
    need(ROOT.is_dir() and not ROOT.is_symlink() and A2A.is_dir() and not A2A.is_symlink(),"Unexpected service directory")
    active()
    props=subprocess.check_output(["systemctl","show",UNIT,"-p","User","-p","Group","-p","WorkingDirectory"],text=True)
    need({"User="+USER,"Group="+USER,"WorkingDirectory="+str(ROOT)}<=set(props.splitlines()),"Service identity differs")
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original=current()
        expected={"synapt_mcp.py":BASE_SHA,**{n:"ABSENT" for n in NEW}}
        need(original==expected,"Production MCP source differs from reviewed preimage; stop")
        need(sha(read(ROOT/"mcp_telemetry.py"))==TELEMETRY_SHA,"Telemetry source differs")
        before=read(ROOT/"synapt_mcp.py")
        info=(ROOT/"synapt_mcp.py").stat()
        attrs=(stat.S_IMODE(info.st_mode),info.st_uid,info.st_gid)
        with tempfile.TemporaryDirectory(prefix="synapt-mcp-nav-v1-") as temp:
            stage=Path(temp)
            candidate=stage_files(stage,before)
            baseline=sdk(stage,"baseline",capture=True)
            data=json.loads(baseline.stdout)
            p=stage/"baseline.json";p.write_bytes(baseline.stdout);os.chmod(p,0o644)
            need("route_query" not in data["tools"]["get_public_links"]["inputSchema"].get("properties",{}),"Unexpected prior route argument")
            need(current()==original,"Concurrent source change")
            desired={"synapt_mcp.py":candidate,**{n:read(stage/n) for n in NEW}}
            post={n:sha(b) for n,b in desired.items()}
            print("UNIFIED_NAVIGATION_PREFLIGHT_PASS",json.dumps(post),flush=True)
            if not apply:return
            backup=Path(tempfile.mkdtemp(prefix="mcp-navigation-v1-",dir=BACKUPS));os.chmod(backup,0o700)
            saved=backup/"synapt_mcp.py.pre"
            shutil.copy2(ROOT/"synapt_mcp.py",saved)
            need(read(saved)==before,"Backup verification failed")
            manifest={"preimages":original,"postimages":post,"source_attrs":attrs,
                      "backup":saved.name,"shared_a2a_pins":SHARED}
            atomic(backup/"preimages.json",(json.dumps(manifest,indent=2)+"\n").encode(),0o600)
            changed=[];restart_attempted=False
            try:
                # Publish dependencies first and the calling source last.
                for n in NEW+("synapt_mcp.py",):
                    need(current()[n]==original[n],"Concurrent target change")
                    atomic(ROOT/n,desired[n],*(attrs if n=="synapt_mcp.py" else (0o644,0,0)))
                    changed.append(n)
                need(current()==post,"Postimage mismatch")
                restart_attempted=True
                run("systemctl","restart",UNIT,timeout=40)
                active()
                time.sleep(1)
                sdk(stage,"live","--before",str(p))
                need(sha(read(ROOT/"mcp_telemetry.py"))==TELEMETRY_SHA,"Telemetry changed")
                need(all(sha(read(A2A/n))==h for n,h in SHARED.items()),"A2A source changed")
                receipt={"format":"synapt-unified-navigation-receipt/1","status":"LIVE_PASS",
                         "observed_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                         **manifest,"backup_directory":str(backup),
                         "acceptance":{"tools":16,"route_parity":8,"invalid_queries":3,
                                       "legacy_tool_schemas":"PASS","legacy_discovery_fields":"PASS",
                                       "shared_source_pins":"PASS","telemetry_unchanged":True},
                         "scope":"Existing MCP service only; A2A, page directory, Nginx and databases unchanged."}
                atomic(backup/"receipt.json",(json.dumps(receipt,indent=2)+"\n").encode(),0o600)
                print("UNIFIED_NAVIGATION_LIVE_PASS",json.dumps(receipt["acceptance"]),flush=True)
                print("BACKUP",backup,flush=True)
            except BaseException:
                for n in reversed(changed):
                    need(sha(read(ROOT/n))==post[n],"Rollback halted: unexpected concurrent change")
                    if n=="synapt_mcp.py":
                        b=read(saved);need(b==before,"Backup mismatch");atomic(ROOT/n,b,*attrs)
                    else:(ROOT/n).unlink()
                need(current()==original,"Rollback source mismatch")
                if restart_attempted:run("systemctl","restart",UNIT,timeout=40)
                active()
                print("UNIFIED_NAVIGATION_ROLLED_BACK",backup,flush=True)
                raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true")
    main(p.parse_args().apply)
