#!/usr/bin/env python3
"""Install only the voluntary pilot's static resources and additive live directory links."""
import argparse, datetime as dt, fcntl, hashlib, json, os, shutil, stat, subprocess, tempfile, time
from pathlib import Path
import build as b

ORIGIN=b.ORIGIN
ROOT=Path("/var/www/synaptnode-human-v1")
BACKUP=Path("/root/synaptnode-backups")
LOCK=Path("/run/lock/synaptnode-content.lock")
FILES={
 "routes":Path("/etc/nginx/snippets/synaptnode-machine-pages-v1-routes.conf"),
 "index":Path("/var/www/synaptnode-machine-pages-v1/page-index.json"),
 "home":Path("/var/www/synaptnode-public-content/20261213-content-research-v1/home.json"),
 "sitemap":Path("/var/www/synaptnode-discovery/sitemap.xml")
}
PINS={
 "routes":"2a16c5252120321de0afe81b895112434b58df2aef0869a73c3a8030d8040098",
 "index":"a774585da73b19424aa356218231980d501f726ec6f056d8e3fd8879d90ad945",
 "home":"7fcd0ee966d25315d9969b348cb527856d8cb0a18eddb154e5ebf58f3899ba40",
 "sitemap":"a5f231d8d3fef6ddf39d1560822e6baaef80db5253ec3232aa7b2dc2788ee675"
}
PUBLIC={
 "/human/":("human.json","application/json"),
 "/captcha/":("captcha.json","application/json"),
 "/human/tasks.json":("tasks.json","application/json"),
 "/human/request-template.json":("request-template.json","application/json"),
 "/human/response-template.json":("response-template.json","application/json"),
 "/human/style.css":("style.css","text/css"),
 "/captcha/app.js":("app.js","application/javascript")
}
VIEWS={"/human/?view=html":"human.html","/captcha/?view=html":"captcha.html"}
META={"/page-index.json":"index","/":"home","/.well-known/synapt-node.json":"home","/sitemap.xml":"sitemap"}
UA="SynaptNode-Stats-Test/human-v1"
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):
    info=p.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and p.resolve()==p and info.st_size<=524288,"Unexpected file "+str(p))
    return p.read_bytes()
def run(*a,timeout=30):
    return subprocess.run(a,check=True,timeout=timeout,text=True,capture_output=True).stdout
def get(path,method="GET"):
    need(path in PUBLIC or path in VIEWS or path in META or path in ("/publish/?view=html","/_synapt_human_v1/human.html","/_synapt_human_v1/human.json","/_synapt_human_v1/captcha.json","/human/?view=original","/captcha/?view=original"),"Unexpected public path")
    args=["curl","--silent","--show-error","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","4","--max-time","12","--max-filesize","524288","-A",UA,"-w","\n%{http_code}\t%{content_type}"]
    if method=="HEAD":args.append("--head")
    elif method=="POST":args.extend(["-X","POST","--data",""])
    raw=subprocess.check_output(args+[ORIGIN+path],timeout=15)
    body,meta=raw.rsplit(b"\n",1)
    code,mime=meta.decode().split("\t",1)
    return int(code),mime.split(";",1)[0].strip(),body
def config(root=ROOT):
    def block(path,filename,mime,internal=False,view=None):
        rows=["location = "+path+" {"]
        if internal:rows.append("    internal;")
        if view:
            for query in ("html","original"):
                rows.append("    if ($arg_view = "+query+") { rewrite ^ /_synapt_human_v1/"+view+" last; }")
        rows.extend(["    alias "+str(root/filename)+";","    types {}","    default_type "+mime+";",
         "    charset utf-8;","    limit_except GET { deny all; }",
         '    add_header Strict-Transport-Security "max-age=86400" always;',
         "    add_header X-Content-Type-Options nosniff always;",
         '    add_header Cache-Control "no-store" always;'])
        policy="default-src 'none'; script-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" if mime=="text/html" else "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        rows.append('    add_header Content-Security-Policy "'+policy+'" always;')
        if internal and mime=="text/html":rows.append('    add_header X-Robots-Tag "noindex, nofollow" always;')
        rows.append("}")
        return "\n".join(rows)+"\n"
    text="\n# SynaptHuman and optional joke CAPTCHA v1\n"
    for p,(name,mime) in PUBLIC.items():
        if p in ("/human/","/captcha/"):
            html_name="human.html" if p=="/human/" else "captcha.html"
            text+=("location = "+p+" {\n"
                   "    if ($arg_view = html) { rewrite ^ /_synapt_human_v1/"+html_name+" last; }\n"
                   "    if ($arg_view = original) { rewrite ^ /_synapt_human_v1/"+html_name+" last; }\n"
                   "    rewrite ^ /_synapt_human_v1/"+name+" last;\n"
                   "}\n")
            text+=block("/_synapt_human_v1/"+name,name,mime,internal=True)
        else:
            text+=block(p,name,mime)
    for name in VIEWS.values():text+=block("/_synapt_human_v1/"+name,name,"text/html",internal=True)
    return text.encode()
