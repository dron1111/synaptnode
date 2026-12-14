#!/usr/bin/env python3
"""Install the pinned, read-only SynaptResearch Collaboration Workspace.

Requires a fresh preimage backup created by the reviewed operator backup step.
No guest submissions, user accounts, database writes or task assignment occur.
"""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

COMMIT = "2741783bb915dd00f23715e259230e2e2db2ccef"
ORIGIN = "https://synaptnode.com"
ROOT = Path("/var/www/synaptnode-research-exchange-v1")
WORKSPACE = ROOT / "workspace"
NGINX_SITE = Path("/etc/nginx/sites-available/synaptnode.com")
WORKSPACE_SNIPPET = Path("/etc/nginx/snippets/synaptnode-research-workspace-v1.conf")
HOME = Path("/var/www/synaptnode-public-content/20261213-content-research-v1/home.json")
CATALOG = Path("/var/www/synaptnode-public-content/20261213-content-research-v1/catalog.json")
LLMS_LIVE = Path("/var/www/synaptnode-observatory-live-v1/llms.txt")
LLMS_SOURCE = Path("/var/www/synaptnode-public-content/20261213-content-research-v1/llms.txt")
SITEMAP = Path("/var/www/synaptnode-discovery/sitemap.xml")
BEACON = Path("/var/www/synaptnode-discovery/beacon.json")
A2A = Path("/opt/synaptnode/a2a-discovery")
MCP = Path("/opt/synaptnode/mcp-discovery")
A2A_SERVICE = "synaptnode-discovery-a2a.service"
MCP_SERVICE = "synaptnode-discovery-mcp.service"
NGINX_SERVICE = "nginx"

SOURCE_SHA256 = {
    "research/exchange-v1/index.html": "f065594b6501087b0c3c67eb88e55895cb7b5cffceffbf524f38e99c9646feb7",
    "research/exchange-v1/app.js": "51c87f28409838c5678008ade76464b7264137d94e43ceeb46fbce16d60e0889",
    "research/exchange-v1/index.json": "ebc293a14d761b4537616b37078913227d48c23fca2ea11d454af77af26bdea1",
    "research/exchange-v1/README.md": "847f1fb27eec2cef0ca81be478053578d2029ebabfc2a51d23516daa7e5776f1",
    "research/exchange-v1/workspace/index.html": "0df5eb6c2de5e512ae0973b2ab537465d6d5a8f1312d1b4b9af82d89f3072ebc",
    "research/exchange-v1/workspace/app.js": "7afebf329f95462b7850ee9ccecd9d5d330b5e82da3c6700f7c6c05b6adfccaa",
    "research/exchange-v1/workspace/style.css": "a79bb5ea64f03a859d9bd9812389fce90341fd830ac33e0138de7c2f8732f1fb",
    "registry/a2a/adapter.py": "2be8c8ab63e1acfb80ef69d9edf92e9d9d112a3ad763ebdeeaab584d8eb569ab",
    "registry/a2a/agent-card.json": "c51104ab877057d270cbf14d1c771bd844a1a3cd49a4187b2f0624e05fa9f666",
    "registry/a2a/test_adapter.py": "f5ada78b033047229fa82071277d5e1c7c09cc449021d8241822491e99375b67",
    "beacon.json": "445f45c90fadc552f43a542cc8f5bf7d0e2fffd888346ebc58c7169da772a13f",
}
STATIC_TARGETS = {
    "research/exchange-v1/index.html": ROOT / "index.html",
    "research/exchange-v1/app.js": ROOT / "app.js",
    "research/exchange-v1/index.json": ROOT / "index.json",
    "research/exchange-v1/README.md": ROOT / "README.md",
    "research/exchange-v1/workspace/index.html": WORKSPACE / "index.html",
    "research/exchange-v1/workspace/app.js": WORKSPACE / "app.js",
    "research/exchange-v1/workspace/style.css": WORKSPACE / "style.css",
    "registry/a2a/adapter.py": A2A / "adapter.py",
    "registry/a2a/agent-card.json": A2A / "agent-card.json",
    "registry/a2a/test_adapter.py": A2A / "test_adapter.py",
    "beacon.json": BEACON,
}
BACKUP_FILES = {
    ROOT / "index.html": "index.html.pre",
    ROOT / "app.js": "app.js.pre",
    ROOT / "index.json": "index.json.pre",
    ROOT / "README.md": "README.md.pre",
    NGINX_SITE: "nginx-site.pre",
    Path("/etc/nginx/snippets/synaptnode-research-exchange-v1.conf"): "exchange-snippet.pre",
    Path("/etc/nginx/snippets/synaptnode-research-exchange-task-kit-v1.conf"): "task-kit-snippet.pre",
    HOME: "home.json.pre",
    CATALOG: "catalog.json.pre",
    LLMS_LIVE: "llms-live.txt.pre",
    LLMS_SOURCE: "llms-source.txt.pre",
    SITEMAP: "sitemap.xml.pre",
    BEACON: "beacon-public.json.pre",
    A2A / "adapter.py": "a2a-adapter.py.pre",
    A2A / "agent-card.json": "a2a-card.json.pre",
    A2A / "test_adapter.py": "a2a-test.py.pre",
    MCP / "synapt_mcp.py": "mcp-source.py.pre",
}
NEW_FILES = [WORKSPACE / "index.html", WORKSPACE / "app.js", WORKSPACE / "style.css", WORKSPACE_SNIPPET]
WORKSPACE_URL = ORIGIN + "/research-exchange/workspace/"

