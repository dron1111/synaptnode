#!/usr/bin/env python3
"""Verify pinned local files and run only offline fixture tests."""
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
ROOT=Path(__file__).resolve().parent
LIMIT=4_000_000

def need(ok,message):
    if not ok: raise RuntimeError(message)

def bounded_path(name):
    p=PurePosixPath(name)
    need(isinstance(name,str) and not p.is_absolute() and p.parts and str(p)==name and all(x not in ("",".","..") for x in p.parts),"Unexpected bundle path")
    current=ROOT
    for part in p.parts:
        current=current/part
        need(not current.is_symlink(),"Symlink rejected: "+name)
    need(stat.S_ISREG(current.stat().st_mode) and current.stat().st_size<=LIMIT,"Invalid file")
    return current

def verify():
    m=json.loads((ROOT/"manifest.json").read_text())
    need(m["format"]=="synapt-integrated-candidate/1" and m["deployment"]=="NOT_DEPLOYED","Wrong bundle")
    seen=set()
    files=m["files"]
    need(len(files)<=150,"Too many bundle files")
    for e in files:
        n=e["target"]
        need(n not in seen,"Duplicate file");seen.add(n)
        p=bounded_path(n)
        with p.open("rb") as f:b=f.read(LIMIT+1)
        blob=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
        need(len(b)==e["bytes"] and len(b)<=LIMIT and blob==e["git_blob"],"Source blob differs: "+n)
        if n.endswith(".json"):json.loads(b)
    need(sum(n.startswith("public/") for n in seen)==43,"Wrong public asset count")
    return len(seen)

def run(args,cwd):
    subprocess.run(args,cwd=cwd,check=True,timeout=90)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only",action="store_true")
    a=parser.parse_args()
    verified=verify()
    print(json.dumps({"status":"SOURCE_PINS_PASS","files":verified,"deployment":"NOT_DEPLOYED"}),flush=True)
    if a.verify_only:return
    node=shutil.which("node")
    need(node,"Node.js 18+ required for local JavaScript checks")
    guest=ROOT/"qa/guest"
    run([node,"test_app.js"],guest)
    run([node,"test_academy.js"],ROOT/"qa/academy")
    net=ROOT/"qa/network/frozen-core-audit"
    run([node,"test_network.js"],net)
    archive=ROOT/"qa/network/frozen-core.zip"
    need(hashlib.sha256(archive.read_bytes()).hexdigest()=="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f","Unexpected frozen catalog archive")
    pin="e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1"
    with tempfile.TemporaryDirectory(prefix="synapt-network-fixture-") as d:
        path=Path(d)
        with zipfile.ZipFile(archive) as z:
            seen=set()
            for item in z.infolist():
                m=re.fullmatch(r"public/unified-search/catalog/(manifest\.json|[a-z]+-[0-9]{3}\.jsonl)",item.filename)
                if not m:continue
                name=m[1];need(name not in seen and item.file_size<=250000,"Invalid frozen catalog entry")
                seen.add(name);(path/name).write_bytes(z.read(item))
            need(len(seen)==19,"Unexpected frozen catalog count")
        output=subprocess.check_output([node,str(net/"compare.js"),"inspect",str(path),pin],cwd=net,timeout=60)
        inv=json.loads(output);need(inv["external_records"]==1136 and inv["identity_groups"]==1136 and inv["verified_shards"]==18,"Inventory differs")
        output=subprocess.check_output([node,str(net/"compare.js"),"compare",str(path),pin,str(path),pin],cwd=net,timeout=60)
        diff=json.loads(output);need(diff["identity_group_counts"]["unchanged"]==1136 and not diff["changes"],"Frozen self-comparison differs")
    print("OFFLINE_NODE_AND_CATALOG_PASS",flush=True)
    need(importlib.util.find_spec("cryptography"),"cryptography required for local guest regression checks; no automatic installation")
    pytests=("test_guest_trial.py","test_public_world.py","test_public_collections.py","test_public_projects.py","test_public_passports.py","test_public_reviews.py","test_public_memory.py","test_integration.py","test_memory_lineage.py")
    for name in pytests:run([sys.executable,"-B",name],guest)
    print(json.dumps({"status":"OFFLINE_TESTS_PASS","verified_source_files":verified,"guest_test_suites":len(pytests),"node_test_suites":3,"frozen_catalog_checks":2,"deployment":"NOT_DEPLOYED"}))
if __name__=="__main__":main()
