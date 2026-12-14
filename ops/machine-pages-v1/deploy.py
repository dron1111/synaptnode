#!/usr/bin/env python3
"""Machine-first page routing; native data and legacy HTML remain unchanged."""
import argparse
import concurrent.futures
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGIN = "https://synaptnode.com"
SITE = Path("/etc/nginx/sites-available/synaptnode.com")
MAPS = Path("/etc/nginx/snippets/synaptnode-machine-pages-v1-maps.conf")
ROUTE_CONF = Path("/etc/nginx/snippets/synaptnode-machine-pages-v1-routes.conf")
ROOT = Path("/var/www/synaptnode-machine-pages-v1")
BACKUP_ROOT = Path("/root/synaptnode-backups")
PUBLIC = Path("/var/www/synaptnode-public-content/20261213-content-research-v1")
HOME = PUBLIC / "home.json"
LLMS_SOURCE = PUBLIC / "llms.txt"
LLMS_LIVE = Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
LOCK = Path("/run/lock/synaptnode-content.lock")
SNIPPETS = tuple(Path("/etc/nginx/snippets") / n for n in (
    "synaptnode-research-exchange-v1.conf",
    "synaptnode-research-workspace-v1.conf",
    "synaptnode-research-exchange-task-kit-v1.conf",
))
PATH = re.compile(r"/(?:[a-zA-Z0-9._-]+/)*[a-zA-Z0-9._-]*\Z")
INDEX = "/page-index.json"
SCHEMA = "/page-index.schema.json"
INTERNAL = "/_synapt_machine_pages_v1/"
UA = "SynaptNode-Stats-Test/machine-pages-v1"


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    need(path.is_file() and not path.is_symlink(), "NOT_REGULAR: " + str(path))
    data = path.read_bytes()
    need(len(data) <= 8_000_000, "FILE_TOO_LARGE: " + str(path))
    return data


def absolute(path):
    need(isinstance(path, str) and path.startswith("/") and not path.startswith("//") and not any(x in path for x in ("\r", "\n")), "INVALID_LOCAL_PATH")
    return ORIGIN + path


def load_config():
    c = json.loads(read(HERE / "routes.json"))
    need(c["format"] == "synapt-machine-page-routes/1" and c["origin"] == ORIGIN, "CONFIG_FORMAT")
    rs = c["routes"]
    pages = [r["path"] for r in rs]
    old = c["existing_json_pages"]
    need(len(pages) == len(set(pages)) and len(old) == len(set(old)) and not set(pages) & set(old), "DUPLICATE_PAGE")
    for p in pages + old:
        need(PATH.fullmatch(p) and ".." not in p.split("/") and not p.startswith(("/api/", "/_", "/.well-known/")) and not p.endswith(".json"), "NON_PAGE_ROUTE: " + p)
    for r in rs:
        if r["kind"] == "native_json":
            p = r["source"]
            need(PATH.fullmatch(p) and p.endswith(".json") and not p.startswith(("/api/", "/_")) and p not in pages, "INVALID_NATIVE_TARGET")
        elif r["kind"] == "descriptor":
            need(r["title"] and r["sources"], "INVALID_DESCRIPTOR")
            for x in r["sources"]:
                absolute(x["path"])
        else:
            raise RuntimeError("UNKNOWN_ROUTE_KIND")
    return c


def discover_html(texts):
    found = set()
    for s in texts:
        for m in re.finditer(r"(?m)^\s*location\s+=\s+(/[^\s]+)\s*\{\s*rewrite\s+\^\s+([^\s]+\.html)\s+last;", s):
            found.add(m[1])
        for m in re.finditer(r"(?m)^\s*location\s+=\s+(/[^ \n]+\.html)\s*\{", s):
            if not m[1].startswith("/_"):
                found.add(m[1])
    return found


def descriptor_name(path):
    return ("page-" + hashlib.sha256(path.encode()).hexdigest()[:20] + ".json")


def target(r):
    return r["source"] if r["kind"] == "native_json" else INTERNAL + descriptor_name(r["path"])


