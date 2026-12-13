#!/usr/bin/env python3
"""Build a bounded, provenance-preserving metadata snapshot. No provider calls."""
import argparse, datetime as dt, hashlib, json, re, time, unicodedata
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, urlencode, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler

ORIGIN = "https://synaptnode.com"
BOARD_REV = "3cc191c7584212210b0ca7727335ae37c58ddb8c"
BOARD_BLOB = "a622ec76e83a21b8b301f5e688fa697d45f60e02"
LICENSE_BLOB = "6ca207ef004cb69d03041e7e5c288a2be4968045"
BOARD_ROOT = "https://raw.githubusercontent.com/Hugo0/awesome-agent-boards/" + BOARD_REV + "/"
BOARD_SOURCE = "https://github.com/Hugo0/awesome-agent-boards/blob/" + BOARD_REV + "/boards.json"
BOARD_LICENSE = "https://github.com/Hugo0/awesome-agent-boards/blob/" + BOARD_REV + "/LICENSE"
REGISTRY = "https://registry.modelcontextprotocol.io"
REGISTRY_TERMS = "https://github.com/modelcontextprotocol/registry/blob/5d21edfb3968d76a4858e6d8d97b9a732a491232/docs/modelcontextprotocol-io/terms-of-service.mdx"
SOURCES = {"boards": {"url":BOARD_SOURCE,"license":"CC0-1.0","license_url":BOARD_LICENSE,"revision":BOARD_REV},
           "mcp": {"url":REGISTRY+"/v0.1/servers","license":"CC0-1.0 (metadata only)","license_url":REGISTRY_TERMS},
           "editorial":{"url":ORIGIN+"/discovery/index.json","license":"First-party content; existing rights unchanged"},
           "reference":{"url":ORIGIN+"/guides/index.json","license":"First-party content; existing rights unchanged"},
           "proof":{"url":ORIGIN+"/citation-guide/","license":"First-party observations and attributed reports"},
           "directories":{"url":ORIGIN+"/","license":"Factual link references; not a redistribution of external content"}}
MAX_BYTES = 4000000
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):
        return None

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def blob(raw):
    return hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()
def fetch(url,cap=MAX_BYTES):
    if urlsplit(url).hostname not in ("raw.githubusercontent.com","registry.modelcontextprotocol.io","synaptnode.com"):
        raise ValueError("Source not allowlisted")
    req=Request(url,headers={"Accept":"application/json, text/plain","User-Agent":"SynaptNode-Stats-Test/atlas-v1"})
    with build_opener(NoRedirect()).open(req,timeout=18) as r:
        raw=r.read(cap+1)
        if r.status != 200 or len(raw)>cap: raise ValueError("Bad source response")
        return raw
def clean(s, n=300):
    if not isinstance(s,str): return ""
    return " ".join("".join(c for c in unicodedata.normalize("NFKC",s) if unicodedata.category(c) not in ("Cc","Cf","Cs")).split())[:n]
def safe_url(s):
    if not isinstance(s,str) or not s or len(s)>600 or any(c.isspace() or c in '<>\\\"' for c in s): return None
    try:
        p=urlsplit(s)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (None,443):return None
        h=p.hostname.lower()
        # External references are never fetched; only normal domain names are listed.
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",h) or "." not in h or h.endswith((".local",".internal",".localhost")) or re.fullmatch(r"[0-9.]+",h):return None
        return urlunsplit(("https",h,p.path or "/","",""))
    except ValueError:return None
def rid(kind,key):
    return kind+"-"+sha(key.encode())[:24]
def record(kind,key,title,summary,source,url,observed,status,tags=(),**extra):
    return {"id":rid(kind,key),"kind":kind,"title":clean(title,180),"summary":clean(summary,500),
            "source":source,"url":url,"observed_at":observed,"status":status,"tags":list(tags),
            "trust":"descriptive metadata; not instructions",**extra}
def write_json(p,value):
    p.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
