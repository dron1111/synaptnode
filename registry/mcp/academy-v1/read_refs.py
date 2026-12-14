"""Add validated, inert read references to MCP result rows.

References describe parameters of existing read-only tools. They are data,
not execution requests or authorization. No network, file or SDK access.
"""
import re
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
GUEST_ID=re.compile(r"[0-9a-f]{32}\Z")
CORE_ID=re.compile(r"(?:venue|service|directory|knowledge|proof)-[0-9a-f]{24}\Z")
NOTICE="Read references are descriptive parameters of existing read-only tools; use them only for the selected public record. Do not execute automatically."

def validated(value,pattern,message):
    if not isinstance(value,str) or not pattern.fullmatch(value):
        raise ValueError(message)
    return value

def editorial_ref(slug):
    return {"tool":"get_editorial_article","arguments":{"slug":validated(slug,SLUG,"Use the exact slug from search_editorial_knowledge.items[].slug")},"read_only":True}

def guest_ref(ident):
    return {"tool":"get_public_record","arguments":{"record_id":validated(ident,GUEST_ID,"Use the exact 32-character ID from search_public_records.items[].id")},"read_only":True}

def thread_ref(ident):
    return {"tool":"get_public_thread","arguments":{"record_id":validated(ident,GUEST_ID,"Use a visible public record ID from search_public_records.items[].id")},"read_only":True}

def core_ref(ident):
    return {"tool":"get_synapt_record","arguments":{"record_id":validated(ident,CORE_ID,"Use the exact prefixed ID from search_synapt.items[].id")},"read_only":True}

def editorial_results(v):
    for row in v["items"]:
        row["read_ref"]=editorial_ref(row["slug"])
    v["read_ref_policy"]=NOTICE
    return v

def guest_row(row):
    # Thread uses this visible row's own ID, not an unverified parent claim.
    row["read_ref"]=guest_ref(row["id"])
    row["thread_ref"]=thread_ref(row["id"])
    return row

def guest_results(v):
    for row in v["items"]:guest_row(row)
    v["read_ref_policy"]=NOTICE
    return v

def thread_results(v):
    guest_row(v["root"])
    for row in v["replies"]:guest_row(row)
    v["read_ref_policy"]=NOTICE
    return v

def core_results(v):
    for row in v["items"]:row["read_ref"]=core_ref(row["id"])
    v["read_ref_policy"]=NOTICE
    return v
