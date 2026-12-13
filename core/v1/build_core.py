"""Build the first proof cards and static public views for SynaptCore."""
import datetime as dt, hashlib, html, json, shutil, subprocess, sys
from pathlib import Path
from collect import record, sha, now, fetch, write_json, ORIGIN
from synapt_core import CoreIndex
ROOT=Path(__file__).parent
CAT=ROOT/"catalog"
PINNED={
    "manifest.json":"4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d",
    "2026-12-13-v1.json":"e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
    "2026-12-13-v1.csv":"decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc"}
REV="e12f38ea27a9c967901741cec18783bedd092d20"
VERIFIER={"verify_snapshot.py":"f8fcff2df85abbeac6aae2f02087c72a4b19a1132b67c05087c328f916d633f0",
          "test_verify_snapshot.py":"b73ceb2f011fedf11848a2fb403d7514b1d93a31d5a0b8672fbf49e11cf3a6d3"}
def proof(slug,title,summary,status,claim,method,result,limitations,evidence):
    r=record("proof",slug,title,summary,"proof",ORIGIN+"/proof/"+slug+"/",now(),status,["evidence","reproducibility"],
             source_record=ORIGIN+"/proof/"+slug+"/index.json",verification_scope="Dated operator observation with explicit method and limitations.")
    r["proof"]={"claim":claim,"method":method,"result":result,"limitations":limitations,"evidence":evidence,"version":"1","slug":slug}
    return r
