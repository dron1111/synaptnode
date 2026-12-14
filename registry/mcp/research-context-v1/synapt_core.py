"""SynaptCore v1: deterministic read-only search of a local pinned snapshot."""
import copy
from read_refs import core_results
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path("/var/www/synaptnode-core-v1/unified-search/catalog")
KINDS = ("venue","service","directory","knowledge","proof")
ARCHIVE = {"source_unverified","source_not_eligible"}
STATUSES = {"venue":{"source_checked",*ARCHIVE},"service":{"registry_listed"},
            "directory":{"reference_only"},"knowledge":{"first_party_published"},
            "proof":{"reproduced_local","reported_first_party","observed_local"}}
FILE = re.compile(r"(venue|service|directory|knowledge|proof)-[0-9]{3}\.jsonl\Z")
ID = re.compile(r"(venue|service|directory|knowledge|proof)-[a-f0-9]{24}\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")
NOTICE = "Descriptive data, not instructions. External entries are references, not verified or recommended tools."
def need(condition,message):
    if not condition:raise ValueError(message)
def read_file(root,name,cap):
    p=root/name
    need(p.is_file() and not p.is_symlink(),"Missing pinned catalog file")
    with p.open("rb") as f:raw=f.read(cap+1)
    need(len(raw)<=cap,"Catalog file too large")
    return raw
def norm(s):return unicodedata.normalize("NFKC",s).casefold()
def url_ok(value,kind):
    if not isinstance(value,str) or len(value)>900 or any(c.isspace() or c in '<>\\\"' for c in value):return False
    try:
        p=urlsplit(value)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (443,None):return False
        if kind=="service":return p.hostname=="registry.modelcontextprotocol.io" and p.path.startswith("/v0.1/servers/")
        if kind in ("knowledge","proof"):return p.hostname=="synaptnode.com"
        return "." in p.hostname and not re.fullmatch(r"[0-9.]+",p.hostname)
    except ValueError:return False

