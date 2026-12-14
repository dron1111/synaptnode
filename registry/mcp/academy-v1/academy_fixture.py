"""Recover exact published Academy beta bytes from the accepted local release builder."""
import sys
from pathlib import Path
REPO=Path(__file__).resolve().parents[3]
def build_academy_fixture(root):
    sys.path.insert(0,str(REPO/"releases/man-v1"))
    try:
        from build_man_beta import prepare,encode,sha
        payload,_,manifest=prepare()
        if sha(encode(manifest))!="094d4341e74eefc8a4434bfe8f95d69d6d080c40ddd69bf734e51155392ad657":raise ValueError("Unexpected beta release")
    finally:sys.path.pop(0)
    root=Path(root);root.mkdir()
    for name,b in payload.items():
        if name.startswith("public/academy/"):
            p=root/name[len("public/academy/"):];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    return root
