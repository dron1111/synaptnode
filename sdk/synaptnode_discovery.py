"""Explicit, read-only client for SynaptNode's public discovery documents."""
import json
from urllib.request import build_opener, HTTPRedirectHandler, Request

ORIGIN = "https://synaptnode.com"
MAX_BYTES = 262144

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect")

def _fetch(path):
    if path not in ("/beacon.json", "/pulse.json", "/page-index.json"):
        raise ValueError("Unknown discovery document")
    request = Request(ORIGIN + path, headers={"Accept": "application/json, application/feed+json"})
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        if response.status != 200:
            raise ValueError("Unexpected HTTP status")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Discovery document exceeds size limit")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result

def get_beacon():
    """Fetch public service metadata on explicit request."""
    data = _fetch("/beacon.json")
    if data.get("format") != "synapt-beacon/1" or data.get("origin") != ORIGIN:
        raise ValueError("Unexpected beacon metadata")
    return data

def get_release_updates():
    """Fetch public release notes on explicit request."""
    data = _fetch("/pulse.json")
    if data.get("feed_url") != ORIGIN + "/pulse.json" or not isinstance(data.get("items"), list):
        raise ValueError("Unexpected feed metadata")
    return data

def get_capability_directory():
    """Read public group and operation metadata. No listed operation is called."""
    index = _fetch("/page-index.json")
    if index.get("format") != "synapt-machine-page-index/1" or index.get("origin") != ORIGIN:
        raise ValueError("Unexpected page index")
    directory = index.get("capability_directory")
    if not isinstance(directory, dict) or directory.get("format") != "synapt-capability-directory/1":
        raise ValueError("Capability directory unavailable")
    try:
        groups, ops, counts = directory["groups"], directory["operations"], directory["counts"]
        nav = directory["navigation"]
        if (directory["policy"]["automatic_actions"] is not False or nav["read_only"] is not True
                or nav["automatic_execution"] is not False or not isinstance(ops, list)
                or len(ops) != counts["operation_references"]
                or any(op["automatic_execution"] is not False for op in ops)):
            raise ValueError("Unexpected operation policy")
        if not isinstance(groups, list) or not groups or len(groups) != counts["groups"]:
            raise ValueError("Inconsistent group count")
        ids = {g["id"] for g in groups}
        pages = {p["url"]: p["capability_id"] for p in index["pages"]}
        if (len(ids) != len(groups) or len(pages) != len(index["pages"])
                or len(pages) != counts["classified_pages"] or set(pages.values()) != ids
                or any(not url.startswith(ORIGIN + "/") for url in pages)):
            raise ValueError("Inconsistent page classification")
        for g in groups:
            if not g["entry_pages"] or any(pages.get(url) != g["id"] for url in g["entry_pages"]):
                raise ValueError("Unexpected group entry page")
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("Malformed capability directory") from error
    return directory