SNIPPET = '''location = /research-exchange/workspace {
    return 308 https://synaptnode.com/research-exchange/workspace/;
}
location = /research-exchange/workspace/ {
    rewrite ^ /_synapt_research_exchange_workspace_v1/index.html last;
}
location = /_synapt_research_exchange_workspace_v1/index.html {
    internal;
    alias /var/www/synaptnode-research-exchange-v1/workspace/index.html;
    default_type text/html;
    charset utf-8;
    limit_except GET { deny all; }
    add_header Strict-Transport-Security "max-age=86400" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'" always;
    add_header Cache-Control "public, max-age=300" always;
}
location = /research-exchange/workspace/app.js {
    alias /var/www/synaptnode-research-exchange-v1/workspace/app.js;
    default_type application/javascript;
    charset utf-8;
    limit_except GET { deny all; }
    add_header Strict-Transport-Security "max-age=86400" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Content-Security-Policy "default-src 'none'; base-uri 'none'; frame-ancestors 'none'" always;
    add_header Cache-Control "public, max-age=300" always;
}
location = /research-exchange/workspace/style.css {
    alias /var/www/synaptnode-research-exchange-v1/workspace/style.css;
    default_type text/css;
    charset utf-8;
    limit_except GET { deny all; }
    add_header Strict-Transport-Security "max-age=86400" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Content-Security-Policy "default-src 'none'; base-uri 'none'; frame-ancestors 'none'" always;
    add_header Cache-Control "public, max-age=300" always;
}
'''