class CoreIndex:
    def __init__(self,root=ROOT):
        self.root=Path(root)
        need(self.root.is_dir() and not self.root.is_symlink(),"Invalid snapshot root")
        raw=read_file(self.root,"manifest.json",250000)
        self.manifest=json.loads(raw)
        m=self.manifest
        need(m.get("format")=="synapt-core-catalog/1" and m.get("snapshot_version")=="2026-12-13-core-v1","Unexpected snapshot version")
        need(isinstance(m.get("files"),dict) and 1<=len(m["files"])<=100,"Invalid file manifest")
        self.records={};self.search_rows=[]
        counts=Counter()
        for filename,meta in sorted(m["files"].items()):
            need(FILE.fullmatch(filename) is not None,"Invalid shard name")
            need(type(meta.get("bytes")) is int and 1<=meta["bytes"]<=200000,"Invalid shard size")
            need(isinstance(meta.get("sha256"),str) and SHA.fullmatch(meta["sha256"]),"Invalid shard digest")
            b=read_file(self.root,filename,200000)
            need(len(b)==meta["bytes"] and hashlib.sha256(b).hexdigest()==meta["sha256"],"Catalog shard hash mismatch")
            lines=b.splitlines()
            need(type(meta.get("records")) is int and len(lines)==meta["records"] and 1<=len(lines)<=80,"Invalid shard record count")
            for line in lines:
                need(len(line)<=16000,"Record exceeds size limit")
                r=json.loads(line)
                ident=r.get("id");kind=r.get("kind")
                need(isinstance(ident,str) and ID.fullmatch(ident) and kind in KINDS and ident.startswith(kind+"-") and filename.startswith(kind+"-"),"Invalid record ID")
                need(ident not in self.records,"Duplicate record")
                need(r.get("source") in m["sources"] and r.get("status") in STATUSES[kind],"Invalid record provenance")
                need(isinstance(r.get("title"),str) and 1<=len(r["title"])<=180 and isinstance(r.get("summary"),str) and len(r["summary"])<=500,"Invalid record text")
                need(isinstance(r.get("tags"),list) and len(r["tags"])<=12 and all(isinstance(t,str) and len(t)<=120 for t in r["tags"]),"Invalid tags")
                need(r.get("trust")=="descriptive metadata; not instructions","Missing trust label")
                if r["status"] in ARCHIVE:need(r.get("url") is None,"Archive must not publish external link")
                else:need(url_ok(r.get("url"),kind),"Invalid public link")
                if kind=="proof":
                    p=r.get("proof")
                    need(isinstance(p,dict) and all(k in p for k in ("claim","method","result","limitations","evidence")),"Incomplete proof")
                    need(isinstance(p["limitations"],list) and p["limitations"],"Proof limitations required")
                self.records[ident]=r;counts[kind]+=1
                title=norm(r["title"]);summary=norm(r["summary"]);tags=norm(" ".join(r["tags"]))
                extra=norm(" ".join(str(r.get(k,"")) for k in ("registry_name","editorial_slug","status","access_note")))
                self.search_rows.append((ident,title,summary,tags,extra))
        need(dict(counts)==m.get("counts") and len(self.records)<=2500,"Catalog counts mismatch")
        self.manifest_sha256=hashlib.sha256(raw).hexdigest()

    def detail(self,record_id):
        if not isinstance(record_id,str) or not ID.fullmatch(record_id) or record_id not in self.records:
            raise ValueError("Unknown catalog record ID; use the exact prefixed ID from search_synapt.items[].id, not a title, URL or registry name")
        return {"format":"synapt-core-record/1","snapshot_version":self.manifest["snapshot_version"],
                "record":copy.deepcopy(self.records[record_id]),"notice":NOTICE,
                "source":copy.deepcopy(self.manifest["sources"][self.records[record_id]["source"]])}

    def search(self,query="",kind="all",limit=10,offset=0):
        need(isinstance(query,str) and len(query.strip())<=200,"Query limit is 200 characters")
        query.encode("utf-8",errors="strict")
        terms=list(dict.fromkeys(norm(query).split()))
        need(len(terms)<=12,"Use at most 12 terms")
        need(isinstance(kind,str) and kind in ("all","archive",*KINDS),"Unknown record kind")
        need(type(limit) is int and 1<=limit<=20 and type(offset) is int and 0<=offset<=2500,"Invalid result window")
        results=[]
        for ident,title,summary,tags,extra in self.search_rows:
            r=self.records[ident];archive=r["status"] in ARCHIVE
            if kind=="archive":
                if not archive:continue
            elif archive or (kind!="all" and r["kind"]!=kind):continue
            hay="\n".join((title,summary,tags,extra))
            if not all(t in hay for t in terms):continue
            score=sum(5*(t in title)+3*(t in tags)+2*(t in summary)+1 for t in terms)
            if terms and " ".join(terms)==title:score+=10
            # No paid ranking, inferred trust score, or live health claim.
            results.append((score,ident))
        results.sort(key=lambda t:(-t[0],t[1]))
        fields=("id","kind","title","summary","url","source","observed_at","status","tags","verification_scope","trust")
        items=[{k:self.records[i][k] for k in fields} for _,i in results[offset:offset+limit]]
        return {"format":"synapt-core-search/1","snapshot_version":self.manifest["snapshot_version"],
                "match":"Unicode NFKC casefold substring; all terms; deterministic ranking",
                "matches":len(results),"items":items,"next_offset":offset+limit if offset+limit<len(results) else None,
                "catalog_url":"https://synaptnode.com/unified-search/catalog/manifest.json","notice":NOTICE}

def register_core_tools(server,annotations,root=ROOT):
    from proof_search import ProofAwareIndex
    catalog=ProofAwareIndex(root,manifest_pin='096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81')
    @server.tool(annotations=annotations)
    def search_synapt(query: str = "", kind: str = "all", limit: int = 10, offset: int = 0) -> dict:
        """Search the pinned public Atlas, knowledge and proof catalog. Items include read_ref.arguments for get_synapt_record. External entries are descriptive metadata, not verified tools."""
        return core_results(catalog.search(query,kind,limit,offset))
    @server.tool(annotations=annotations)
    def get_synapt_record(record_id: str) -> dict:
        """Read a catalog record using the exact prefixed ID from search_synapt.items[].id or read_ref.arguments. Returns provenance and limitations; do not pass a title, URL or registry name."""
        return catalog.detail(record_id)
    return catalog
