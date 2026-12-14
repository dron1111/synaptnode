#!/usr/bin/env python3
"""Build a portable, deterministic, offline research-only reproduction kit.

The kit intentionally contains no server installer, production configuration,
credentials, historical guest records, or automatic publishing workflow.
"""
import hashlib,json,zipfile,subprocess,sys
from pathlib import Path
from lab_experiments import canonical
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
ROOT=REPO.parent if not (REPO/"core/v1/synaptcore-v1-candidate.zip").exists() else REPO
# Preserve the repository relative layout expected by run_lab.py.
PREFIX="registry/mcp/lab-v1/"
FILES=("lab_experiments.py","run_lab.py","synapt_core.py","read_refs.py","LAB_RESULTS.json","REPRODUCIBILITY.md")
ARCHIVE="core/v1/synaptcore-v1-candidate.zip"
ARCHIVE_PIN="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f"
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,message):
    if not ok:raise ValueError(message)
def main():
    if len(sys.argv)!=2:raise ValueError("Expected new local ZIP output path")
    target=Path(sys.argv[1])
    payload={PREFIX+n:(HERE/n).read_bytes() for n in FILES}
    payload[ARCHIVE]=(ROOT/ARCHIVE).read_bytes()
    need(sha(payload[ARCHIVE])==ARCHIVE_PIN,"Frozen archive differs")
    expected=json.loads(payload[PREFIX+"LAB_RESULTS.json"])["results"]
    need(len(expected)==2,"Expected two original results")
    for r in expected:
        local=json.loads(subprocess.check_output([sys.executable,"-B",str(HERE/"run_lab.py"),r["experiment_id"]],timeout=30))
        need(local==r,"Reproduced result differs from CI")
        unsigned=dict(r);d=unsigned.pop("result_sha256")
        need(sha(canonical(unsigned))==d,"Original result digest differs")
    payload["KIT_MANIFEST.json"]=(json.dumps({"format":"synaptlab-reproduction-kit/1","scope":"offline historical snapshot research only","files":{n:{"bytes":len(b),"sha256":sha(b)} for n,b in sorted(payload.items())},"expected_results":{r["experiment_id"]:r["result_sha256"] for r in expected}},indent=2,ensure_ascii=False,sort_keys=True)+"\n").encode()
    with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,b in sorted(payload.items()):
            i=zipfile.ZipInfo(name,date_time=(2026,12,14,0,0,0));i.create_system=3;i.external_attr=0o100644<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    print("LAB_REPRODUCTION_KIT_PASS",json.dumps({"files":len(payload),"bytes":target.stat().st_size,"sha256":sha(target.read_bytes()),"exact_results_reproduced":2}),flush=True)
if __name__=="__main__":main()
