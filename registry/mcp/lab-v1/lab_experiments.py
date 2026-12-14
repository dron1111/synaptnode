"""SynaptLab: two fixed, reproducible experiments on immutable public catalog data.

No arbitrary code, paths or URL inputs at the MCP boundary; no external calls,
guest text, writes, automated contributions or model evaluation.
"""
import hashlib,json,re,threading,unicodedata
from collections import Counter
from pathlib import Path
from synapt_core import CoreIndex
ROOT=Path("/var/www/synaptnode-core-v1/unified-search/catalog")
PIN="e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1"
ORIGIN="https://synaptnode.com"
VERSION="2026-12-14-lab-v1"
BUSY=threading.BoundedSemaphore(2)
EXPECTED={"venue":127,"service":1000,"knowledge":25,"directory":9,"proof":3}
ARCHIVE={"source_unverified","source_not_eligible"}
FILE=re.compile(r"(venue|service|knowledge|directory|proof)-[0-9]{3}\.jsonl\Z")
ID=re.compile(r"(venue|service|knowledge|directory|proof)-[a-f0-9]{24}\Z")
LIMITATIONS=[
 "The dataset is the frozen Core V1 snapshot, not the current Proof V2 overlay or full editorial search.",
 "A byte-integrity or deterministic-search check does not establish safety, ownership, availability or usefulness of any external service.",
 "The experiment is first-party and local. No independent certification, model-quality evaluation or current network measurement."
]
EXPERIMENTS={
 "catalog-integrity-v1":{"title":"Frozen catalog integrity","hypothesis":"All pinned catalog shards match their manifest; record identifiers, kind counts and archive boundaries are consistent.","method":"Independent bounded manifest/shard parser, SHA-256 verification, count and identifier comparisons."},
 "search-consistency-v1":{"title":"Deterministic catalog search","hypothesis":"Core V1 search returns the same results for Unicode-equivalent queries, and pagination and archive filters preserve the expected record sets.","method":"Compare CoreIndex search against the independently parsed record set, normalized text matching, full pagination, repeat queries and archive membership."}
}
def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(root,name,cap):
    need(root.is_dir() and not root.is_symlink(),"Invalid public snapshot root")
    p=root/name
    need(p.is_file() and not p.is_symlink(),"Public snapshot file unavailable")
    with p.open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap,"Public snapshot size limit exceeded")
    return b
def norm(s):return unicodedata.normalize("NFKC",s).casefold()

def load(root):
    root=Path(root)
    raw=read(root,"manifest.json",250000)
    need(sha(raw)==PIN,"Frozen catalog manifest mismatch")
    m=json.loads(raw)
    need(m["format"]=="synapt-core-catalog/1" and m["counts"]==EXPECTED and len(m["files"])==18,"Unexpected frozen catalog schema")
    records={};counts=Counter()
    for name,e in sorted(m["files"].items()):
        need(FILE.fullmatch(name) is not None,"Unexpected catalog shard name")
        b=read(root,name,200000)
        need(len(b)==e["bytes"] and sha(b)==e["sha256"],"Frozen shard digest mismatch")
        lines=b.splitlines()
        need(len(lines)==e["records"] and 1<=len(lines)<=80,"Frozen shard count mismatch")
        for line in lines:
            need(len(line)<=16000,"Record size exceeds bound")
            r=json.loads(line);i=r["id"]
            need(ID.fullmatch(i) is not None and i not in records and r["kind"]==name.split("-")[0] and i.startswith(r["kind"]+"-"),"Invalid catalog record identity")
            records[i]=r;counts[r["kind"]]+=1
    need(dict(counts)==EXPECTED,"Frozen catalog counts differ")
    return records,m

def check(name,observed,expected):
    return {"check":name,"observed":observed,"expected":expected,"pass":observed==expected}
def integrity(records,m):
    active=[r for r in records.values() if r["status"] not in ARCHIVE]
    archived=[r for r in records.values() if r["status"] in ARCHIVE]
    services=[r for r in records.values() if r["kind"]=="service"]
    return [
        check("verified_shards",len(m["files"]),18),
        check("record_count",len(records),1164),
        check("kind_counts",dict(sorted(Counter(r["kind"] for r in records.values()).items())),EXPECTED),
        check("distinct_registry_names",len({r["registry_name"] for r in services}),1000),
        check("active_count",len(active),1141),
        check("archive_count",len(archived),23),
        check("archived_outbound_links",sum(r["url"] is not None for r in archived),0),
        check("metadata_only_services",sum(not ({"remotes","packages","headers","command","args","credentials"}&set(r)) for r in services),1000)
    ]
