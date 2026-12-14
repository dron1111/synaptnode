#!/usr/bin/env python3
"""Independent offline compatibility of historical public research responses.

Fetch exactly seven public documents from the fixed HTTPS origin, verify their
historical SHA-256 pins, then exercise the candidate locally in a temporary
directory. No server management, deployment, guest records or live MCP calls.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from unittest.mock import patch
from research_tools import HASHES, VERSION, ResearchSnapshot, register_research_tools

HERE=Path(__file__).resolve().parent
ORIGIN="https://synaptnode.com"
PATHS={
 "benchmark.json":"/benchmark/index.json",
 "protocol-atlas.json":"/protocol-atlas/index.json",
 "compatibility.json":"/compatibility/index.json",
 "observatory.json":"/observatory/index.json",
 "dataset-manifest.json":"/dataset/manifest.json",
 VERSION+".json":"/dataset/"+VERSION+".json",
 VERSION+".csv":"/dataset/"+VERSION+".csv"
}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError("Historical fixture must not redirect")
def need(ok,message):
    if not ok:raise ValueError(message)
def fetch(root):
    need(set(PATHS)==set(HASHES),"Historical file list differs")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    for name,path in PATHS.items():
        req=urllib.request.Request(ORIGIN+path,headers={"User-Agent":"SynaptNode-Stats-Test/lab-historical-fixtures","Accept":"*/*"})
        with opener.open(req,timeout=12) as response:
            need(response.status==200 and response.geturl()==ORIGIN+path,"Unexpected public fixture response")
            raw=response.read(65537)
        need(len(raw)<=65536 and hashlib.sha256(raw).hexdigest()==HASHES[name],"Historical fixture changed: "+name)
        (root/name).write_bytes(raw)
        print("HISTORICAL_PUBLIC_PIN_PASS",name,len(raw),flush=True)
def compatibility(root):
    # Test the actual registered callables, with the original snapshot parser.
    class Registry:
        def __init__(self):self.tools={}
        def tool(self,annotations):
            def add(f):
                need(f.__name__ not in self.tools,"Duplicate tool")
                self.tools[f.__name__]=f;return f
            return add
    reg=Registry()
    register_research_tools(reg,{"readOnlyHint":True,"destructiveHint":False},root)
    base=ResearchSnapshot(root)
    need(set(reg.tools)=={"search_benchmark_results","compare_protocols","get_research_dataset","get_observatory_snapshot","get_compatibility_report"},"Historical tool names differ")
    benchmark=reg.tools["search_benchmark_results"]
    for query in ("","MCP knowledge","ＭＣＰ knowledge","absent-unique-term"):
        for limit in (1,4):
            expected=base.benchmark(query,limit)
            need(benchmark(query,limit)==expected,"Original benchmark response differs")
            v=benchmark(query,limit,experiment="list")
            need({k:w for k,w in v.items() if k!="lab"}==expected,"Historical fields changed with Lab")
            need(v["lab"]["format"]=="synapt-lab-index/1","Lab index differs")
    for p in ("all","MCP","A2A","OpenAPI"):
        need(reg.tools["compare_protocols"](p)==base.protocols(p),"Historical protocol response differs")
    for full in (False,True):
        need(reg.tools["get_research_dataset"](full)==base.dataset_view(full),"Historical dataset differs")
    need(reg.tools["get_observatory_snapshot"]()==base.section("observatory"),"Historical observatory differs")
    need(reg.tools["get_compatibility_report"]()==base.section("compatibility"),"Historical compatibility differs")
    print("HISTORICAL_TOOL_COMPATIBILITY_PASS",json.dumps({"registered_tools":5,"benchmark_variants":8,"protocol_variants":4,"dataset_variants":2,"other_views":2,"original_fields_preserved":True}),flush=True)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture",type=Path,help="Existing local directory of seven public documents; omit to fetch exact public fixtures")
    a=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="synaptlab-historical-") as d:
        root=Path(d)
        if a.fixture is None:fetch(root)
        else:
            for name in PATHS:
                p=a.fixture/name
                need(p.is_file() and not p.is_symlink(),"Missing local public fixture")
                with p.open("rb") as f:raw=f.read(65537)
                need(len(raw)<=65536 and hashlib.sha256(raw).hexdigest()==HASHES[name],"Local historical fixture changed")
                (root/name).write_bytes(raw)
                print("HISTORICAL_LOCAL_PIN_PASS",name,len(raw),flush=True)
        subprocess.run([sys.executable,"-B",str(HERE/"test_research_tools.py"),"--snapshot",str(root)],check=True,timeout=60)
        compatibility(root)
        print("LAB_HISTORICAL_REGRESSION_PASS",json.dumps({"public_source_pins":7,"historical_unit_tests":14,"historical_registered_tools":5,"production_deployment":False}),flush=True)
if __name__=="__main__":main()
