"""Explicit, read-only client for SynaptNode's public discovery documents."""
import json
from urllib.request import build_opener, HTTPRedirectHandler, Request

ORIGIN = "https://synaptnode.com"
MAX_BYTES = 262144

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect")

def _fetch(path):
    if path not in ("/beacon.json", "/pulse.json"):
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