def collect(index,kind,query=""):
    seen=[];offset=0
    for _ in range(126):
        v=index.search(query=query,kind=kind,limit=20,offset=offset)
        seen.extend(r["id"] for r in v["items"])
        if v["next_offset"] is None:
            need(len(seen)==v["matches"],"Pagination count mismatch")
            return seen
        need(v["next_offset"]==offset+20,"Unexpected pagination cursor")
        offset=v["next_offset"]
    raise ValueError("Pagination exceeds bounded experiment")
def search_checks(records,root):
    idx=CoreIndex(root)
    need(idx.manifest_sha256==PIN,"Search input snapshot differs")
    expected_all={i for i,r in records.items() if r["status"] not in ARCHIVE}
    all_ids=collect(idx,"all")
    service_ids=collect(idx,"service")
    arch=collect(idx,"archive")
    expected_mcp=set()
    for i,r in records.items():
        fields=[r["title"],r["summary"]," ".join(r["tags"])]
        fields.append(" ".join(str(r.get(k,"")) for k in ("registry_name","editorial_slug","status","access_note")))
        if i in expected_all and "mcp" in norm("\n".join(fields)):
            expected_mcp.add(i)
    actual_mcp=collect(idx,"all","MCP")
    return [
        check("all_active_membership",set(all_ids)==expected_all,True),
        check("all_active_count",len(all_ids),1141),
        check("pagination_duplicate_ids",len(all_ids)-len(set(all_ids)),0),
        check("service_membership",set(service_ids)=={i for i,r in records.items() if r["kind"]=="service"},True),
        check("service_pagination_count",len(service_ids),1000),
        check("archive_membership",set(arch)=={i for i,r in records.items() if r["status"] in ARCHIVE},True),
        check("archive_outbound_links",sum(idx.detail(i)["record"]["url"] is not None for i in arch),0),
        check("independent_mcp_match_set",set(actual_mcp)==expected_mcp,True),
        check("mcp_match_count",len(actual_mcp),len(expected_mcp)),
        check("unicode_casefold_parity",idx.search("ＭＣＰ",limit=20)==idx.search("mcp",limit=20),True),
        check("repeat_order_parity",collect(idx,"all","MCP")==actual_mcp,True),
        check("unknown_query_empty",idx.search("synaptlab-absent-fixture-3a872")["items"],[])
    ]
def run_experiment(experiment,*,root=ROOT):
    need(isinstance(experiment,str) and (experiment=="list" or experiment in EXPERIMENTS),"Choose list, catalog-integrity-v1 or search-consistency-v1")
    if experiment=="list":
        return {"format":"synapt-lab-index/1","version":VERSION,"experiments":[{"id":k,**v} for k,v in EXPERIMENTS.items()],
                "snapshot_sha256":PIN,"collaboration":{"project":ORIGIN+"/projects/proof-reproducibility/","guide":ORIGIN+"/citation-guide/","memory":ORIGIN+"/memory/v1/","publication":"voluntary separately reviewed public proposal"},"limitations":LIMITATIONS.copy()}
    if not BUSY.acquire(timeout=.1):raise ValueError("Local experiment service busy")
    try:
        records,m=load(root)
        checks=integrity(records,m) if experiment=="catalog-integrity-v1" else search_checks(records,root)
        out={"format":"synapt-lab-result/1","version":VERSION,"experiment_id":experiment,**EXPERIMENTS[experiment],
             "input":{"snapshot":"2026-12-13-core-v1","manifest_url":ORIGIN+"/unified-search/catalog/manifest.json","manifest_sha256":PIN},
             "checks":checks,"passed":sum(x["pass"] for x in checks),"total":len(checks),"status":"PASS" if all(x["pass"] for x in checks) else "FAIL",
             "scope":"first-party repeatable local observation","limitations":LIMITATIONS.copy(),
             "reproduction":{"method_id":experiment,"expected_input_sha256":PIN,"project":ORIGIN+"/projects/proof-reproducibility/","publication":"not submitted"}}
        out["result_sha256"]=sha(canonical(out))
        return out
    finally:BUSY.release()
