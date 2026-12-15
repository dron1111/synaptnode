#!/usr/bin/env python3
"""Verify and install only an additive directory revision and public beacon link."""
import argparse, datetime as dt, fcntl, hashlib, json, os, stat, subprocess, tempfile
from pathlib import Path
from capability_directory import enrich, validate_contracts, beacon_link, local, ORIGIN, INDEX, SCHEMA, CONTRACTS, need
import deploy as routing

ROOT = Path("/var/www/synaptnode-machine-pages-v1")
PAGE = ROOT / "page-index.json"
SCHEMA_FILE = ROOT / "page-index.schema.json"
BEACON = Path("/var/www/synaptnode-discovery/beacon.json")
BACKUPS = Path("/root/synaptnode-backups")
LOCK = Path("/run/lock/synaptnode-content.lock")


def verify_legacy(before,after):
    a=json.loads(before);b=json.loads(after)
    for p in b["pages"]:p.pop("capability_id",None)
    b.pop("capability_directory",None)
    for p in a["pages"]:p.pop("capability_id",None)
    a.pop("capability_directory",None)
    need(a==b,"Unexpected legacy directory modification")


def main(apply=False):
    need(os.geteuid()==0 and subprocess.check_output(["hostname"],text=True).strip().lower() in ("183263","183263.com"),"Wrong host")
    need(ROOT.is_dir() and not ROOT.is_symlink(),"Machine pages not installed")
    with open(LOCK,"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original={p:routing.read(p) for p in (PAGE,SCHEMA_FILE,BEACON)}
        base=json.loads(original[PAGE]); need(base["counts"]["pages"]==115,"Expected audited 115-page generation")
        for path,filename in (("/page-index.json",PAGE),("/page-index.schema.json",SCHEMA_FILE),("/beacon.json",BEACON)):
            need(routing.get(path)[1]==original[filename],"Preimage HTTP mismatch "+path)
        home=routing.json_doc(routing.get("/"),"/")
        need(home["page_directory"]["url"]==INDEX,"Home discovery missing")
        new=enrich(base)
        need(len(routing.encode(new)) <= 524288, "Directory exceeds the MCP and A2A reader limit")
        contracts={local(p):routing.json_doc(routing.get(p),p) for p in sorted(CONTRACTS)}
        validate_contracts(new["capability_directory"],contracts)
        docs={p for g in new["capability_directory"]["groups"] for p in g["documents"]}
        for url in sorted(docs):
            if url==INDEX:continue
            routing.get(url[len(ORIGIN):])
        desired={PAGE:routing.encode(new),SCHEMA_FILE:routing.read(routing.HERE/"page-index.schema.json"),
                 BEACON:routing.encode(beacon_link(json.loads(original[BEACON])))}
        verify_legacy(original[PAGE],desired[PAGE])
        prev_schema=json.loads(original[SCHEMA_FILE]);next_schema=json.loads(desired[SCHEMA_FILE])
        need(prev_schema["$id"]==next_schema["$id"]==SCHEMA,"Schema identity mismatch")
        # Previous schema is otherwise unchanged; the new fields are optional.
        prev_schema["properties"].pop("capability_directory",None)
        next_schema["properties"].pop("capability_directory",None)
        for v in (prev_schema,next_schema):v["properties"]["pages"]["items"]["properties"].pop("capability_id",None)
        need(prev_schema==next_schema,"Non-additive schema change")
        print("CAPABILITY_PREFLIGHT_PASS",json.dumps(new["capability_directory"]["counts"]),flush=True)
        if not apply:return
        if original==desired:
            print("ALREADY_CURRENT",flush=True);return
        backup=Path(tempfile.mkdtemp(prefix="capability-directory-v1-",dir=BACKUPS));os.chmod(backup,0o700)
        saved={}
        for i,(p,data) in enumerate(original.items()):
            need(routing.read(p)==data,"Preimage drift")
            q=backup/("%02d.pre"%i)
            routing.atomic(q,data,0o600);need(routing.read(q)==data,"Backup mismatch")
            saved[p]=q
        changed=[]
        try:
            for p,data in desired.items():
                need(routing.read(p)==original[p],"Concurrent modification")
                routing.atomic(p,data)
                changed.append(p)
            for path,p in (("/page-index.json",PAGE),("/page-index.schema.json",SCHEMA_FILE),("/beacon.json",BEACON)):
                need(routing.get(path)[1]==desired[p],"Live bytes differ "+path)
            for path in ("/academy/","/research-exchange/","/network/"):
                routing.json_doc(routing.get(path),path)
            need(routing.get("/publish/?view=html")[0]=="text/html","Legacy publication form changed")
            receipt={"format":"synapt-capability-directory-receipt/1","status":"LIVE_PASS","counts":new["capability_directory"]["counts"],
                    "utc":dt.datetime.now(dt.timezone.utc).isoformat(),"backup":str(backup),
                    "preimages":{str(p):{"file":saved[p].name,"sha256":hashlib.sha256(original[p]).hexdigest()} for p in original},
                    "postimages":{str(p):hashlib.sha256(v).hexdigest() for p,v in desired.items()},
                    "scope":"Directory, additive schema, public beacon only. No service restart or guest/account operations."}
            routing.atomic(backup/"receipt.json",routing.encode(receipt),0o600)
            print("CAPABILITY_DIRECTORY_LIVE_PASS",json.dumps(receipt["counts"]),flush=True)
            print("BACKUP",backup,flush=True)
        except BaseException:
            for p in reversed(changed):
                raw=routing.read(saved[p]);need(raw==original[p],"Rollback hash mismatch")
                routing.atomic(p,raw)
            print("CAPABILITY_DIRECTORY_ROLLED_BACK",backup,flush=True)
            raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--apply",action="store_true")
    main(p.parse_args().apply)