def atomic(p,raw,attrs=None):
    fd,tmp=tempfile.mkstemp(prefix=".synapt-human-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw);stream.flush()
            if attrs:
                os.fchown(stream.fileno(),attrs.st_uid,attrs.st_gid)
                os.fchmod(stream.fileno(),stat.S_IMODE(attrs.st_mode))
            else:os.fchmod(stream.fileno(),0o644)
            os.fsync(stream.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def accept_pages(docs):
    for p,(name,mime) in PUBLIC.items():
        code,typ,raw=get(p)
        need(code==200 and typ==mime and raw==docs[name],"Page mismatch "+p+" status="+str(code)+" media_type="+typ+" sha256="+sha(raw)+" expected="+sha(docs[name]))
    for p,name in VIEWS.items():
        need(get(p)==(200,"text/html",docs[name]),"View mismatch "+p)
    for p,name in (("/human/?view=original","human.html"),("/captcha/?view=original","captcha.html")):
        need(get(p)==(200,"text/html",docs[name]),"Original view "+p)
    for p in ("/_synapt_human_v1/human.html","/_synapt_human_v1/human.json","/_synapt_human_v1/captcha.json"):
        need(get(p)[0]==404,"Internal resource exposed "+p)
    need(get("/human/","POST")[0] in (403,405),"Unexpected write route")
    need(get("/captcha/","HEAD")[:2]==(200,"application/json"),"HEAD mismatch")
    need(get("/publish/?view=html")[:2]==(200,"text/html"),"Existing publish form")
def wait_pages(docs):
    deadline=time.monotonic()+15
    while True:
        try:
            accept_pages(docs);return
        except (RuntimeError,subprocess.SubprocessError) as error:
            if time.monotonic()>=deadline:raise RuntimeError("New pages not ready: "+str(error))
            time.sleep(.5)
def preflight():
    need(os.geteuid()==0 and run("hostname").strip().lower() in ("183263","183263.com"),"Wrong host")
    need(shutil.disk_usage("/").free>=2*1024**3,"Insufficient disk")
    need(not ROOT.exists() and not ROOT.is_symlink() and BACKUP.is_dir(),"Unexpected install target")
    old={k:read(p) for k,p in FILES.items()}
    for k,data in old.items():need(sha(data)==PINS[k],"Production preimage differs: "+k)
    for p,k in META.items():need(get(p)[0]==200 and get(p)[2]==old[k],"Public preimage differs "+p)
    for p in ("/human/","/captcha/","/human/tasks.json","/captcha/app.js"):
        need(get(p)[0]==404,"Target route already exists "+p)
    run("nginx","-t")
    docs=b.generate()
    out=b.extend(json.loads(old["index"]),json.loads(old["home"]),old["sitemap"])
    out["routes"]=old["routes"]+config()
    need(len(out["index"])<=524288,"Directory exceeds reader limit")
    return old,docs,out
def install(old,docs,out):
    attrs={k:p.lstat() for k,p in FILES.items()}
    backup=Path(tempfile.mkdtemp(prefix="synapt-human-v1-",dir=BACKUP))
    manifest={}
    for k,p in FILES.items():
        need(read(p)==old[k],"Concurrent edit")
        q=backup/(k+".pre");q.write_bytes(old[k]);q.chmod(0o600)
        need(read(q)==old[k],"Backup mismatch")
        manifest[k]={"target":str(p),"backup":q.name,"before":sha(old[k]),"after":sha(out[k])}
    atomic(backup/"plan.json",b.encode(manifest))
    changed=[];created=[];root_created=False;reload_attempted=False
    try:
        ROOT.mkdir(mode=0o755);root_created=True
        for n,raw in docs.items():atomic(ROOT/n,raw);created.append(n)
        need(read(FILES["routes"])==old["routes"],"Concurrent route edit")
        atomic(FILES["routes"],out["routes"],attrs["routes"]);changed.append("routes")
        run("nginx","-t")
        reload_attempted=True
        run("systemctl","reload","nginx")
        wait_pages(docs)
        # Discoverability is published only once new pages work.
        for k in ("index","home","sitemap"):
            need(read(FILES[k])==old[k],"Concurrent metadata edit")
            atomic(FILES[k],out[k],attrs[k]);changed.append(k)
        for p,k in META.items():need(get(p)[0]==200 and get(p)[2]==out[k],"Public metadata mismatch "+p)
        accept_pages(docs)
        receipt={"format":"synapt-human-release/1","status":"LIVE_PASS","utc":dt.datetime.now(dt.timezone.utc).isoformat(),"new_pages":2,"public_pages":json.loads(out["index"])["counts"]["pages"],"new_files":{n:sha(raw) for n,raw in docs.items()},"backup":str(backup),"preimages":manifest,"scope":"Static voluntary pilot only. No account, payment, guest or employment transactions."}
        atomic(backup/"receipt.json",b.encode(receipt))
        print("SYNAPT_HUMAN_LIVE_PASS",json.dumps(receipt),flush=True)
    except BaseException:
        conflicts=[]
        for k in reversed(changed):
            try:
                need(read(FILES[k])==out[k],"Concurrent change")
                saved=read(backup/manifest[k]["backup"]);need(saved==old[k],"Backup changed")
                atomic(FILES[k],saved,attrs[k])
            except (OSError,RuntimeError):conflicts.append(k)
        if "routes" not in conflicts:
            run("nginx","-t")
            if reload_attempted:run("systemctl","reload","nginx")
            # Leave any changed new file alone rather than erasing a newer edit.
            if root_created:
                for n in created:
                    p=ROOT/n
                    if p.is_file() and not p.is_symlink() and p.read_bytes()==docs[n]:p.unlink()
                if not any(ROOT.iterdir()):ROOT.rmdir()
        if conflicts:raise RuntimeError("Rollback requires review: "+repr(conflicts))
        print("SYNAPT_HUMAN_ROLLED_BACK",backup,flush=True)
        raise
def main(apply=False):
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old,docs,out=preflight()
        print("SYNAPT_HUMAN_PREFLIGHT_PASS",len(docs),"files",json.loads(out["index"])["counts"],flush=True)
        if apply:install(old,docs,out)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true");main(p.parse_args().apply)