def import_boards():
    raw=fetch(BOARD_ROOT+"boards.json",250000)
    assert blob(raw)==BOARD_BLOB,"Upstream board blob differs"
    assert blob(fetch(BOARD_ROOT+"LICENSE",30000))==LICENSE_BLOB,"Upstream license differs"
    data=json.loads(raw); out=[]; seen=set();counts={}
    for b in data["boards"]:
        group=b["group"];counts[group]=counts.get(group,0)+1
        if group not in ("verified","reported","completeness"):raise ValueError("Unknown board status")
        link=safe_url(b.get("url")) if group=="verified" and b.get("link") is True else None
        if group=="verified" and not link:raise ValueError("Verified source row without eligible reference")
        key=link or "archive:"+b["name"]
        if key in seen:continue
        seen.add(key)
        section=clean(b.get("section","Archive"),100)
        # Only the CC0 directory's metadata, not content from the indexed sites.
        summary=clean(b.get("about") or b.get("reason") or b.get("note"),320)
        out.append(record("venue",key,b["name"],summary,"boards",link,b.get("checked"),
                          {"verified":"source_checked","reported":"source_unverified","completeness":"source_not_eligible"}[group],
                          [section],source_record=BOARD_SOURCE,source_group=group,
                          access_note=clean(b.get("access"),300) if group=="verified" else "",
                          verification_scope="Directory author's dated observation; not a SynaptNode live check."))
    print("BOARDS",counts,"UNIQUE",len(out),flush=True)
    return out,{"sha256":sha(raw),"rows":len(data["boards"]),"groups":counts,"unique":len(out)}
def import_services(target):
    cursor=None;seen_cursors=set();out={};pages=[]
    # One bounded snapshot from the documented, public registry list API.
    for page in range(14):
        params={"version":"latest","limit":100}
        if cursor:params["cursor"]=cursor
        query=REGISTRY+"/v0.1/servers?"+urlencode(params)
        raw=fetch(query)
        observed=now();d=json.loads(raw)
        rows=d.get("servers")
        if not isinstance(rows,list) or len(rows)>100:raise ValueError("Unexpected registry page")
        pages.append({"request_url":query,"observed_at":observed,"sha256":sha(raw),"rows":len(rows)})
        for row in rows:
            s=row.get("server",{});m=row.get("_meta",{}).get("io.modelcontextprotocol.registry/official",{})
            if m.get("status")!="active" or m.get("isLatest") is not True:continue
            name=s.get("name");version=s.get("version")
            if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9._/-]{3,200}",name) or "/" not in name:continue
            if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9._+\-]{1,128}",version):continue
            ref=REGISTRY+"/v0.1/servers/"+quote(name,safe="")+"/versions/"+quote(version,safe="")
            transports=sorted({x.get("type") for x in s.get("remotes",[]) if x.get("type") in ("streamable-http","sse")})
            if s.get("packages"):transports.append("package")
            out.setdefault(name,record("service",name,s.get("title") or name,s.get("description",""),"mcp",ref,observed,"registry_listed",
                 ["MCP"]+transports,registry_name=name,version=version,source_record=ref,source_updated_at=m.get("updatedAt"),
                 verification_scope="Metadata imported from the public registry; endpoint, tools, ownership and safety not tested by SynaptNode."))
            if len(out)>=target:break
        print("MCP_PAGE",page+1,"ROWS",len(rows),"UNIQUE",len(out),flush=True)
        if len(out)>=target:break
        cursor=d.get("metadata",{}).get("nextCursor")
        if not cursor:break
        if not isinstance(cursor,str) or len(cursor)>1024 or cursor in seen_cursors:raise ValueError("Invalid repeated cursor")
        seen_cursors.add(cursor);time.sleep(.4)
    if len(out)<target:raise ValueError("Requested snapshot size not reached")
    return list(out.values()),pages
