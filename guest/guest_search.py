"""Candidate guest search over explicitly published first-party metadata.

No networking, database access, identities, or side effects.
Not a deployed HTTP API.
"""
from pathlib import Path
import json
import re
from urllib.parse import urlsplit

CATALOG = Path(__file__).with_name("guest-access.json")
MAX_QUERY_LENGTH = 160
MAX_RESULTS = 10

def search(query, limit=8):
    if not isinstance(query, str) or not query.strip() or len(query)>MAX_QUERY_LENGTH:
        raise ValueError("A nonempty query of at most 160 characters is required.")
    if type(limit) is not int or not 1<=limit<=MAX_RESULTS:
        raise ValueError("Limit must be an integer from 1 to 10.")
    terms = set(re.findall(r"\w+", query.casefold()))
    if not terms:
        return []
    with CATALOG.open(encoding="utf-8") as f:
        doc = json.load(f)
    rows = doc["public_discovery"]["resources"]
    scored = []
    for row in rows:
        u = urlsplit(row["url"])
        if u.scheme != "https" or u.netloc != "synaptnode.com" or u.query or u.fragment:
            raise ValueError("Only first-party public resource URLs are allowed.")
        if u.path.startswith("/api/"):
            raise ValueError("Protected API resources are not guest catalog entries.")
        allowed = {k: row[k] for k in ("title", "url", "category", "summary")}
        words = set(re.findall(r"\w+", " ".join(allowed.values()).casefold()))
        score = len(terms & words)
        if score:
            scored.append((score, allowed["url"], allowed))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [item[2] for item in scored[:limit]]
