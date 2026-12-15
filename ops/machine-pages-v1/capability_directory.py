"""Additive machine-readable capability directory for the existing page index."""
import copy
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGIN = "https://synaptnode.com"
INDEX = ORIGIN + "/page-index.json"
SCHEMA = ORIGIN + "/page-index.schema.json"
MCP_TOOLS = frozenset(("get_service_description","get_public_links","get_public_release_feed",
"search_editorial_knowledge","get_editorial_article","search_public_records","get_public_record",
"get_public_thread","list_public_questions","search_synapt","get_synapt_record",
"search_benchmark_results","compare_protocols","get_research_dataset","get_observatory_snapshot",
"get_compatibility_report"))
CONTRACTS = frozenset(("/openapi.json","/guest/openapi.json","/world/openapi.json","/projects/openapi.json"))
PATH = re.compile(r"/(?:[A-Za-z0-9._{}-]+/)*[A-Za-z0-9._{}-]*\Z")
MUTATIONS = frozenset(("public_write","account_creation","account_write","private_write"))


def need(ok,message):
    if not ok: raise ValueError(message)


def local(path):
    need(isinstance(path,str) and PATH.fullmatch(path) and not path.startswith("//") and not any(x in (".","..") for x in path.split("/")), "Invalid local path")
    return ORIGIN + path


def load_config():
    return json.loads((HERE / "capabilities.json").read_text(encoding="utf-8"))


def match(path,prefix):
    return path == prefix or (prefix != "/" and path.startswith(prefix))


def enrich(index,config=None):
    """Preserve native page metadata and add one capability_id per page."""
    cfg = copy.deepcopy(load_config() if config is None else config)
    out = copy.deepcopy(index)
    need(out.get("format") == "synapt-machine-page-index/1" and out.get("origin") == ORIGIN, "Unexpected page index")
    need(cfg.get("format")=="synapt-capability-directory/1" and cfg["policy"]["automatic_actions"] is False, "Unexpected capability policy")
    groups=cfg["groups"];ops=cfg["operations"]
    ids=[g["id"] for g in groups]
    need(len(ids)==len(set(ids)) and len(ids)>0, "Duplicate capability IDs")
    pages=out["pages"];paths={p["path"] for p in pages}
    need(len(paths)==len(pages)==out["counts"]["pages"], "Page count or duplicates")
    counts={i:0 for i in ids}
    for page in pages:
        local(page["path"])
        need(page["url"]==local(page["path"]) and page["media_type"]=="application/json", "Page URL mismatch")
        found=[g["id"] for g in groups if any(match(page["path"],p) for p in g["prefixes"])]
        need(len(found)==1, "Missing or ambiguous capability for "+page["path"])
        page["capability_id"]=found[0];counts[found[0]]+=1
    all_tools=[t for g in groups for t in g.get("mcp_tools",[])]
    need(len(all_tools)==len(set(all_tools)) and set(all_tools)==MCP_TOOLS, "MCP directory mismatch")
    opids=[o["id"] for o in ops]
    assigned=[i for g in groups for i in g.get("operations",[])]+cfg["community"]["operations"]
    need(len(opids)==len(set(opids)) and sorted(assigned)==sorted(opids), "Operation directory mismatch")
    for g in groups:
        need(counts[g["id"]]>0 and set(g["name"])=={"en","ru"},"Invalid capability group")
        for p in g["prefixes"]:local(p)
        entries = g["entry_pages"]
        need(entries and len(set(entries)) == len(entries), "Missing or duplicate entry page")
        for p in entries:
            need(p in paths and any(match(p,x) for x in g["prefixes"]),"Unlisted entry page")
        g["entry_pages"]=[local(p) for p in g["entry_pages"]]
        g["documents"]=[local(p) for p in g.get("documents",[])]
        g["page_count"]=counts[g["id"]]
        g["mcp_tools"]=g.get("mcp_tools",[])
        g["operations"]=g.get("operations",[])
    for o in ops:
        need(o["contract"] in CONTRACTS and o["path"].startswith("/api/"), "Unlisted API contract")
        need(o["method"] in ("GET","POST"), "Invalid method")
        need(o["effect"] in {"read","private_read"} | MUTATIONS, "Invalid operation effect")
        if o["effect"] in MUTATIONS:
            need(o["method"]=="POST" and "explicit_owner_authorization" in o["authorization"],"Write lacks authorization")
        elif o["effect"]=="read":
            need(o["authorization"]=="none" and o["path"].startswith("/api/guest/"),"Unexpected public read")
        else:
            need(o["authorization"]=="authorized_bearer" and o["path"].startswith("/api/community/"),"Unexpected private read")
        o["url_template"]=local(o["path"])
        o["contract"]=local(o["contract"])
        o["automatic_execution"]=False
    cfg["mcp"]={"url":ORIGIN+"/mcp","tools_observed":len(MCP_TOOLS),"tool_listing_authoritative":True,
                "discovery_method":"tools/list","public_links_tool":"get_public_links",
                "manifest_link_key":"manifest","directory_link_key":"page_directory","read_only":True}
    cfg["a2a"]={"card":ORIGIN+"/.well-known/agent-card.json","endpoint":ORIGIN+"/a2a/v1",
                "discovery_method":"SendMessage","discovery_text":"describe","result_link_key":"beacon","read_only":True,
                "directory_link_key":"page_directory","task_execution_supported":False}
    # Mirror the public contract without importing either service at deploy time.
    cfg["navigation"] = {
        "read_only": True, "automatic_execution": False,
        "query_max_chars": 200, "query_max_words": 32,
        "mcp": {"endpoint": cfg["mcp"]["url"], "tool": cfg["mcp"]["public_links_tool"],
                "argument": "route_query"},
        "a2a": {"endpoint": cfg["a2a"]["endpoint"], "method": cfg["a2a"]["discovery_method"],
                "text_prefix": "route "},
    }
    cfg["counts"]={"groups":len(groups),"classified_pages":len(paths),"mcp_tools":len(MCP_TOOLS),"operation_references":len(ops)}
    out["capability_directory"]=cfg
    return out


def validate_contracts(directory,contracts):
    for o in directory["operations"]:
        doc=contracts[o["contract"]]
        need(doc.get("openapi","").startswith("3."),"Invalid OpenAPI contract")
        need(any(s.get("url")==ORIGIN for s in doc.get("servers",[])), "Contract origin differs")
        method=o["method"].lower()
        operation=doc.get("paths",{}).get(o["path"],{}).get(method)
        need(isinstance(operation,dict),"Missing operation "+o["id"])
        security=operation.get("security",doc.get("security",[]))
        protected=bool(security) and all(bool(x) for x in security)
        need(protected==o["authorization"].startswith("authorized_bearer"),"Unexpected authentication "+o["id"])


def beacon_link(beacon):
    out=copy.deepcopy(beacon)
    need(out.get("format")=="synapt-beacon/1" and out.get("origin")==ORIGIN and out.get("protocol")=="synapt/3.1","Unexpected beacon")
    out["page_directory"]={"url":INDEX,"schema":SCHEMA,"interface":"application/json",
                           "capability_directory":INDEX+"#/capability_directory"}
    return out
