#!/usr/bin/env python3
"""Publish a static, versioned citation guide on the existing SynaptNode vhost.

No change to the original articles, dataset, MCP tools, guest database,
authentication, service permissions, or unrelated sites.
"""
import fcntl, hashlib, html, json, os, shutil, subprocess, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

ORIGIN="https://synaptnode.com"
ROOT=Path("/var/www/synaptnode-citation-kit-v1")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LLMS=Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
SITEMAP=Path("/var/www/synaptnode-discovery/sitemap.xml")
CANONICAL=ORIGIN+"/citation-guide/"
REV="6b1bfd560bcab248a752aaa88de6050a52626a04"
PREFIX="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/content/citation-kit/v1/"
HASHES={"guide.json":"4f17167bb8a1e57403859fb37866f82e5ce3680157a1940b514b200061c87fd8",
        "evidence.json":"d8d51dc4d0f7e8c250d32353765a7a847c3e279d118ef82d7c9dbfc296ddb761",
        "guide.md":"2524696bc4062e28041f03cc05c1ad350aca38299a2e9995b4282f7cffb9a966",
        "index.html":"7fde3fc1591c35d3ac8bd113246186f7f1f16fe19c65fd5c4afc63d0be1d1d8c"}
EXPECTED={SITE:"e4bc9239baca0d09062f55e18456c9bc851f5157409c20685625639f7fed589a",
          CATEGORY:"adc588285f3ee266331169ace10e193f3f03b0c27806812b819ac85573970b12",
          LLMS:"64800d1d86d4c1f1d130d9e322159a5a011ebdcab5f0e1f8db794baa77b68bb2",
          SITEMAP:"619155c57ea39fc103eb651bbb1dcc02e884308571efd41326f23af04022ecf8"}
HISTORY=Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1")
PINNED={HISTORY/"dataset-manifest.json":"4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d",
        HISTORY/"2026-12-13-v1.json":"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
        HISTORY/"2026-12-13-v1.csv":"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc",
        Path("/opt/synaptnode/mcp-discovery/synapt_mcp.py"):"fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966",
        Path("/opt/synaptnode/ops-v1/observatory-live-v1/observatory_live.py"):"4c80518b2c8af53bdc61b2dccb7938954d7c8b036f01ad94edb83d55deec2ab9"}
SERVICES=("nginx","synaptnode.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-guest-trial.service","synaptnode-observatory-live.timer","synaptnode-crawler-verify.timer")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"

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
def get(path):
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
          "--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/citation-kit-v1",
          "-w","\n%{http_code}",ORIGIN+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert code==b"200",(path,code)
    return payload

