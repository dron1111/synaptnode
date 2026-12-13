"""Run reference regression tests offline against exact release files."""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from reference_docs import PINS

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-file", type=Path, required=True)
    parser.add_argument("--guide-root", type=Path, required=True)
    parser.add_argument("--citation-root", type=Path, required=True)
    args = parser.parse_args()
    base = args.base_file.read_bytes()
    if hashlib.sha256(base).hexdigest() != "d21c647dc2377935e0e4b5dcf98ab84daef9d4248e1fcf68d28a9fbb0ea66a28":
        raise ValueError("Original knowledge module SHA-256 mismatch")
    here = Path(__file__).parent
    with tempfile.TemporaryDirectory(prefix="synapt-reference-tests-") as directory:
        stage = Path(directory)
        (stage/"knowledge_tools.original.py").write_bytes(base)
        for name in ("reference_docs.py", "test_reference_docs.py"):
            shutil.copyfile(here/name,stage/name)
        for slug,(kind,name,route,digest) in PINS.items():
            root = args.guide_root if kind == "guide" else args.citation_root
            p = root/name
            if root.is_symlink() or p.is_symlink() or not p.is_file():
                raise ValueError("Invalid input document")
            raw=p.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=digest:
                raise ValueError("Document SHA-256 mismatch: "+slug)
            dest=stage/"fixtures"/kind/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)
        subprocess.run([sys.executable,"-B",str(stage/"test_reference_docs.py")],cwd=stage,check=True)
if __name__=="__main__":
    main()
