#!/usr/bin/env python3
"""Guarded single-asset update for the live SynaptResearch workspace."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import urllib.request
from pathlib import Path

SOURCE_COMMIT = "b1d9b980b1fe73e842cca1e589be3ebe02c09f42"
SOURCE_PATH = "research/exchange-v1/workspace/app.js"
SOURCE_SHA256 = "366e1d984b06cedd1ed378f8b119bde9d34794d1b1a8e309e1969d8b33db319b"
ORIGIN = "https://synaptnode.com"
TARGET = Path("/var/www/synaptnode-research-exchange-v1/workspace/app.js")
PAGE = ORIGIN + "/research-exchange/workspace/"
ASSET = ORIGIN + "/research-exchange/workspace/app.js"
BACKUP_ROOT = Path("/root/synaptnode-backups")
LOCK = Path("/run/lock/synaptnode-content.lock")
SERVICES = ("nginx", "synaptnode-discovery-a2a.service", "synaptnode-discovery-mcp.service")


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fetch_source():
    url = f"https://raw.githubusercontent.com/dron1111/synaptnode/{SOURCE_COMMIT}/{SOURCE_PATH}"
    req = urllib.request.Request(url, headers={"User-Agent": "SynaptNode-workspace-asset-update/1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        data = response.read(500_001)
    need(len(data) <= 500_000, "SOURCE_TOO_LARGE")
    need(digest(data) == SOURCE_SHA256, "PINNED_SOURCE_SHA256_MISMATCH")
    return data


def atomic_write(path, data):
    old = path.stat()
    fd, tmp = tempfile.mkstemp(prefix=".synapt-workspace-update-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, stat.S_IMODE(old.st_mode))
        os.chown(tmp, old.st_uid, old.st_gid)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def create_backup(before):
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = BACKUP_ROOT / ("research-exchange-workspace-update-v1-" + stamp)
    directory.mkdir(mode=0o700)
    target = directory / "workspace-app.js.pre"
    shutil.copy2(TARGET, target)
    need(digest(target.read_bytes()) == digest(before), "PREIMAGE_BACKUP_HASH_MISMATCH")
    manifest = {
        "format": "synapt-workspace-asset-preimage/1",
        "source_path": str(TARGET),
        "backup_path": str(target),
        "sha256": digest(before),
        "bytes": len(before),
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    (directory / "preimage-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    os.chmod(directory / "preimage-manifest.json", 0o600)
    os.chmod(directory, 0o700)
    return directory, target


def verify_live(expected):
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "SynaptNode-workspace-asset-acceptance/1"})
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, response.read(600_000), response.headers
    status, page, page_headers = get(PAGE)
    need(status == 200 and b"Research collaboration workspace" in page, "WORKSPACE_PAGE_FAILED")
    need("default-src 'self'" in page_headers.get("Content-Security-Policy", ""), "WORKSPACE_PAGE_CSP_MISSING")
    status, asset, asset_headers = get(ASSET + "?acceptance=" + expected[:12])
    need(status == 200, "WORKSPACE_ASSET_HTTP_FAILED")
    need(digest(asset) == expected, "WORKSPACE_ASSET_LIVE_HASH_MISMATCH")
    need(b"ruProjectCopy" in asset and "Повысить точность публичного атласа".encode("utf-8") in asset,
         "RUSSIAN_PROJECT_COPY_MISSING")
    need("default-src 'none'" in asset_headers.get("Content-Security-Policy", ""), "WORKSPACE_ASSET_CSP_MISSING")
    return {"page": "PASS", "asset_http": 200, "asset_sha256": expected, "russian_project_copy": "PASS"}


def main(apply):
    need(os.geteuid() == 0, "ROOT_REQUIRED")
    host = subprocess.check_output(["hostname"], text=True).strip().lower()
    need(host in ("183263", "183263.com"), "WRONG_HOST: " + host)
    need(TARGET.is_file() and not TARGET.is_symlink(), "WORKSPACE_ASSET_NOT_REGULAR")
    for service in SERVICES:
        subprocess.run(["systemctl", "is-active", "--quiet", service], check=True, timeout=10)
    source = fetch_source()
    before = TARGET.read_bytes()
    need(len(before) <= 500_000, "LIVE_ASSET_TOO_LARGE")
    expected = digest(source)
    if digest(before) == expected:
        print(json.dumps({"status": "ALREADY_CURRENT", "sha256": expected, "live": verify_live(expected)}, indent=2))
        return
    if not apply:
        print(json.dumps({"preflight": "PASS", "current_sha256": digest(before),
            "target_sha256": expected, "bytes": len(source)}, indent=2))
        return
    with open(LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup_dir, backup_file = create_backup(before)
        try:
            atomic_write(TARGET, source)
            node = shutil.which("node")
            if node:
                subprocess.run([node, "--check", str(TARGET)], check=True, timeout=30)
            live = verify_live(expected)
            receipt = {
                "format": "synapt-workspace-asset-update/1",
                "status": "LIVE_ACCEPTANCE_PASS",
                "source_commit": SOURCE_COMMIT,
                "source_sha256": expected,
                "backup": str(backup_file),
                "updated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "live_acceptance": live,
                "node_syntax": "PASS" if node else "SKIPPED_NODE_NOT_INSTALLED",
            }
            receipt_path = backup_dir / "update-receipt.json"
            receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
            os.chmod(receipt_path, 0o600)
            print("WORKSPACE_RUSSIAN_COPY_LIVE_PASS")
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        except BaseException:
            atomic_write(TARGET, backup_file.read_bytes())
            need(digest(TARGET.read_bytes()) == digest(before), "WORKSPACE_ASSET_ROLLBACK_HASH_MISMATCH")
            print("WORKSPACE_ASSET_ROLLED_BACK", str(backup_file), flush=True)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    main(parser.parse_args().apply)
