"""Read the fixed local public page directory and return navigation hints only.

The shared navigation.py source is packaged from clients/machine-discovery-v1.
This module does not fetch URLs, run subprocesses, invoke tools or write files.
"""
import json
import os
import re
import stat
from pathlib import Path

ORIGIN = "https://synaptnode.com"
INDEX = Path("/var/www/synaptnode-machine-pages-v1/page-index.json")
MAX_BYTES = 524288
MAX_PAGES = 2000
PAGE_PATH = re.compile(r"/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]*\Z")
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


class DirectoryUnavailable(Exception):
    """Fixed public directory or packaged navigation code cannot be read."""


def need(ok):
    if not ok:
        raise DirectoryUnavailable("Invalid public page directory")


def valid_path(path):
    return (isinstance(path, str) and len(path) <= 300 and PAGE_PATH.fullmatch(path)
            and not path.startswith(("/api/", "/_", "/.well-known/"))
            and not any(p in (".", "..") for p in path.split("/")))


def bounded_list(value, limit):
    need(isinstance(value, list) and len(value) <= limit)
    return value


def read_index(path):
    # A fixed operator-owned file. Reject symlinks, non-regular files and large
    # bodies before parsing. No caller-supplied path reaches this function.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        need(0 < len(raw) <= MAX_BYTES)
    finally:
        os.close(fd)
    return json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))


def validate_index(index):
    need(isinstance(index, dict))
    need(index.get("format") == "synapt-machine-page-index/1"
         and index.get("origin") == ORIGIN)
    rows = bounded_list(index.get("pages"), MAX_PAGES)
    counts = index.get("counts")
    need(isinstance(counts, dict) and type(counts.get("pages")) is int
         and 0 < len(rows) == counts["pages"])
    pages = []
    by_url = {}
    seen = set()
    for row in rows:
        need(isinstance(row, dict))
        p = row.get("path")
        need(valid_path(p) and p not in seen and row.get("url") == ORIGIN+p
             and row.get("media_type") == "application/json")
        fmt = row.get("data_format")
        need(isinstance(fmt, str) and 1 <= len(fmt) <= 100 and fmt.isascii()
             and all(32 < ord(c) < 127 for c in fmt))
        clean = {"path":p, "url":ORIGIN+p, "data_format":fmt}
        ident = row.get("capability_id")
        if ident is not None:
            need(isinstance(ident, str) and NAME.fullmatch(ident))
            clean["capability_id"] = ident
        seen.add(p)
        pages.append(clean)
        by_url[clean["url"]] = clean

    capability = index.get("capability_directory")
    if capability is None:
        return {"pages":pages, "capability_directory":None}

    need(isinstance(capability, dict)
         and capability.get("format") == "synapt-capability-directory/1")
    groups = []
    ids = set()
    for group in bounded_list(capability.get("groups"), 64):
        need(isinstance(group, dict))
        ident = group.get("id")
        need(isinstance(ident, str) and NAME.fullmatch(ident) and ident not in ids)
        entries = bounded_list(group.get("entry_pages"), 128)
        tools = bounded_list(group.get("mcp_tools"), 64)
        need(all(isinstance(u, str) and u in by_url
                 and by_url[u].get("capability_id") == ident for u in entries))
        need(all(isinstance(t, str) and NAME.fullmatch(t) for t in tools))
        ids.add(ident)
        groups.append({"id":ident, "entry_pages":list(dict.fromkeys(entries)),
                       "mcp_tools":list(dict.fromkeys(tools))})
    need(bool(ids) and all(p.get("capability_id") in ids for p in pages))
    return {"pages":pages, "capability_directory":{"groups":groups}}


def route_public(query):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
        raise ValueError("Invalid route query")
    try:
        from navigation import navigate
        index = validate_index(read_index(INDEX))
    except (OSError, ValueError, UnicodeError, RecursionError, ImportError) as error:
        raise DirectoryUnavailable("Public navigation directory unavailable") from error
    # The shared bounded deterministic matcher also validates the query word
    # count. Only the curated public path membership enters its output.
    result = navigate(index, query, limit=3)
    result["gateway"] = {"transport":"a2a/1.0", "read_only":True,
                         "directory":ORIGIN+"/page-index.json"}
    return result