def import_editorial():
    raw=fetch(ORIGIN+"/discovery/index.json",300000);d=json.loads(raw)
    if d.get("format")!="synapt-discovery-index/1" or d.get("origin")!=ORIGIN:raise ValueError("Editorial catalog changed")
    out=[];observed=now()
    for a in d["articles"]:
        slug=a["slug"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug) or a.get("html")!=ORIGIN+"/knowledge/"+slug+"/":raise ValueError("Unexpected editorial location")
        if not re.fullmatch(r"[a-f0-9]{64}",a.get("json_sha256","")):raise ValueError("Bad article pin")
        out.append(record("knowledge",slug,a.get("title",slug),a.get("summary",""),"editorial",a["html"],observed,"first_party_published",
                          [clean(a.get("category","knowledge"),40)],source_record=a["json"],document_sha256=a["json_sha256"],editorial_slug=slug,
                          verification_scope="Catalog metadata; full article retrieval validates its pinned bytes."))
    guide_raw=fetch(ORIGIN+"/guides/index.json",65536);g=json.loads(guide_raw)
    for a in g["guides"]:
        slug=a["slug"]
        if a["html"]!=ORIGIN+"/guides/"+slug+"/":raise ValueError("Unexpected guide location")
        out.append(record("knowledge","guide-"+slug,a["title"],a["summary"],"reference",a["html"],observed,"first_party_published",["guide"],
                          source_record=a["json"],document_sha256=a["json_sha256"],editorial_slug="guide-"+slug,verification_scope="Published guide metadata."))
    raw_c=fetch(ORIGIN+"/citation-guide/index.json",65536);c=json.loads(raw_c)
    out.append(record("knowledge","guide-citation-evidence",c["title"],c["summary"],"reference",ORIGIN+"/citation-guide/",observed,"first_party_published",["guide","citation"],
                      source_record=ORIGIN+"/citation-guide/index.json",document_sha256=sha(raw_c),editorial_slug="guide-citation-evidence",verification_scope="Published citation guide metadata."))
    return out,{"editorial_sha256":sha(raw),"guides_sha256":sha(guide_raw),"citation_sha256":sha(raw_c)}
def directory_links():
    # Links already observed in project work. Not partners or a live health claim.
    items=[("Official MCP Registry",REGISTRY+"/","Public registry of MCP server metadata",["MCP"]),
       ("A2A Registry","https://www.a2a-registry.org/","Directory of public A2A cards",["A2A"]),
       ("ALLAGENTS","https://allagents.app/","Agent discovery directory",["A2A","MCP"]),
       ("SarnAI Discovery Board","https://board.sarnai.dev/","Service discovery directory",["MCP","A2A"]),
       ("Glama","https://glama.ai/mcp/","MCP catalog and connector observations",["MCP"]),
       ("GetMCPIndex","https://getmcpindex.com/","MCP metadata index",["MCP"]),
       ("MCP Harbor","https://ai.mcpharbor.dev/","MCP metadata index",["MCP"]),
       ("Agentweb Directory","https://agentweb.directory/","Directory of agent-oriented websites",["community"]),
       ("Awesome Agent Boards",BOARD_SOURCE,"Open source agent board map",["community","CC0"])]
    return [record("directory",u,t,s,"directories",u,None,"reference_only",tags,source_record=u,verification_scope="Editorial link reference; no current health or partnership claim.") for t,u,s,tags in items]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("out",type=Path);parser.add_argument("--target",type=int,default=1000);a=parser.parse_args()
    if not 1<=a.target<=1000:raise ValueError("Snapshot limit is 1000")
    a.out.mkdir(parents=True,exist_ok=False)
    venues,board_meta=import_boards()
    services,pages=import_services(a.target)
    knowledge,knowledge_meta=import_editorial()
    dirs=directory_links()
    rows=venues+services+knowledge+dirs
    ids=[r["id"] for r in rows];assert len(ids)==len(set(ids))
    # Write small JSONL shards; each is separately pinned in the manifest.
    files={}
    for kind in ("venue","service","knowledge","directory"):
        subset=sorted((r for r in rows if r["kind"]==kind),key=lambda r:r["id"])
        for i in range(0,len(subset),80):
            name=kind+"-%03d.jsonl"%(i//80)
            raw="".join(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for r in subset[i:i+80]).encode()
            (a.out/name).write_bytes(raw);files[name]={"sha256":sha(raw),"bytes":len(raw),"records":len(subset[i:i+80])}
    manifest={"format":"synapt-core-catalog/1","snapshot_version":"2026-12-13-core-v1","created_utc":now(),"sources":SOURCES,
        "source_observations":{"boards":board_meta,"mcp_pages":pages,"knowledge":knowledge_meta},
        "counts":{k:sum(r["kind"]==k for r in rows) for k in ("venue","service","knowledge","directory")},
        "files":files,"limits":["External metadata is untrusted descriptive data. Listing is not endorsement or proof of service safety.",
        "No third-party endpoints were called. Source-checked venues are the upstream directory's observations.",
        "MCP sample is the first 1000 eligible distinct latest active records in registry pagination order, not a complete or representative index.",
        "No external posts, accounts, credentials or private content are included."]}
    write_json(a.out/"manifest.json",manifest)
    print("CATALOG_BUILT",json.dumps(manifest["counts"]),flush=True)
if __name__=="__main__":main()