def render_maps(rs):
    lines = ["# SynaptNode machine-first exact public page allowlist, V1",
             "map $arg_view $synapt_machine_v1_native {",
             "    default 1;", "    html 0;", "    original 0;", "}",
             'map "$request_method:$synapt_machine_v1_native:$uri" $synapt_machine_v1_target {',
             "    volatile;", '    default "";']
    for r in rs:
        for method in ("GET", "HEAD"):
            lines.append('    "%s:1:%s" "%s";' % (method, r["path"], target(r)))
    lines.extend(["}", ""])
    return "\n".join(lines).encode()


def render_routes():
    def block(location, alias, internal=False):
        return "\n".join([
            "location " + location + " {",
            *(["    internal;"] if internal else []),
            "    alias " + str(alias) + ";",
            "    types {}",
            "    default_type application/json;",
            "    charset utf-8;",
            "    limit_except GET { deny all; }",
            '    add_header Strict-Transport-Security "max-age=86400" always;',
            "    add_header X-Content-Type-Options nosniff always;",
            '    add_header Content-Security-Policy "default-src \'none\'; base-uri \'none\'; frame-ancestors \'none\'" always;',
            '    add_header Cache-Control "no-store" always;',
            *( ['    add_header X-Robots-Tag "noindex, nofollow" always;'] if internal else []),
            "}", "",
        ])
    return ('# SynaptNode machine-first routes, V1\n'
            'if ($synapt_machine_v1_target != "") {\n'
            '    rewrite ^ $synapt_machine_v1_target last;\n'
            '}\n' + block("^~ " + INTERNAL, str(ROOT) + "/", True)
            + block("= " + INDEX, ROOT / "page-index.json")
            + block("= " + SCHEMA, ROOT / "page-index.schema.json")).encode()


def patch_site(raw):
    s = raw.decode()
    marker = "    server_name synaptnode.com;\n"
    need(s.count(marker) == 1, "HTTPS_SERVER_PREIMAGE")
    need("synaptnode-machine-pages-v1-" not in s and "location = " + INDEX not in s, "ALREADY_CONFIGURED")
    s = "include " + str(MAPS) + ";\n" + s
    return s.replace(marker, marker + "    include " + str(ROUTE_CONF) + ";\n", 1).encode()


def document(r):
    p = r["path"]
    out = {"format":"synapt-machine-page/1","protocol":"synapt/3.1","origin":ORIGIN,
           "canonical":absolute(p),"interface":"application/json","title":r["title"],
           "read_only":True,"authentication":"none","registration_required":False,
           "human_view":absolute(p + "?view=html"),
           "sources":[{"role":x["role"],"url":absolute(x["path"])} for x in r["sources"]],
           "notice":r["notice"]}
    if "language" in r:
        out["language"] = r["language"]
        out["deployment"] = "public_beta"
    if "publication" in r:
        out["publication"] = {k:absolute(v) if isinstance(v,str) and v.startswith("/") else v for k,v in r["publication"].items()}
    return out


def get(path, head=False):
    args = ["curl","--silent","--show-error","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1",
            "--connect-timeout","4","--max-time","15","--max-filesize","4000000","-A",UA,
            "--write-out","\n%{http_code}\t%{content_type}"]
    if head:
        args.append("--head")
    raw = subprocess.check_output(args + [absolute(path)], timeout=20)
    body, meta = raw.rsplit(b"\n", 1)
    code, typ = meta.decode().split("\t", 1)
    need(code == "200", "HTTP " + code + ": " + path)
    return typ.split(";",1)[0].strip().lower(), body


def json_doc(result, path):
    typ, raw = result
    need(typ == "application/json", "NOT_JSON: " + path + " " + typ)
    obj = json.loads(raw)
    need(isinstance(obj, dict), "NOT_JSON_OBJECT: " + path)
    return obj


def fetch_many(paths):
    paths = sorted(set(paths))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(paths, pool.map(get, paths)))