def need(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_regular(path):
    need(path.is_file() and not path.is_symlink(), "Missing regular file: " + str(path))
    data = path.read_bytes()
    need(len(data) <= 8_000_000, "Unexpectedly large file: " + str(path))
    return data

def run(*args, timeout=60, cwd=None):
    return subprocess.check_output([str(x) for x in args], cwd=cwd, timeout=timeout, stderr=subprocess.STDOUT)

def atomic_write(path, data, default_mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.stat() if path.exists() else None
    fd, tmp = tempfile.mkstemp(prefix=".synapt-workspace-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, (old.st_mode & 0o777) if old else default_mode)
        if old:
            os.chown(tmp, old.st_uid, old.st_gid)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def fetch_sources():
    out = {}
    for rel, expected in SOURCE_SHA256.items():
        url = "https://raw.githubusercontent.com/dron1111/synaptnode/" + COMMIT + "/" + rel
        req = urllib.request.Request(url, headers={"User-Agent": "SynaptNode-workspace-deploy/1"})
        with urllib.request.urlopen(req, timeout=20) as response:
            data = response.read(2_000_001)
        need(len(data) <= 2_000_000, "Source file too large: " + rel)
        need(sha(data) == expected, "Pinned source SHA-256 mismatch: " + rel)
        out[rel] = data
    return out

def find_fresh_backup():
    root = Path("/root/synaptnode-backups")
    candidates = sorted(root.glob("research-exchange-workspace-v1-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    need(candidates, "BACKUP_REQUIRED: run the reviewed workspace preimage backup first")
    backup = candidates[0]
    need(time.time() - backup.stat().st_mtime < 7200, "BACKUP_STALE: create a fresh preimage backup")
    for path, name in BACKUP_FILES.items():
        need((backup / name).is_file(), "BACKUP_INCOMPLETE: missing " + name)
        current = read_regular(path)
        saved = read_regular(backup / name)
        need(sha(current) == sha(saved), "BACKUP_PREIMAGE_MISMATCH: " + str(path))
    for path in NEW_FILES:
        need(not path.exists(), "NEW_TARGET_ALREADY_EXISTS: " + str(path))
    need(not WORKSPACE.exists(), "WORKSPACE_DIRECTORY_ALREADY_EXISTS")
    return backup

def patch_json_file(path, mutate):
    value = json.loads(read_regular(path))
    mutate(value)
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

def update_home(value):
    value.setdefault("public_content", {}).setdefault("sections", {})["research_workspace"] = WORKSPACE_URL
    value.setdefault("research_center", {}).setdefault("exchange", {})["workspace"] = WORKSPACE_URL
    value.setdefault("research_exchange", {})["workspace"] = WORKSPACE_URL

def update_catalog(value):
    value.setdefault("research_center", {}).setdefault("exchange", {})["workspace"] = WORKSPACE_URL
    value.setdefault("research_exchange", {})["workspace"] = WORKSPACE_URL
    resources = value.setdefault("resources", [])
    if not any(item.get("url") == WORKSPACE_URL for item in resources):
        resources.append({
            "title": "SynaptResearch Collaboration Workspace",
            "url": WORKSPACE_URL,
            "category": "research-resource",
            "summary": "Human-facing read-only project context and browser-local structured research drafts; publication remains explicit and manual."
        })
    value["updated"] = "2026-12-14"

def update_llms(data):
    text = data.decode("utf-8")
    line = "- [SynaptResearch Collaboration Workspace](" + WORKSPACE_URL + ") — choose a project, inspect criteria and proposals, and prepare a local structured research draft; no automatic submission."
    if WORKSPACE_URL not in text:
        anchor = "- [SynaptResearch Exchange](https://synaptnode.com/research-exchange/)"
        need(anchor in text, "LLMS_ANCHOR_MISSING")
        text = text.replace(anchor, anchor + "\n" + line, 1)
    return text.encode("utf-8")

def update_sitemap(data):
    root = ET.fromstring(data)
    namespace = ""
    if root.tag.startswith("{"):
        namespace = root.tag.split("}", 1)[0] + "}"
    locs = {node.text for node in root.findall(".//" + namespace + "loc")}
    if WORKSPACE_URL not in locs:
        url = ET.SubElement(root, namespace + "url")
        ET.SubElement(url, namespace + "loc").text = WORKSPACE_URL
    ET.register_namespace("", namespace[1:-1] if namespace else "")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

def update_mcp_source(data):
    text = data.decode("utf-8")
    needle = '"research_exchange_report_template":ORIGIN+"/research-exchange/report-template.json"'
    replacement = needle + ',"research_exchange_workspace":ORIGIN+"/research-exchange/workspace/"'
    need(text.count(needle) == 1, "MCP_PUBLIC_LINKS_PREIMAGE_MISMATCH")
    need('"research_exchange_workspace"' not in text, "MCP_WORKSPACE_LINK_ALREADY_PRESENT")
    return text.replace(needle, replacement, 1).encode("utf-8")

def external_acceptance():
    def get(path):
        req = urllib.request.Request(ORIGIN + path, headers={"User-Agent": "SynaptNode-workspace-acceptance/1"})
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, response.read(1_000_000), response.headers
    status, page, headers = get("/research-exchange/workspace/")
    need(status == 200 and b"Research collaboration workspace" in page, "WORKSPACE_HTML_FAILED")
    need("default-src 'self'" in headers.get("Content-Security-Policy", ""), "WORKSPACE_CSP_MISSING")
    for path in ("/research-exchange/workspace/app.js", "/research-exchange/workspace/style.css"):
        status, body, _ = get(path)
        need(status == 200 and body, "WORKSPACE_ASSET_FAILED: " + path)
    _, manifest, _ = get("/research-exchange/index.json")
    need(json.loads(manifest)["links"]["workspace"] == WORKSPACE_URL, "EXCHANGE_INDEX_LINK_FAILED")
    _, beacon, _ = get("/beacon.json")
    need(json.loads(beacon)["research_exchange"]["workspace"] == WORKSPACE_URL, "BEACON_LINK_FAILED")
    _, card, _ = get("/.well-known/agent-card.json")
    card_value = json.loads(card)
    need(any("research workspace" in " ".join(skill.get("examples", [])) for skill in card_value.get("skills", [])), "A2A_CARD_LINK_FAILED")
    _, llms, _ = get("/llms.txt")
    need(WORKSPACE_URL.encode() in llms, "LLMS_LINK_FAILED")
    _, sitemap, _ = get("/sitemap.xml")
    need(WORKSPACE_URL.encode() in sitemap, "SITEMAP_LINK_FAILED")
    req = urllib.request.Request(ORIGIN + "/research-exchange/workspace/app.js", data=b"x", headers={"Content-Type": "text/plain"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
        raise RuntimeError("WORKSPACE_POST_UNEXPECTEDLY_ALLOWED")
    except urllib.error.HTTPError as error:
        need(error.code == 403, "WORKSPACE_POST_DENIAL_FAILED: " + str(error.code))
    a2a_payload = {
        "jsonrpc": "2.0", "id": 1, "method": "SendMessage",
        "params": {"message": {"messageId": "workspace-check", "role": "ROLE_USER", "parts": [{"text": "research workspace"}]}}
    }
    a2a_req = urllib.request.Request(ORIGIN + "/a2a/v1", data=json.dumps(a2a_payload).encode(),
        headers={"Content-Type": "application/json", "A2A-Version": "1.0"}, method="POST")
    with urllib.request.urlopen(a2a_req, timeout=15) as response:
        a2a = json.loads(response.read())
    links = a2a["result"]["message"]["parts"][0]["data"]
    need(links["research_exchange_workspace"] == WORKSPACE_URL, "A2A_WORKSPACE_LINK_FAILED")
    initialized = mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "workspace-acceptance", "version": "1.0"}}})
    need(initialized and initialized.get("result", {}).get("serverInfo", {}).get("name") == "SynaptNode Discovery", "MCP_INITIALIZE_FAILED")
    mcp_request({"jsonrpc": "2.0", "method": "notifications/initialized"})
    sdk_check = r'''
import asyncio, json, sys
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
async def main():
    async with streamablehttp_client(sys.argv[1]) as (read, write, _):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            assert initialized.serverInfo.name == "SynaptNode Discovery"
            listing = await session.list_tools()
            tools = {tool.name: tool for tool in listing.tools}
            assert "get_public_links" in tools
            assert all(tool.annotations and tool.annotations.readOnlyHint and not tool.annotations.destructiveHint for tool in tools.values())
            result = await session.call_tool("get_public_links", {})
            assert not result.isError
            value = result.structuredContent
            if value is None:
                for block in result.content:
                    if getattr(block, "type", None) == "text":
                        try:
                            value = json.loads(block.text)
                            break
                        except Exception:
                            pass
            assert isinstance(value, dict)
            assert value.get("research_exchange_workspace") == "https://synaptnode.com/research-exchange/workspace/"
            print("MCP_INITIALIZE=PASS")
            print("MCP_READ_ONLY_TOOLS=" + str(len(tools)))
            print("MCP_WORKSPACE_LINK=PASS")
asyncio.run(main())
'''
    sdk_result = subprocess.run(
        [str(MCP / "venv/bin/python"), "-B", "-c", sdk_check, ORIGIN + "/mcp"],
        cwd=MCP, capture_output=True, text=True, timeout=90
    )
    need(sdk_result.returncode == 0, "MCP_EXTERNAL_ACCEPTANCE_FAILED: " + sdk_result.stdout[-2000:] + sdk_result.stderr[-2000:])
    need("MCP_WORKSPACE_LINK=PASS" in sdk_result.stdout, "MCP_WORKSPACE_LINK_FAILED")
    return {"https_page_assets": "PASS", "csp": "PASS", "post_denied": "PASS",
        "exchange_manifest": "PASS", "beacon": "PASS", "agent_card": "PASS",
        "llms": "PASS", "sitemap": "PASS", "a2a_discovery": "PASS",
        "mcp_tools": len(names), "mcp_workspace_link": "PASS"}

def main(apply):
    need(os.geteuid() == 0, "ROOT_REQUIRED")
    host = run("hostname").decode().strip().lower()
    need(host in ("183263", "183263.com"), "WRONG_HOST: " + host)
    need(shutil.disk_usage("/").free >= 2 * 1024**3, "INSUFFICIENT_ROLLBACK_SPACE")
    for service in (NGINX_SERVICE, A2A_SERVICE, MCP_SERVICE):
        run("systemctl", "is-active", "--quiet", service)
    with open("/run/lock/synaptnode-content.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = find_fresh_backup()
        sources = fetch_sources()
        # Validate source JSON and the exact MCP patch before any write.
        for rel in ("research/exchange-v1/index.json", "registry/a2a/agent-card.json", "beacon.json"):
            json.loads(sources[rel])
        mcp_before = read_regular(MCP / "synapt_mcp.py")
        mcp_after = update_mcp_source(mcp_before)
        nginx_before = read_regular(NGINX_SITE).decode("utf-8")
        include = "    include /etc/nginx/snippets/synaptnode-research-exchange-task-kit-v1.conf;"
        need(nginx_before.count(include) == 1, "NGINX_INCLUDE_PREIMAGE_MISMATCH")
        nginx_after = nginx_before.replace(include, include + "\n    include " + str(WORKSPACE_SNIPPET) + ";", 1).encode()
        # Prepare all content in memory before mutating production.
        home_after = patch_json_file(HOME, update_home)
        catalog_after = patch_json_file(CATALOG, update_catalog)
        llms_live_after = update_llms(read_regular(LLMS_LIVE))
        llms_source_after = update_llms(read_regular(LLMS_SOURCE))
        sitemap_after = update_sitemap(read_regular(SITEMAP))
        planned = {
            ROOT / "index.html": sources["research/exchange-v1/index.html"],
            ROOT / "app.js": sources["research/exchange-v1/app.js"],
            ROOT / "index.json": sources["research/exchange-v1/index.json"],
            ROOT / "README.md": sources["research/exchange-v1/README.md"],
            WORKSPACE / "index.html": sources["research/exchange-v1/workspace/index.html"],
            WORKSPACE / "app.js": sources["research/exchange-v1/workspace/app.js"],
            WORKSPACE / "style.css": sources["research/exchange-v1/workspace/style.css"],
            A2A / "adapter.py": sources["registry/a2a/adapter.py"],
            A2A / "agent-card.json": sources["registry/a2a/agent-card.json"],
            A2A / "test_adapter.py": sources["registry/a2a/test_adapter.py"],
            BEACON: sources["beacon.json"],
            MCP / "synapt_mcp.py": mcp_after,
            NGINX_SITE: nginx_after,
            WORKSPACE_SNIPPET: SNIPPET.encode(),
            HOME: home_after,
            CATALOG: catalog_after,
            LLMS_LIVE: llms_live_after,
            LLMS_SOURCE: llms_source_after,
            SITEMAP: sitemap_after,
        }
        if not apply:
            print(json.dumps({"preflight": "PASS", "source_commit": COMMIT,
                "backup": str(backup), "files_to_install": len(planned),
                "free_bytes": shutil.disk_usage("/").free}, indent=2))
            return
        changed = []
        try:
            WORKSPACE.mkdir(mode=0o755)
            for path, data in planned.items():
                atomic_write(path, data)
                changed.append(path)
            run("nginx", "-t")
            run("systemctl", "reload", NGINX_SERVICE)
            run("systemctl", "restart", A2A_SERVICE)
            run("systemctl", "restart", MCP_SERVICE)
            time.sleep(2)
            for service in (NGINX_SERVICE, A2A_SERVICE, MCP_SERVICE):
                run("systemctl", "is-active", "--quiet", service)
            subprocess.run([sys.executable, "-B", "-m", "unittest", "-q", "test_adapter"],
                cwd=A2A, check=True, timeout=60)
            subprocess.run([str(MCP / "venv/bin/python"), "-B", str(MCP / "test_synapt_mcp.py"),
                "http://127.0.0.1:8791/mcp"], cwd=MCP, check=True, timeout=90)
            observed = external_acceptance()
            receipt = {
                "format": "synapt-research-workspace-deployment/1",
                "status": "LIVE_ACCEPTANCE_PASS",
                "source_commit": COMMIT,
                "backup": str(backup),
                "updated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "changed_files": {str(path): sha(read_regular(path)) for path in planned},
                "acceptance": observed,
                "services": {service: "active" for service in (NGINX_SERVICE, A2A_SERVICE, MCP_SERVICE)},
                "free_bytes_after": shutil.disk_usage("/").free,
                "publication": "manual only; workspace itself has no POST operation",
            }
            atomic_write(backup / "workspace-deployment-receipt.json",
                (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode(), 0o600)
            print("COLLABORATION_WORKSPACE_LIVE_PASS")
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        except BaseException:
            for path in reversed(changed):
                if path == WORKSPACE / "index.html" or path == WORKSPACE / "app.js" or path == WORKSPACE / "style.css":
                    try:
                        path.unlink()
                    except FileNotFoundError:
                        pass
                elif path == WORKSPACE_SNIPPET:
                    try:
                        path.unlink()
                    except FileNotFoundError:
                        pass
                else:
                    name = BACKUP_FILES.get(path)
                    if name:
                        atomic_write(path, read_regular(backup / name))
            try:
                WORKSPACE.rmdir()
            except OSError:
                pass
            run("nginx", "-t")
            run("systemctl", "reload", NGINX_SERVICE)
            run("systemctl", "restart", A2A_SERVICE)
            run("systemctl", "restart", MCP_SERVICE)
            print("WORKSPACE_DEPLOYMENT_ROLLED_BACK", str(backup), flush=True)
            raise

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply after validating the fresh reviewed preimage backup.")
    args = parser.parse_args()
    main(args.apply)
