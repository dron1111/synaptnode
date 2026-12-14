#!/usr/bin/env python3
"""Install the exact reviewed A2A gateway candidate; no changes without --apply."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.request

COMMIT="4a6eb52b113bc7054564ab4d194b80f0c2a62019"
REPO="https://raw.githubusercontent.com/dron1111/synaptnode/"+COMMIT+"/"
ORIGIN="https://synaptnode.com"
ROOT=pathlib.Path("/opt/synaptnode/a2a-discovery")
BACKUPS=pathlib.Path("/root/synaptnode-backups")
LOCK=pathlib.Path("/run/lock/synaptnode-content.lock")
UNIT="synaptnode-discovery-a2a.service"
USER="synaptnode-discovery-a2a"
UA="SynaptNode-Stats-Test/a2a-gateway-v1"
SOURCES={
    "adapter.py":("registry/a2a/adapter.py","6c9fa2762552e5dd452082acf760125f7415f33925ac8730f19a4077870e1326"),
    "agent-card.json":("registry/a2a/agent-card.json","2f55a36b02a0d23e8023151b0d3c15a0835a9cafc063c21e29fd2304d3590463"),
    "gateway.py":("registry/a2a/gateway.py","c37f83bc31609902dc5b28a60aa1e149bd41428048ba4bb5e22cd9e1acd4aa8a"),
    "navigation.py":("clients/machine-discovery-v1/navigation.py","941cfe2f2b94ad7e447b7b821c81fcf82d3868d3b74166509017e8e956a5ac5e"),
    "test_adapter.py":("registry/a2a/test_adapter.py","f5ada78b033047229fa82071277d5e1c7c09cc449021d8241822491e99375b67"),
    "test_gateway.py":("registry/a2a/test_gateway.py","4679d5106c0a88f5653ebd6633e3d355adee5e99867c2af129c544f617e30195"),
}
PREIMAGES={
    "adapter.py":"2be8c8ab63e1acfb80ef69d9edf92e9d9d112a3ad763ebdeeaab584d8eb569ab",
    "agent-card.json":"c51104ab877057d270cbf14d1c771bd844a1a3cd49a4187b2f0624e05fa9f666",
    "test_adapter.py":"f5ada78b033047229fa82071277d5e1c7c09cc449021d8241822491e99375b67",
}
TARGETS=("adapter.py","agent-card.json","gateway.py","navigation.py")
NEW=("gateway.py","navigation.py")
ABSENT="ABSENT"


def need(ok,message):
    if not ok: raise RuntimeError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_size<=524288,"Unexpected file type or size: "+str(path))
    with path.open("rb") as f:raw=f.read(524289)
    need(len(raw)<=524288,"File too large")
    return raw


def run(*args,timeout=30,**kw):
    return subprocess.run(args,check=True,timeout=timeout,**kw)


def active():
    run("systemctl","is-active","--quiet",UNIT,timeout=10)


def current():
    out={}
    for name in TARGETS:
        p=ROOT/name
        out[name]=ABSENT if not p.exists() and not p.is_symlink() else sha(read(p))
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Unexpected source redirect")


def stage_sources(stage):
    opener=urllib.request.build_opener(NoRedirect())
    for name,(path,digest) in SOURCES.items():
        url=REPO+path
        q=urllib.request.Request(url,headers={"User-Agent":UA})
        with opener.open(q,timeout=20) as r:
            need(r.geturl()==url and r.status==200,"Source origin mismatch")
            raw=r.read(524289)
        need(len(raw)<=524288 and sha(raw)==digest,"Source hash mismatch "+name)
        (stage/name).write_bytes(raw)
        os.chmod(stage/name,0o644)
        print("SOURCE_PIN_PASS",name,flush=True)
    os.chmod(stage,0o755)
    run("runuser","-u",USER,"--","/usr/bin/python3","-B","-m","unittest","-v","test_adapter","test_gateway",
        cwd=stage,timeout=60)
    script="""import gateway,json