def preflight(c, site):
    rs = c["routes"]
    expected = {r["path"] for r in rs}
    actual = discover_html([site.decode()] + [read(p).decode() for p in SNIPPETS])
    need(actual == expected, "HTML_INVENTORY_MISMATCH missing=" + repr(sorted(actual-expected)) + " extra=" + repr(sorted(expected-actual)))
    need(not any(p.exists() or p.is_symlink() for p in (MAPS, ROUTE_CONF, ROOT)), "EXISTING_DEPLOYMENT_TARGET")
    patch_site(site)
    sources = {r["source"] for r in rs if r["kind"] == "native_json"}
    fetched = fetch_many(expected | sources | set(c["existing_json_pages"]))
    for p in expected:
        need(fetched[p][0] == "text/html", "EXPECTED_LEGACY_HTML: " + p)
    for p in sources | set(c["existing_json_pages"]):
        json_doc(fetched[p], p)
    return fetched


def build(c, fetched):
    docs = {}
    pages = []
    for path in c["existing_json_pages"]:
        obj = json_doc(fetched[path],path)
        pages.append({"path":path,"url":absolute(path),"media_type":"application/json",
                      "representation":"existing_json","data_url":absolute(path),
                      "data_format":str(obj.get("format",obj.get("protocol","json")))})
    for r in c["routes"]:
        p = r["path"]
        if r["kind"] == "native_json":
            source = r["source"]
            obj = json_doc(fetched[source],source)
        else:
            source = p
            obj = document(r)
            docs[descriptor_name(p)] = encode(obj)
        pages.append({"path":p,"url":absolute(p),"media_type":"application/json",
                      "representation":r["kind"],"data_url":absolute(source),
                      "data_format":str(obj.get("format",obj.get("protocol","json"))),
                      "human_view":absolute(p + "?view=html")})
    counts={"pages":len(pages),"converted_html_routes":len(c["routes"]),
            "existing_json_pages":len(c["existing_json_pages"]),
            "native_json_routes":sum(r["kind"]=="native_json" for r in c["routes"]),
            "descriptor_routes":sum(r["kind"]=="descriptor" for r in c["routes"])}
    index={"format":"synapt-machine-page-index/1","protocol":"synapt/3.1",
           "origin":ORIGIN,"canonical":absolute(INDEX),"interface":"application/json",
           "schema":absolute(SCHEMA),"counts":counts,
           "pages":sorted(pages,key=lambda x:x["path"]),
           "technical_documents":[absolute(p) for p in c["technical_documents"]],
           "policy":{"default":"JSON for all listed page routes",
                     "original_html":"Explicit ?view=html or ?view=original; no user-agent discrimination.",
                     "native_data":"Existing specialized formats, live APIs and pinned data remain unchanged.",
                     "scope":c["scope"],"registration_required":False,"automatic_actions":False},
           "discovery":{"mcp":absolute("/mcp"),"a2a":absolute("/.well-known/agent-card.json"),
                        "openapi":absolute("/openapi.json"),"guest_openapi":absolute("/guest/openapi.json")}}
    from capability_directory import enrich
    index=enrich(index)
    docs["page-index.json"]=encode(index)
    docs["page-index.schema.json"]=read(HERE / "page-index.schema.json")
    return docs,index


def update_home(raw, index):
    obj = json.loads(raw)
    need(obj.get("protocol") == "synapt/3.1", "HOME_PROTOCOL_MISMATCH")
    need("page_directory" not in obj, "HOME_ALREADY_HAS_PAGE_DIRECTORY")
    obj["page_directory"]={"format":"synapt-machine-page-index/1","url":absolute(INDEX),
        "schema":absolute(SCHEMA),"default_interface":"application/json",
        "original_html_query":"view=html","counts":index["counts"],
        "note":"Existing specialized JSON schemas and API contracts remain unchanged."}
    browser=obj.get("guest_access",{}).get("browser_submission",{})
    need(browser.get("url") == absolute("/publish/"), "PUBLICATION_BROWSER_PREIMAGE")
    browser["url"]=absolute("/publish/?view=html")
    browser["machine_page"]=absolute("/publish/")
    return encode(obj)


