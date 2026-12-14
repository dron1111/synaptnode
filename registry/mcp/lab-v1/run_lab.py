"""Run SynaptLab locally from the pinned repository archive, with no network."""
import argparse,hashlib,json,tempfile,zipfile
from pathlib import Path
from lab_experiments import run_experiment,canonical
REPO=Path(__file__).resolve().parents[3]
ARCHIVE=REPO/"core/v1/synaptcore-v1-candidate.zip"
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("experiment",choices=("list","catalog-integrity-v1","search-consistency-v1"));a=p.parse_args()
    raw=ARCHIVE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f":raise ValueError("Frozen archive differs")
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);prefix="public/unified-search/catalog/"
        with zipfile.ZipFile(ARCHIVE) as z:
            seen=set()
            for item in z.infolist():
                if not item.filename.startswith(prefix) or item.filename==prefix:continue
                n=item.filename[len(prefix):]
                if "/" in n or n in (".","..") or n in seen or item.file_size>250000:raise ValueError("Unexpected archive entry")
                seen.add(n);(root/n).write_bytes(z.read(item))
            if len(seen)!=19:raise ValueError("Unexpected archive size")
        result=run_experiment(a.experiment,root=root)
        print(json.dumps(result,ensure_ascii=False,sort_keys=True),flush=True)
        if result.get("status")=="FAIL":raise SystemExit(1)
if __name__=="__main__":main()
