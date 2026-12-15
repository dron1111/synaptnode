#!/usr/bin/env python3
"""Verify the reviewed generation, then publish only public discovery metadata."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from entry_points import ORIGIN, build, encode, need, validate_source

ROOT = Path("/var/www/synaptnode-public-content/20261213-content-research-v1")
D = Path("/var/www/synaptnode-discovery")
BACKUPS = Path("/root/synaptnode-backups")
LOCK = Path("/run/lock/synaptnode-content.lock")
FILES = {
    "home": ROOT / "home.json",
    "json": ROOT / "discovery-v1/index.json",
    "html": ROOT / "discovery-v1/index.html",
    "markdown": ROOT / "discovery-v1/index.md",
    "protocol": ROOT / "protocol.txt",
    "llms_source": ROOT / "llms.txt",
    "llms": Path("/var/www/synaptnode-observatory-live-v1/llms.txt"),
    "sitemap": D / "sitemap.xml",
    "feed": D / "pulse.json",
    "mcp_feed": Path("/opt/synaptnode/mcp-discovery/pulse.json"),
}
PIN = {
    "home": "e150da1982530c3f7d13ee96264bae82c40b8166d949d503e7dcabbafb460cfa",
    "protocol": "4d1d53a094d0280dff35e5ba2eb5adbdea6b68caafb6eb1de9b337dab3d2e41d",
    "llms_source": "432bc5b4e653e32dfe07ac5f12117c27519da83dca0e0c6698e19167f7cfd458",
    "json": "c0c5fe50c80cf5eaebe086f8bea3b939e0738daaad0a96d666147350aa3b352b",
    "markdown": "4db0166f85fdf12176a366a8a37311e7a43f3a4e336c4ac1fb4b63d814277997",
    "html": "29ddceff508fcbe2cb3505eaa8ea329e20047371b46ed652b6d53432214a5dba",
    "llms": "5f8ce996f00e7168d5daa0d7e7a9196946f25612fadf0086e3fcdc221e1fe86e",
    "sitemap": "b74cc651c6c4776a6c4a78dc6f97341f21aa8d0a50c98f9ec1ad6ec541336d45",
    "feed": "03fe339591f4f3ef111b250204373e745baf9f0ed2195df59e5fbb523fd82026",
    "mcp_feed": "03fe339591f4f3ef111b250204373e745baf9f0ed2195df59e5fbb523fd82026",
}
PUBLIC = {
    "/": "home", "/.well-known/synapt-node.json": "home",
    "/discovery/": "json", "/discovery/index.json": "json",
    "/discovery/index.md": "markdown", "/discovery/?view=html": "html",
    "/llms.txt": "llms", "/protocol": "protocol",
    "/sitemap.xml": "sitemap", "/pulse.json": "feed",
}
PROTECTED = {
    "/page-index.json": "a774585da73b19424aa356218231980d501f726ec6f056d8e3fd8879d90ad945",
    "/page-index.schema.json": "3ad47ec409c67b3e054baa37b86f7e43c290bf077b2da159fba23db1a29b2eeb",
    "/beacon.json": "fb04d26862d195877f60c7088059cd1d4841ca0ccf6a5ec134683136af3dea99",
    "/robots.txt": "b9c14981ea7d4b4b26dba12457ba0b26b3447f9f1409be2ce66b1595dd85fadd",
}
UA = "SynaptNode-Stats-Test/synaptdiscovery-v1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 524288
         and path.resolve() == path, "Unexpected target " + str(path))
    return path.read_bytes()


def atomic(path, data, attrs=None):
    fd, tmp = tempfile.mkstemp(prefix=".synapt-entry-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            if attrs:
                os.fchown(stream.fileno(), attrs.st_uid, attrs.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(attrs.st_mode))
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def get(path):
    need(path in PUBLIC or path in PROTECTED, "Unexpected path")
    data = subprocess.check_output([
        "curl", "--silent", "--show-error", "--noproxy", "*", "--connect-timeout", "4",
        "--resolve", "synaptnode.com:443:127.0.0.1", "--max-time", "12",
        "--max-filesize", "524288", "-A", UA, "-w", "\n%{http_code}", ORIGIN + path,
    ], timeout=15)
    body, status = data.rsplit(b"\n", 1)
    need(status == b"200", "Unexpected HTTP status " + path)
    return body


def verify(values):
    for path, key in PUBLIC.items():
        need(get(path) == values[key], "Live file differs " + path)
    docs = {path: get(path) for path in PROTECTED}
    for path, expected in PROTECTED.items():
        need(sha(docs[path]) == expected, "Public dependency changed " + path)
    validate_source(json.loads(docs["/page-index.json"]), json.loads(docs["/beacon.json"]))


def commit(before, after, published):
    need(set(before) == set(after) == set(FILES), "Target set differs")
    folder = Path(tempfile.mkdtemp(prefix="synapt-discovery-capabilities-", dir=BACKUPS))
    attrs = {key: p.lstat() for key, p in FILES.items()}
    manifest = {}
    for key, p in FILES.items():
        saved = folder / (key + ".pre")
        need(read(p) == before[key], "Concurrent change before backup " + key)
        atomic(saved, before[key])
        need(read(saved) == before[key], "Backup mismatch " + key)
        manifest[key] = {"target": str(p), "saved": saved.name, "before": sha(before[key]),
                         "after": sha(after[key])}
    atomic(folder / "plan.json", encode(manifest))
    print("BACKUP", folder, flush=True)
    changed = []
    try:
        for key, data in after.items():
            p = FILES[key]
            need(read(p) == before[key], "Concurrent change during publish " + key)
            atomic(p, data, attrs[key])
            changed.append(key)
        need(all(read(p) == after[k] for k, p in FILES.items()), "Installed bytes differ")
        verify(after)
        receipt = {"status": "LIVE_PASS", "published_utc": published, "targets": manifest,
                   "checks": list(PUBLIC), "unchanged": PROTECTED}
        atomic(folder / "receipt.json", encode(receipt))
    except BaseException:
        conflicts = []
        for key in reversed(changed):
            p = FILES[key]
            try:
                raw = read(folder / manifest[key]["saved"])
                need(raw == before[key] and read(p) == after[key], "Unexpected drift")
                atomic(p, raw, attrs[key])
                need(read(p) == before[key], "Restore failed")
            except (OSError, ValueError):
                conflicts.append(key)
        if conflicts:
            raise RuntimeError("Rollback requires review: " + repr(conflicts))
        print("DISCOVERY_ROLLED_BACK", flush=True)
        raise
    print("DISCOVERY_LIVE_PASS", len(PUBLIC), "URLs", len(FILES), "files", published, flush=True)


def main(apply=False):
    need(os.geteuid() == 0 and subprocess.check_output(["hostname"], text=True).strip().lower()
         in ("183263", "183263.com"), "Unexpected host")
    need(BACKUPS.is_dir() and not BACKUPS.is_symlink(), "Backup root missing")
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = {k: read(p) for k, p in FILES.items()}
        for key, value in before.items():
            need(sha(value) == PIN[key], "Source changed or already installed " + key)
        verify(before)
        published = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        after = build(before, published)
        need(set(after) == set(FILES) and all(0 < len(b) <= 524288 for b in after.values()), "Plan")
        print("DISCOVERY_PREFLIGHT_PASS", len(PUBLIC), "URLs", len(PROTECTED), "protected", flush=True)
        if apply:
            commit(before, after, published)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    main(parser.parse_args().apply)