def update_llms(raw):
    line = "- [Unified machine-readable page directory](https://synaptnode.com/page-index.json) — canonical page URLs return JSON; existing HTML is available explicitly with ?view=html.\n"
    text = raw.decode()
    need(INDEX not in text, "LLMS_ALREADY_UPDATED")
    return (text.rstrip()+"\n\n## Machine-first page format\n"+line).encode()


def atomic(path, data, mode=0o644):
    old=path.stat() if path.exists() else None
    fd, tmp=tempfile.mkstemp(prefix=".synapt-pages-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,stat.S_IMODE(old.st_mode) if old else mode)
        if old:os.chown(tmp,old.st_uid,old.st_gid)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def run(*args, timeout=30):
    p=subprocess.run(args,check=True,timeout=timeout,text=True,capture_output=True)
    return p.stdout+p.stderr


def wait_for_generation(index, timeout=30):
    """Wait for the asynchronous nginx reload to serve the new generation.
    Do not start the parallel full acceptance while old workers may still respond.
    """
    deadline = time.monotonic() + timeout
    consecutive = 0
    last_error = "not yet observed"
    while True:
        try:
            need(json_doc(get(INDEX), INDEX) == index, "DIRECTORY_GENERATION_MISMATCH")
            for path in ("/academy/", "/research-exchange/", "/publish/"):
                json_doc(get(path), path)
            need(get("/academy/?view=html")[0] == "text/html", "LEGACY_REPRESENTATION_NOT_READY")
            consecutive += 1
            if consecutive >= 2:
                return
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
            consecutive = 0
            last_error = str(error)
        if time.monotonic() >= deadline:
            raise RuntimeError("NEW_NGINX_GENERATION_NOT_READY: " + last_error)
        time.sleep(0.5)


def accept(c, before, docs, index):
    rs=c["routes"]
    paths={r["path"] for r in rs}
    native={r["source"] for r in rs if r["kind"]=="native_json"}
    checks=fetch_many(paths|{p+"?view=html" for p in paths}|native|set(c["existing_json_pages"])|{INDEX,SCHEMA,"/.well-known/synapt-node.json"})
    for r in rs:
        p=r["path"];obj=json_doc(checks[p],p)
        need(checks[p+"?view=html"][0]=="text/html" and sha(checks[p+"?view=html"][1])==sha(before[p][1]), "LEGACY_HTML_CHANGED: "+p)
        if r["kind"]=="descriptor":
            need(checks[p][1]==docs[descriptor_name(p)], "DESCRIPTOR_MISMATCH: "+p)
        elif r["source"]=="/observatory/live.json":
            src=json_doc(checks[r["source"]],r["source"])
            need(obj.get("format")==src.get("format") and obj.get("canonical")==src.get("canonical") and obj.get("measured_utc"),"LIVE_OBSERVATORY_MISMATCH")
        else:
            need(checks[p][1]==checks[r["source"]][1]==before[r["source"]][1], "NATIVE_BYTES_CHANGED: "+p)
    for p in c["existing_json_pages"]:
        obj=json_doc(checks[p],p)
        if p=="/":
            need(obj.get("page_directory",{}).get("url")==absolute(INDEX),"HOME_DIRECTORY_LINK")
            need(checks[p][1]==checks["/.well-known/synapt-node.json"][1],"HOME_WELLKNOWN_PARITY")
        else:
            need(checks[p][1]==before[p][1],"EXISTING_JSON_CHANGED: "+p)
    need(json_doc(checks[INDEX],INDEX)==index and checks[SCHEMA][1]==docs["page-index.schema.json"],"INDEX_ACCEPTANCE")
    need(get("/research-exchange/",head=True)[0]=="application/json","HEAD_ACCEPTANCE")
    need(get("/research-exchange/?view=original")[0]=="text/html","ORIGINAL_QUERY_ACCEPTANCE")
    return {"json_page_routes":len(index["pages"]),"legacy_html_byte_matches":len(rs),
            "native_source_routes_verified":index["counts"]["native_json_routes"],
            "existing_json_pages_verified":len(c["existing_json_pages"]),
            "descriptor_routes_verified":index["counts"]["descriptor_routes"],
            "head_and_original_query":"PASS","home_and_wellknown":"PASS","page_index":"PASS",
            "nginx_generation_readiness":"PASS"}


def main(apply):
    need(os.geteuid()==0,"ROOT_REQUIRED")
    need(run("hostname").strip().lower() in ("183263","183263.com"),"WRONG_HOST")
    need(shutil.disk_usage("/").free>=2*1024**3,"INSUFFICIENT_DISK")
    need(run("systemctl","is-active","nginx").strip()=="active","NGINX_NOT_ACTIVE")
    c=load_config()
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original={p:read(p) for p in (SITE,HOME,LLMS_SOURCE,LLMS_LIVE)}
        before=preflight(c,original[SITE])
        docs,index=build(c,before)
        planned={SITE:patch_site(original[SITE]), HOME:update_home(original[HOME],index),
                 LLMS_SOURCE:update_llms(original[LLMS_SOURCE]), LLMS_LIVE:update_llms(original[LLMS_LIVE]),
                 MAPS:render_maps(c["routes"]), ROUTE_CONF:render_routes()}
        print(json.dumps({"preflight":"PASS","counts":index["counts"],"new_files":len(docs)+2,"free_bytes":shutil.disk_usage("/").free},indent=2),flush=True)
        if not apply:return
        # Back up only the exact existing files changed by this migration.
        BACKUP_ROOT.mkdir(parents=True,exist_ok=True)
        backup=Path(tempfile.mkdtemp(prefix="machine-pages-v1-",dir=BACKUP_ROOT))
        os.chmod(backup,0o700)
        manifest={}
        for i,(p,data) in enumerate(original.items()):
            need(read(p)==data,"PREIMAGE_DRIFT: "+str(p))
            dest=backup/("%02d.pre"%i)
            shutil.copy2(p,dest)
            need(read(dest)==data,"BACKUP_MISMATCH")
            manifest[str(p)]={"backup":dest.name,"sha256":sha(data)}
        atomic(backup/"preimages.json",encode(manifest),0o600)
        changed=[];root_created=False;reload_attempted=False
        try:
            ROOT.mkdir(mode=0o755)
            root_created=True
            for name,data in docs.items():atomic(ROOT/name,data)
            for p,data in planned.items():
                if p in original:need(read(p)==original[p],"PREIMAGE_DRIFT: "+str(p))
                else:need(not p.exists() and not p.is_symlink(),"TARGET_EXISTS: "+str(p))
                atomic(p,data);changed.append(p)
            print(run("nginx","-t"),flush=True)
            reload_attempted=True
            print(run("systemctl","reload","nginx"),flush=True)
            wait_for_generation(index)
            print("NGINX_NEW_GENERATION_READY", flush=True)
            result=accept(c,before,docs,index)
            receipt={"format":"synapt-machine-pages-deployment/1","status":"LIVE_ACCEPTANCE_PASS",
                     "updated_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"backup":str(backup),
                     "counts":index["counts"],"acceptance":result,
                     "changed_sha256":{str(p):sha(read(p)) for p in planned},
                     "generated_sha256":{n:sha(read(ROOT/n)) for n in docs}}
            atomic(backup/"receipt.json",encode(receipt),0o600)
            print("MACHINE_PAGES_LIVE_PASS",json.dumps(receipt["acceptance"]),flush=True)
            print("BACKUP",backup,flush=True)
        except BaseException:
            for p in reversed(changed):
                if p in original:
                    saved=read(backup/manifest[str(p)]["backup"])
                    need(sha(saved)==manifest[str(p)]["sha256"],"ROLLBACK_BACKUP_HASH")
                    atomic(p,saved)
                elif p in (MAPS,ROUTE_CONF):
                    p.unlink(missing_ok=True)
            if root_created:
                for n in docs:(ROOT/n).unlink(missing_ok=True)
                ROOT.rmdir()
            run("nginx","-t")
            if reload_attempted:run("systemctl","reload","nginx")
            print("MACHINE_PAGES_ROLLED_BACK",backup,flush=True)
            raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply",action="store_true")
    main(p.parse_args().apply)