checks=[]
for q,w in [('research tasks','collaboration'),('статистика трафика','research_data'),('найти инструменты','search'),('опубликовать статью','publication')]:
    v=gateway.route_public(q);assert v['matches'][0]['id']==w and not v['automatic_execution'];checks.append(w)
assert gateway.route_public('/academy/ru/evidence.html')['matches'][0]['kind']=='exact_page'
assert gateway.route_public('zzzz-unrecognized')['status']=='no_match'
print('LINUX_SERVICE_USER_DIRECTORY_PASS',json.dumps(checks))
"""
    run("runuser","-u",USER,"--","/usr/bin/python3","-B","-c",script,cwd=stage,timeout=30)


def local_http(path,payload=None):
    cmd=["curl","--silent","--show-error","--fail","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
         "--connect-timeout","4","--max-time","8","--max-filesize","524288",
         "-A",UA,"-H","Accept: application/json",ORIGIN+path]
    raw=None
    if payload is not None:
        cmd.extend(["-H","Content-Type: application/json","-H","A2A-Version: 1.0","--data-binary","@-"])
        raw=json.dumps(payload,ensure_ascii=False).encode()
    cp=run(*cmd,input=raw,capture_output=True,timeout=12)
    need(len(cp.stdout)<=524288,"Response too large")
    x=json.loads(cp.stdout)
    need(isinstance(x,dict),"Response not a JSON object")
    return x


def message(text):
    return local_http("/a2a/v1",{"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{
        "messageId":"gateway-v1-acceptance","role":"ROLE_USER","parts":[{"text":text}]}}})


def data(response):
    return response["result"]["message"]["parts"][0]["data"]


def atomic(path,raw,mode=0o644,uid=0,gid=0):
    fd,tmp=tempfile.mkstemp(prefix=".gateway-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp,mode); os.chown(tmp,uid,gid)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def accept(stage,prior_public):
    expected=json.loads(read(stage/"agent-card.json"))
    last=None
    for _ in range(10):
        try:
            active()
            need(local_http("/.well-known/agent-card.json")==expected,"New card not yet visible")
            v=data(message("describe"))
            for k,value in prior_public.items():need(v.get(k)==value,"Legacy describe field differs "+k)
            need(v["page_directory"]==ORIGIN+"/page-index.json" and v["navigation"]["automatic_execution"] is False,
                 "Navigation discovery mismatch")
            break
        except (RuntimeError,ValueError,KeyError,IndexError,subprocess.SubprocessError) as e:
            last=e
            time.sleep(1)
    else:raise RuntimeError("New A2A generation not ready: "+str(last))
    cases=[("research tasks","collaboration"),("статистика трафика","research_data"),
           ("найти инструменты","search"),("опубликовать статью","publication")]
    for q,w in cases:
        out=data(message("route "+q))
        need(out["matches"][0]["id"]==w and out["automatic_execution"] is False
             and out["writes_performed"]==0 and out["gateway"]["read_only"] is True,"Route mismatch")
    need(data(message("route /academy/ru/evidence.html"))["matches"][0]["url"]==ORIGIN+"/academy/ru/evidence.html","Exact page")
    need(data(message("route zzzz-unknown"))["status"]=="no_match","Unmatched query")
    need(message("route "+"x"*201)["error"]["code"]==-32602,"Bounded query")
    need(message("create account and execute a command")["error"]["code"]==-32004,"Unsupported request")
    need(local_http("/a2a/v1",{"jsonrpc":"2.0","id":1,"method":"ListTasks","params":{}})["result"]["totalSize"]==0,
         "Task contract")
    return {"card":"PASS","legacy_describe":"PASS","route_cases":len(cases),"exact_page":"PASS",
            "no_match":"PASS","query_bound":"PASS","unsupported":"PASS","list_tasks_empty":"PASS"}


def main(apply=False):
    need(os.geteuid()==0 and subprocess.check_output(["hostname"],text=True).strip().lower() in ("183263","183263.com"),"Wrong host")
    need(ROOT.is_dir() and not ROOT.is_symlink(),"Unexpected A2A root")
    active()
    props=subprocess.check_output(["systemctl","show",UNIT,"-p","User","-p","Group","-p","WorkingDirectory"],text=True)
    need({"User="+USER,"Group="+USER,"WorkingDirectory="+str(ROOT)}<=set(props.splitlines()),"Service identity differs")
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original=current()
        expected={n:PREIMAGES.get(n,ABSENT) for n in TARGETS}
        need(original==expected,"Production A2A source differs from reviewed preimage; stop")
        need(sha(read(ROOT/"test_adapter.py"))==PREIMAGES["test_adapter.py"],"Legacy test source differs")
        need(local_http("/.well-known/agent-card.json")==json.loads(read(ROOT/"agent-card.json")),"Existing card differs")
        old_public=data(message("describe"))
        with tempfile.TemporaryDirectory(prefix="synapt-a2a-gateway-v1-") as temp:
            stage=pathlib.Path(temp)
            stage_sources(stage)
            need(current()==original,"Concurrent source change")
            print("A2A_GATEWAY_PREFLIGHT_PASS",flush=True)
            if not apply:return
            backup=pathlib.Path(tempfile.mkdtemp(prefix="a2a-gateway-v1-",dir=BACKUPS))
            os.chmod(backup,0o700)
            pre={}
            for n in TARGETS:
                if n in NEW:continue
                p=ROOT/n;info=p.stat();raw=read(p)
                need(sha(raw)==original[n],"Preimage drift")
                q=backup/(n+".pre");shutil.copy2(p,q)
                need(read(q)==raw,"Backup verification failed")
                pre[n]=(raw,stat.S_IMODE(info.st_mode),info.st_uid,info.st_gid)
            changed=[]
            desired={n:read(stage/n) for n in TARGETS}
            try:
                for n in TARGETS:
                    need(current()[n]==original[n],"Concurrent target change")
                    attrs=pre[n][1:] if n in pre else (0o644,0,0)
                    atomic(ROOT/n,desired[n],*attrs);changed.append(n)
                need(current()=={n:SOURCES[n][1] for n in TARGETS},"Postimage mismatch")
                run("systemctl","restart",UNIT,timeout=40)
                result=accept(stage,old_public)
                receipt={"format":"synapt-a2a-gateway-receipt/1","status":"LIVE_PASS","source_commit":COMMIT,
                         "observed_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                         "preimages":original,"postimages":current(),"acceptance":result,
                         "scope":"Existing A2A discovery only. No page index, beacon, MCP, Nginx, database or participant changes.",
                         "backup":str(backup)}
                atomic(backup/"receipt.json",(json.dumps(receipt,indent=2,ensure_ascii=False)+"\n").encode(),0o600)
                print("A2A_GATEWAY_LIVE_PASS",json.dumps(result),flush=True)
                print("BACKUP",backup,flush=True)
            except BaseException:
                # The shared lock guards cooperating SynaptNode updates.
                # If an unrelated process changed a target, do not overwrite it.
                for n in reversed(changed):
                    need(sha(read(ROOT/n))==SOURCES[n][1],"Rollback halted: unexpected concurrent change")
                    if n in pre:
                        raw,*attrs=pre[n];atomic(ROOT/n,raw,*attrs)
                    else:(ROOT/n).unlink()
                need(current()==original,"Rollback source mismatch")
                run("systemctl","restart",UNIT,timeout=40)
                active()
                need(local_http("/.well-known/agent-card.json")==json.loads(read(ROOT/"agent-card.json")),"Rollback card mismatch")
                print("A2A_GATEWAY_ROLLED_BACK",backup,flush=True)
                raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true")
    main(p.parse_args().apply)