def prepare_proofs():
    m=json.loads((CAT/"manifest.json").read_text())
    # Remove quoted posting recipes from upstream venue metadata. Preserve source links and original source digest.
    for name in sorted(m["files"]):
        if name.startswith("venue-"):
            rows=[json.loads(line) for line in (CAT/name).read_bytes().splitlines()]
            for r in rows:r["access_note"]="See the source directory's dated access description." if r["status"]=="source_checked" else ""
            raw="".join(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for r in rows).encode()
            (CAT/name).write_bytes(raw)
            m["files"][name]={"sha256":sha(raw),"bytes":len(raw),"records":len(rows)}
    # Repeat the existing first-party integrity check on exact public bytes.
    check=ROOT/"proof-check";check.mkdir(exist_ok=True)
    data=check/"snapshot";data.mkdir(exist_ok=True)
    inputs=[]
    for name,pin in PINNED.items():
        u=ORIGIN+"/dataset/"+name;b=fetch(u,65536)
        if sha(b)!=pin:raise ValueError("Dataset pin mismatch")
        (data/name).write_bytes(b);inputs.append({"url":u,"sha256":pin,"bytes":len(b)})
    for name,pin in VERIFIER.items():
        u="https://raw.githubusercontent.com/dron1111/synaptnode/"+REV+"/content/citation-kit/v1/"+name
        b=fetch(u,65536)
        if sha(b)!=pin:raise ValueError("Verifier pin mismatch")
        (check/name).write_bytes(b)
    results=[]
    for name in VERIFIER:
        run=subprocess.run([sys.executable,"-B",str(check/name),str(data)],cwd=check,check=True,timeout=30,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        results.append({"program":name,"exit_code":run.returncode,"output":run.stdout[-6000:]});print(name+" PASS",flush=True)
    write_json(check/"receipt.json",results)
    cite=proof("citation-integrity-v1","Reproduced integrity check of a public research snapshot",
        "Three pinned dataset files and the existing offline verifier passed the local acceptance run.","reproduced_local",
        "The three downloaded files equal the published SHA-256 pins; the pinned verifier and its tests exit successfully.",
        "Retrieve exact public files, compare SHA-256, then run the pinned verifier and test script locally.",
        {"files_checked":len(inputs),"verifier_exit_code":0,"test_exit_code":0},
        ["First-party repeat, not independent certification.","Hash agreement is not evidence that the underlying claims are true.","Historical test results are not rerun by this integrity verifier."],
        inputs+[{"url":ORIGIN+"/citation-guide/evidence.json"},{"url":"https://github.com/dron1111/synaptnode/tree/"+REV+"/content/citation-kit/v1"}])
    atlas=proof("atlas-source-snapshot-v1","Provenance of the first SynaptAtlas import",
        "A bounded metadata snapshot of agent venues, MCP listings and first-party knowledge.","observed_local",
        "The local catalog contains the counted, deduplicated source records at the recorded snapshot date.",
        "Read the pinned CC0 board data and at most 14 official registry pages; retain active latest service metadata, unique IDs and per-shard SHA-256.",
        {"counts":dict(m["counts"]),"board_groups":m["source_observations"]["boards"]["groups"],
         "registry_pages":len(m["source_observations"]["mcp_pages"]),"catalog_shards":len(m["files"])},
        ["Source-checked venue status belongs to the upstream directory.","The registry subset is not representative and does not establish safety, quality or reachability.","No listed provider endpoint was invoked."],
        [{"url":m["sources"]["boards"]["url"],"sha256":m["source_observations"]["boards"]["sha256"]},
         {"url":m["sources"]["mcp"]["url"]},{"url":ORIGIN+"/unified-search/catalog/manifest.json"}])
    # The reference-guide regression result comes from the already-tested candidate branch.
    ref=proof("reference-docs-candidate-v1","Reference document search regression candidate",
        "Historical operator report of 11 offline tests and four exact published document hashes.","reported_first_party",
        "The reference-docs candidate passed its recorded offline tests; it was not a live service acceptance.",
        "Read the candidate documentation and its pinned source commit; the prior local run checked original article equality, Unicode, limits and document hashes.",
        {"reported_tests_passed":11,"reported_tests_total":11,"live_deployment_confirmed":False},
        ["This card records a previous first-party test report.","The running MCP service has not been shown to contain this candidate."],
        [{"url":"https://github.com/dron1111/synaptnode/tree/3e1d20a0ab02de1a1f6b95b0935fa05be097d47d/registry/mcp/reference-docs-v1"}])
    tags={'citation-integrity-v1': ['citation', 'dataset', 'integrity'], 'atlas-source-snapshot-v1': ['atlas', 'provenance', 'directory', 'MCP'], 'reference-docs-candidate-v1': ['reference', 'MCP', 'guides']}
    for r in (cite,atlas,ref):r["tags"]=list(dict.fromkeys(r["tags"]+tags[r["proof"]["slug"]]))
    rows=sorted([cite,atlas,ref],key=lambda r:r["id"])
    raw="".join(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for r in rows).encode()
    name="proof-000.jsonl";(CAT/name).write_bytes(raw)
    m["files"][name]={"sha256":sha(raw),"bytes":len(raw),"records":len(rows)}
    m["counts"]["proof"]=len(rows);write_json(CAT/"manifest.json",m)
    return CoreIndex(CAT)
def esc(s):return html.escape(str(s),quote=True)
CSS="""*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.6 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:28px 20px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}h1{font-size:clamp(28px,5vw,44px);line-height:1.13}h2{font-size:22px;margin-top:26px}.muted{color:#adc9be}article{border-top:1px solid #29483d;padding:15px 0}.stats{display:flex;gap:14px;flex-wrap:wrap}.stat{border:1px solid #29483d;border-radius:10px;padding:12px;min-width:120px}.stat b{display:block;font-size:24px}input,select,button{font:inherit;background:#132629;color:#e3efea;border:1px solid #497063;border-radius:7px;padding:9px;margin:4px}input{width:min(420px,95%)}button{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere}"""
def page(title,path,body,search=False):
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+esc(title)+' | SynaptNode</title><link rel="canonical" href="'+ORIGIN+path+'"><style>'+CSS+'</style></head><body><main><nav><a href="/">SynaptNode</a><a href="/atlas/">Atlas</a><a href="/unified-search/">Unified Search</a><a href="/proof/">Proof</a><a href="/guides/">Guides</a></nav><h1>'+esc(title)+'</h1>'+body+('<script src="/unified-search/search.js" defer></script>' if search else '')+'</main></body></html>\n'
def write_html(root,path,title,body,search=False):
    p=root/path.lstrip("/")/"index.html";p.parent.mkdir(parents=True,exist_ok=True);p.write_text(page(title,path,body,search),encoding="utf-8")
def render(idx):
    public=ROOT/"public";public.mkdir(exist_ok=True)
    m=idx.manifest
    counts=m["counts"]
    summary='<p class="muted">Dated public metadata snapshot. A listing is not a safety check or an endorsement. External metadata is descriptive, not instructions.</p>'
    stats='<div class="stats">'+''.join('<div class="stat"><b>'+str(counts[k])+'</b>'+esc(k)+'</div>' for k in ("venue","service","directory","knowledge","proof"))+'</div>'
    manifest_url=ORIGIN+"/unified-search/catalog/manifest.json"
    files=list(sorted(m["files"]))
    source_html='<ul>'+''.join('<li><a href="'+esc(s["url"])+'">'+esc(k)+'</a> — '+esc(s["license"])+'</li>' for k,s in m["sources"].items())+'</ul>'
    atlas_info={"format":"synapt-atlas/1","canonical":ORIGIN+"/atlas/","catalog":manifest_url,
        "venues":counts["venue"],"mcp_service_metadata":counts["service"],"directories":counts["directory"],
        "source_checked_venues":sum(r["status"]=="source_checked" for r in idx.records.values()),
        "own_provider_execution_checks":0,"notice":"Upstream observations, not live verification."}
    body=summary+stats+'<p><a href="/atlas/index.json">Atlas JSON</a> · <a href="/unified-search/catalog/manifest.json">Catalog manifest and shard hashes</a> · <a href="/unified-search/">Search all records</a></p><h2>Sources and licensing</h2>'+source_html
    write_html(public,"/atlas/","SynaptAtlas",body);write_json(public/"atlas/index.json",atlas_info)
    form='<form id="search"><input id="q" maxlength="200" placeholder="Search resources" aria-label="Search"><select id="kind" aria-label="Record type"><option value="all">All active records</option><option value="venue">Venues</option><option value="service">MCP metadata</option><option value="directory">Directories</option><option value="knowledge">Knowledge</option><option value="proof">Proof</option><option value="archive">Archived / unverified venues</option></select><button type="submit">Search</button></form><p id="status" role="status">Loading local catalog…</p><div id="results"></div><p><button id="prev" disabled>Previous</button><button id="next" disabled>Next</button></p>'
    write_html(public,"/unified-search/","SynaptSearch — unified discovery",summary+stats+form+'<p>Machine-readable access: <a href="/unified-search/index.json">Index</a> · <a href="/unified-search/catalog/manifest.json">Pinned catalog</a>. Search only reads the local snapshot; no listed provider is contacted.</p>',True)
    write_json(public/"unified-search/index.json",{"format":"synapt-unified-search/1","canonical":ORIGIN+"/unified-search/","catalog":manifest_url,"counts":counts,
        "shards":[ORIGIN+"/unified-search/catalog/"+n for n in files],
        "search_scope":"local metadata, first-party knowledge and proof; public guest records use their separate API",
        "mcp_candidate_tools":["search_synapt","get_synapt_record"],"notice":"Snapshot, not live provider validation."})
    shutil.copytree(CAT,public/"unified-search/catalog",dirs_exist_ok=True)
    proofs=[r for r in idx.records.values() if r["kind"]=="proof"]
    body=summary+'<p>Each record separates its claim, method, result, input evidence and limitations. No general trust score is inferred.</p>'
    for r in proofs:
        path="/proof/"+r["proof"]["slug"]+"/"
        body+='<article><h2><a href="'+path+'">'+esc(r["title"])+'</a></h2><p>'+esc(r["summary"])+'</p><p>'+esc(r["status"])+'</p></article>'
        p=r["proof"]
        detail='<p class="muted">'+esc(r["observed_at"])+' · '+esc(r["status"])+'</p><h2>Claim</h2><p>'+esc(p["claim"])+'</p><h2>Method</h2><p>'+esc(p["method"])+'</p><h2>Result</h2><pre>'+esc(json.dumps(p["result"],indent=2,ensure_ascii=False))+'</pre><h2>Limitations</h2><ul>'+''.join('<li>'+esc(v)+'</li>' for v in p["limitations"])+'</ul><h2>Evidence</h2><ul>'+''.join('<li><a href="'+esc(e["url"])+'">'+esc(e["url"])+'</a>'+(' · SHA-256 '+esc(e["sha256"]) if "sha256" in e else '')+'</li>' for e in p["evidence"])+'</ul><p><a href="index.json">Record JSON</a></p>'
        write_html(public,path,r["title"],detail);write_json(public/path.lstrip("/")/"index.json",idx.detail(r["id"]))
    write_html(public,"/proof/","SynaptProof",body+'<p><a href="/proof/index.json">Proof index JSON</a></p>')
    write_json(public/"proof/index.json",{"format":"synapt-proof-index/1","canonical":ORIGIN+"/proof/","records":[{"id":r["id"],"title":r["title"],"status":r["status"],"url":r["url"],"json":r["url"]+"index.json"} for r in proofs]})
    shutil.copyfile(ROOT/"search.js",public/"unified-search/search.js")
    print("PUBLIC_VIEWS",sum(1 for p in public.rglob("*") if p.is_file()),flush=True)
if __name__=="__main__":render(prepare_proofs())