def main():
    lock=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert shutil.disk_usage("/").free>2*1024**3
    assert not ROOT.exists() and not ROOT.is_symlink()
    status();run("nginx","-t")
    pre={p:regular(p) for p in EXPECTED}
    for p,d in EXPECTED.items():assert sha(pre[p])==d,p
    for p,d in PINNED.items():assert sha(regular(p))==d,p
    candidate={}
    for name,digest in HASHES.items():
        b=run("curl","--proto","=https","-fsS","--max-time","20",PREFIX+name,timeout=25)
        assert len(b)<131072 and sha(b)==digest,name
        candidate[name]=b
    guide=json.loads(candidate["guide.json"]);evidence=json.loads(candidate["evidence.json"])
    assert guide["format"]=="synapt-citation-guide/1" and guide["canonical"]==CANONICAL
    assert guide["files"]==evidence["checked_files"] and evidence["status"]=="PASS"
    assert evidence["test_evidence"]["tests_passed"]==evidence["test_evidence"]["tests_total"]==7
    h=candidate["index.html"].decode();m=candidate["guide.md"].decode()
    assert '<script' not in h.lower()
    assert 'rel="canonical" href="'+CANONICAL+'"' in h
    for s in guide["sections"]:
        assert s["title"] in html.unescape(h) and s["title"] in m
        for p in s["paragraphs"]:assert p in html.unescape(h) and p in m
    old=pre[SITE].decode();marker="    location = /content/catalog.json {"
    assert old.count(marker)==1 and "location = /citation-guide/" not in old
    def loc(path,name,mime,internal=False,canonical=False):
        rows=["    location = "+path+" {"]
        if internal:rows.append("        internal;")
        rows.extend(["        alias "+str(ROOT/name)+";",
                     "        default_type "+mime+";",
                     "        charset utf-8;",
                     "        limit_except GET { deny all; }",
                     '        add_header Strict-Transport-Security "max-age=86400" always;',
                     "        add_header X-Content-Type-Options nosniff always;"])
        if canonical:rows.append(f"""        add_header Link '<{CANONICAL}>; rel="canonical"';""")
        rows.append("    }")
        return "\n".join(rows)
    block="\n".join([
        "    location = /citation-guide/ { rewrite ^ /_synapt_citation_v1/index.html last; }",
        "    location = /citation-guide { return 308 "+CANONICAL+"; }",
        loc("/_synapt_citation_v1/index.html","index.html","text/html",True),
        loc("/citation-guide/index.json","guide.json","application/json",canonical=True),
        loc("/citation-guide/guide.md","guide.md","text/markdown",canonical=True),
        loc("/citation-guide/evidence.json","evidence.json","application/json")])+"\n"
    new=old.replace(marker,block+marker).encode()
    oldmap=pre[CATEGORY].decode();anchor="    ~^/api/ protected_or_unknown_api;"
    assert oldmap.count(anchor)==1
    additions="".join("    "+p+" editorial_view;\n" for p in ("/_synapt_citation_v1/index.html","/citation-guide/","/citation-guide/index.json","/citation-guide/guide.md","/citation-guide/evidence.json"))
    newmap=oldmap.replace(anchor,additions+anchor).encode()
    llms=pre[LLMS].rstrip()+b"\n\n## Reproducible citation evidence\n- [Citation guide](https://synaptnode.com/citation-guide/) - verify and cite a fixed technical dataset.\n- [Guide JSON](https://synaptnode.com/citation-guide/index.json)\n- [Recorded integrity check](https://synaptnode.com/citation-guide/evidence.json)\nFirst-party evidence, not proof of AI citation or independent certification.\n"
    ET.register_namespace("",NS)
    sm=ET.fromstring(pre[SITEMAP]);urls=[n.find("{"+NS+"}loc").text for n in sm.findall("{"+NS+"}url")]
    assert len(urls)==len(set(urls))==77 and CANONICAL not in urls
    node=ET.SubElement(sm,"{"+NS+"}url");ET.SubElement(node,"{"+NS+"}loc").text=CANONICAL
    post={SITE:new,CATEGORY:newmap,LLMS:llms,SITEMAP:ET.tostring(sm,encoding="utf-8",xml_declaration=True)+b"\n"}
    backup=Path("/root/synaptnode-backups")/("citation-kit-v1-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,p in enumerate(pre):atomic(backup/(str(i)+"-"+p.name),pre[p],0o600)
    atomic(backup/"manifest.json",js({"source_revision":REV,"files":[{"path":str(p),"backup":str(i)+"-"+p.name,"pre_sha256":sha(pre[p]),"post_sha256":sha(post[p])} for i,p in enumerate(pre)],"published_sha256":HASHES}),0o600)
    changed=[];created=False
    try:
        assert all(regular(p)==b for p,b in pre.items())
        ROOT.mkdir(mode=0o755);created=True
        for name,b in candidate.items():atomic(ROOT/name,b)
        for p in (CATEGORY,SITE,LLMS,SITEMAP):
            assert regular(p)==pre[p]
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t");run("systemctl","reload","nginx");time.sleep(2)
        for path,name in (("/citation-guide/","index.html"),("/citation-guide/index.json","guide.json"),("/citation-guide/guide.md","guide.md"),("/citation-guide/evidence.json","evidence.json")):
            assert sha(get(path))==HASHES[name],path
        assert get("/llms.txt")==llms
        live_urls=[x.find("{"+NS+"}loc").text for x in ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url")]
        assert len(live_urls)==len(set(live_urls))==78 and CANONICAL in live_urls
        for p,d in PINNED.items():assert sha(regular(p))==d,p
        assert sha(get("/dataset/2026-12-13-v1.json"))==PINNED[HISTORY/"2026-12-13-v1.json"]
        status()
        r={"status":"PASS","source_revision":REV,"public_url":CANONICAL,"representations_verified":4,"snapshot_tests":7,
           "sitemap_urls":78,"historical_data_unchanged":True,"mcp_unchanged":True,"observatory_unchanged":True,
           "services_active":len(SERVICES),"backup":str(backup)}
        atomic(backup/"receipt.json",js(r),0o600)
        print("CITATION_KIT_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for p in reversed(changed):
            if regular(p)==post[p]:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        if changed:run("nginx","-t");run("systemctl","reload","nginx")
        print("CITATION_KIT_ROLLBACK",flush=True);raise

if __name__=="__main__":main()
