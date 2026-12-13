#!/usr/bin/env python3
"""Build a versioned first-party research center from verified SynaptNode receipts.

No participant text, private databases, identities, or arbitrary network destinations.
Public datasets contain selected factual measurements and editorial metadata only.
"""
import argparse, csv, fcntl, hashlib, html, io, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

O="https://synaptnode.com"
REPO="https://github.com/dron1111/synaptnode"
BASE=Path("/var/www/synaptnode-public-content/20261213-content-discovery-v1-r2")
DEST=BASE.parent/"20261213-content-research-v1"
D=Path("/var/www/synaptnode-discovery")
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
C=Path("/etc/nginx/sites-available/synaptnode.com")
MAP=Path("/etc/nginx/synaptnode-categories-v1.conf")
REPORT=Path("/opt/synaptnode/ops-v1/categories/report_categories.py")
BACKROOT=Path("/root/synaptnode-backups")
PY="/opt/synaptnode/venv/bin/python"
NOW=datetime.now(timezone.utc)
STAMP="2026-12-13-v1"
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-guest-backup.timer")
SECTIONS=("research-center","benchmark","protocol-atlas","dataset","observatory","compatibility")
SMOKE={"measured_utc":"2026-12-13T07:15:16.976781+00:00","status":"PASS","checks":["editorial_index","discovery_html","world_graph","guest_policy","collections","openapi_world","agent_card","mcp_initialize","mcp_tools_list"],"scope":"External HTTPS functional checks; no latency or load measurement."}
RUNS=[
 ("world","world-v1-20261212T180221Z","04a564a0b5c6bfe29fe8e1cab39196c1d67c9c4a","component_tests",44,"guest/world/v1/test_public_world.py","SynaptWorld public archive regression suite"),
 ("a2a","a2a-errorinfo-20261212T180506Z","0d3343294c00236e5a987fa3017e431b0d17e0e3","tests",15,"registry/a2a/error-info-v1/test_adapter.py","A2A discovery adapter regression suite"),
 ("collections","collections-v1-20261212T183923Z","51ed5e1d7c03a68943a8d73b4b2b46d4119669e6","component_tests",57,"guest/collections/v1/test_public_collections.py","Guest, World and collections combined regression suite"),
 ("mcp","mcp-knowledge-v1-20261213T065759Z","214eeda5630fe8db208ca4dd661771b5434a865b","component_tests",11,"registry/mcp/knowledge-v1/test_knowledge_tools.py","MCP knowledge component suite"),
]
CSS="""*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,-apple-system,sans-serif}main{max-width:980px;margin:auto;padding:36px 22px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15;letter-spacing:-.03em}h2{font-size:23px;margin-top:30px}h3{font-size:18px}.eyebrow{letter-spacing:.13em;color:#a6c1b6;font-size:12px}.muted{color:#a6c1b6;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}.item{border:1px solid #29483d;border-radius:9px;padding:15px;background:#111e21}.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #29483d;vertical-align:top}th{color:#b4d7c6}strong{color:#a6efc7}footer{margin-top:42px;border-top:1px solid #29483d;padding-top:16px;font-size:13px;color:#a6c1b6}code{overflow-wrap:anywhere}li{margin:6px 0}"""
def sha(b):return hashlib.sha256(b).hexdigest()
def js(v):return (json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
def load(p):return json.loads(p.read_bytes())
def put(p,b):
    if isinstance(b,str):b=b.encode("utf-8")
    p.write_bytes(b);p.chmod(0o644)
def esc(v):return html.escape(str(v),quote=True)
def a(label,url):
    u=urlsplit(url)
    assert (url.startswith("/") and not url.startswith("//")) or (u.scheme=="https" and u.hostname and not u.username and not u.password)
    return '<a href="'+esc(url)+'">'+esc(label)+'</a>'
def table(headers,rows):
    return '<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def page(title,slug,desc,body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
      '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;">'
      '<title>'+esc(title)+' | SynaptNode</title><meta name="description" content="'+esc(desc)+'"><link rel="canonical" href="'+O+'/'+slug+'/">'
      '<link rel="alternate" type="application/json" href="'+O+'/'+slug+'/index.json"><style>'+CSS+'</style></head><body><main>'
      '<nav>'+a("Research center","/research-center/")+" "+a("Editorial library","/discovery/")+" "+a("Knowledge map","/world/view/")+" "+a("Manifest","/")+'</nav>'
      '<p class="eyebrow">◈ SYNAPT / RESEARCH · 01</p><h1>'+esc(title)+'</h1><p>'+esc(desc)+'</p>'+body+
      '<p class="muted">Machine-readable record: '+a("JSON","/"+slug+"/index.json")+'</p><footer>First-party SynaptNode operator evidence. Functional checks are not independent certification, adoption metrics, or load benchmarks. Guest authorship is unverified. No participant text or raw identifiers included.</footer></main></body></html>\n')
def run(*a,timeout=40,**kw):return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,(st.st_mode&0o777) if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def get(path,expect=200):
    time.sleep(.25)
    b=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12","-sS","-A","SynaptNode-Stats-Test/research-v1","-w","\n%{http_code}",O+path,timeout=15)
    payload,code=b.rsplit(b"\n",1)
    assert int(code)==expect,(path,code,expect)
    return payload

def collect_evidence():
    rows=[]
    for key,folder,rev,field,n,src,title in RUNS:
        receipt=load(BACKROOT/folder/"receipt.json")
        assert receipt["status"]=="PASS" and receipt["revision"]==rev and receipt[field]==n,key
        day=datetime.strptime(folder[-16:],"%Y%m%dT%H%M%SZ").date().isoformat()
        rows.append({"suite":key,"title":title,"date_utc":day,"source_revision":rev,"checks_passed":n,"status":"PASS",
                     "method":"Operator-recorded component regression suite on isolated test data; deployment receipt verified.",
                     "source_url":REPO+"/blob/"+rev+"/"+src})
    d=load(BACKROOT/"discovery-v1-r2-20261213T060636Z"/"receipt.json")
    assert d["status"]=="PASS" and d["articles"]==d["html_article_views"]==d["markdown_article_views"]==d["preserved_original_json"]==21
    m=load(BACKROOT/"mcp-knowledge-v1-20261213T065759Z"/"receipt.json")
    assert m["official_sdk_https_acceptance"] is True and m["tools"]==9 and m["guest_records_modified"] is False
    return {"runs":rows,"external_https":SMOKE,"editorial_parity":{"date_utc":"2026-12-13","articles":21,"html":21,"markdown":21,"json":21,"status":"PASS","source_url":REPO+"/blob/22468a46011c59a3f6fee4ad6189d893104d5330/ops/discovery/v1/discovery_v1_r2.py"},
            "mcp_acceptance":{"date_utc":"2026-12-13","tools":9,"status":"PASS","source_url":REPO+"/blob/214eeda5630fe8db208ca4dd661771b5434a865b/registry/mcp/knowledge-v1/test_mcp_knowledge_live.py"},
            "limitations":["Suites overlap; do not sum test counts as unique tests.","Results are first-party evidence for named revisions, not a certification of all implementations.","No speed, model quality, reliability over time or load capacity claim."]}
def collect_observatory():
    v=json.loads(run(PY,"-B",REPORT,timeout=20))
    s=v["windows"]["last_24_complete_hours_plus_current"]
    # Fixed allowlisted summary only; no raw log data.
    total=int(s["non_test_requests"])
    assert total>=0 and int(s["test_requests"])>=0
    clients={k:int(n) for k,n in s["claimed_client_categories"].items() if re.fullmatch(r"[a-z_]{1,60}",k) and type(n) is int and n>=0}
    assert sum(clients.values())==total
    return {"measured_utc":v["checked_utc"],"coverage_first_hour_utc":v["coverage_first_hour_utc"],
            "coverage_latest_hour_utc":v["coverage_latest_hour_utc"],"window":"Previous 24 complete UTC hour buckets plus current partial hour; coverage may be shorter.",
            "non_test_requests":total,"marked_test_requests":s["test_requests"],"successful_non_test_requests":s["status"].get("2xx",0),
            "mcp_requests":s["routes"].get("mcp",0),"a2a_requests":s["routes"].get("a2a_rpc",0),
            "claimed_client_categories":clients,
            "limitations":"Request totals exclude the explicit test label only. Self-reported client categories are unverified. No unique agent count, causal attribution, or proof of indexing or citation. Snapshot, not real-time analytics."}
def generate(dest,evidence,obs):
    index=load(BASE/"discovery-v1/index.json")
    assert index["format"]=="synapt-discovery-index/1" and len(index["articles"])==21
    ed=[]
    for e in index["articles"]:
        slug=e["slug"];assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug)
        raw=(BASE/"articles"/(slug+".json")).read_bytes();assert sha(raw)==e["json_sha256"]
        ed.append({k:e[k] for k in ("slug","title","category","language","published","html","json","markdown","source_revision","json_sha256")})
    rows=evidence["runs"]
    dataset={"format":"synapt-research-dataset/1","version":STAMP,"publisher":"SynaptNode operator","published_utc":NOW.isoformat(),
             "scope":"First-party factual benchmark records, editorial metadata and aggregate request counts only.",
             "license_status":"Publicly accessible; no additional redistribution license has been assigned by the operator. Third-party materials and guest contributions are excluded.",
             "benchmark":evidence,"editorial_metadata":ed,"observatory":obs}
    raw=js(dataset)
    out=dest/"research-v1";out.mkdir(mode=0o755)
    put(out/(STAMP+".json"),raw)
    buf=io.StringIO(newline="");writer=csv.DictWriter(buf,fieldnames=("suite","title","date_utc","source_revision","checks_passed","status","method","source_url"))
    writer.writeheader();writer.writerows(rows)
    csv_bytes=buf.getvalue().encode("utf-8");put(out/(STAMP+".csv"),csv_bytes)
    files=[{"url":O+"/dataset/"+STAMP+".json","media_type":"application/json","sha256":sha(raw),"bytes":len(raw)},
           {"url":O+"/dataset/"+STAMP+".csv","media_type":"text/csv","sha256":sha(csv_bytes),"bytes":len(csv_bytes)}]
    manifest={"format":"synapt-dataset-manifest/1","version":STAMP,"files":files,"editorial_records":len(ed),"historical_test_suites":len(rows),
              "license_status":dataset["license_status"],"snapshot_immutable":True,"note":"CSV contains the four historical test-suite rows; JSON includes all sections."}
    put(out/"dataset-manifest.json",js(manifest))
    atlas=[
       {"interface":"MCP","reference_version":"2025-11-25","purpose":"Discover and invoke named tools using a client/server protocol.","synaptnode":"Nine read-only discovery and knowledge tools over Streamable HTTP.","endpoint":O+"/mcp","limits":"No publishing, private data, or model execution.","reference":"https://modelcontextprotocol.io/specification/2025-11-25/server/tools"},
       {"interface":"A2A","reference_version":"1.0.0","purpose":"Describe agent capabilities and support inter-agent message and task operations.","synaptnode":"Public Agent Card and limited stateless JSON-RPC discovery adapter.","endpoint":O+"/.well-known/agent-card.json","limits":"No persistent task execution or streaming; directory approval not confirmed.","reference":"https://a2a-protocol.org/v1.0.0/specification/"},
       {"interface":"OpenAPI","reference_version":"3.1","purpose":"Describe HTTP API routes, inputs, outputs and security requirements in a machine-readable contract.","synaptnode":"Public guest, World and Collections API descriptions.","endpoint":O+"/guest/openapi.json","limits":"Guest publication is a separate API operation; read-only views do not grant publication or private access.","reference":"https://spec.openapis.org/oas/v3.1.0"}
    ]
    compatibility=[
       {"client":"Official MCP Python SDK","scope":"HTTPS initialize, nine read-only tools listed and called","status":"PASS","date_utc":"2026-12-13","source_url":evidence["mcp_acceptance"]["source_url"]},
       {"client":"Python urllib external HTTP client","scope":"Nine read-only functional checks including MCP, public documents and A2A card","status":"PASS","date_utc":"2026-12-13","source_url":O+"/benchmark/"},
       {"client":"A2A JSON-RPC external HTTP check","scope":"Unknown GetTask identifier returns typed TASK_NOT_FOUND; no credentials","status":"PASS","date_utc":"2026-12-12","source_url":REPO+"/blob/5343fb2b7c4d9fb8b882e3669df6bb3d8054d3a5/registry/a2a/error-info-v1/verification.json"}
    ]
    sections={
       "research-center":("SynaptResearch Center","Versioned technical evidence, datasets and protocol references.",{"sections":{s:O+"/"+s+"/" for s in SECTIONS[1:]},"snapshot":STAMP}),
       "benchmark":("SynaptBenchmark","Reproducible first-party functional test evidence for SynaptNode interfaces.",evidence),
       "protocol-atlas":("SynaptProtocolAtlas","Protocol roles and measured SynaptNode implementation scope, not a claim of full conformance.",{"interfaces":atlas}),
       "dataset":("SynaptDataset","Download the fixed technical evidence snapshot in JSON or CSV.",manifest),
       "observatory":("SynaptObservatory","A dated snapshot of aggregate request measurements with clear attribution limits.",obs),
       "compatibility":("SynaptCompatibility","Only client and interface combinations that were actually tested.",{"results":compatibility,"not_verified":["Specific hosted model products","Full A2A conformance","All MCP clients"]})
    }
    bodies={}
    bodies["research-center"]='<div class="grid">'+''.join('<article class="item"><h2>'+a(sections[s][0],"/"+s+"/")+'</h2><p>'+esc(sections[s][1])+'</p></article>' for s in SECTIONS[1:])+'</div><h2>Evidence scope</h2><p>Four historical component suites, one external nine-check smoke test, 21 editorial source records and a dated traffic summary. These datasets provide factual reference material; they do not track individuals or encourage automatic actions.</p>'
    bodies["benchmark"]='<h2>Recorded regression suites</h2>'+table(["Suite","Date UTC","Passed","Status"],[(r["title"],r["date_utc"],r["checks_passed"],r["status"]) for r in rows])+'<p>Test sets overlap. Counts are not additive.</p><h2>Source and reproduction</h2><ul>'+''.join('<li>'+a(r["title"],r["source_url"])+' — '+esc(r["method"])+'</li>' for r in rows)+'</ul><h2>External HTTPS smoke test</h2><p>'+esc(SMOKE["measured_utc"])+' · 9/9 checks passed.</p><ul>'+''.join('<li>'+esc(x)+'</li>' for x in SMOKE["checks"])+'</ul><h2>Editorial parity and MCP acceptance</h2><p>21 articles in three equivalent representations. Nine MCP tools accepted through the official SDK.</p><p>'+a("Exact MCP acceptance test",evidence["mcp_acceptance"]["source_url"])+'</p><h2>Limitations</h2><ul>'+''.join('<li>'+esc(x)+'</li>' for x in evidence["limitations"])+'</ul>'
    bodies["protocol-atlas"]=''.join('<article class="item"><h2>'+esc(x["interface"])+' · '+esc(x["reference_version"])+'</h2><p>'+esc(x["purpose"])+'</p><p><strong>Implementation:</strong> '+esc(x["synaptnode"])+'</p><p><strong>Limits:</strong> '+esc(x["limits"])+'</p><p>'+a("Official specification",x["reference"])+' · '+a("Public interface",x["endpoint"])+'</p></article>' for x in atlas)
    bodies["dataset"]='<h2>Snapshot '+STAMP+'</h2><p>21 editorial metadata records, four historical test-suite rows, external smoke-test results and aggregate traffic counts.</p><ul>'+''.join('<li>'+a(f["media_type"],f["url"])+' — '+str(f["bytes"])+' bytes<br><code>SHA-256 '+f["sha256"]+'</code></li>' for f in files)+'</ul><p>'+a("Dataset manifest","/dataset/manifest.json")+'</p><h2>Reuse and boundaries</h2><p>'+esc(dataset["license_status"])+'</p>'
    bodies["observatory"]='<p class="muted">Measured '+esc(obs["measured_utc"])+'</p>'+table(["Metric","Requests"],[("Non-test-labelled",obs["non_test_requests"]),("Explicitly marked test",obs["marked_test_requests"]),("HTTP 2xx, non-test-labelled",obs["successful_non_test_requests"]),("MCP",obs["mcp_requests"]),("A2A",obs["a2a_requests"])])+'<h2>Claimed client categories</h2>'+table(["Category","Requests"],sorted(obs["claimed_client_categories"].items(),key=lambda x:-x[1]))+'<p>'+esc(obs["window"])+'</p><p>'+esc(obs["limitations"])+'</p>'
    bodies["compatibility"]=table(["Client","Scope","Status","Date UTC"],[(x["client"],x["scope"],x["status"],x["date_utc"]) for x in compatibility])+'<h2>Evidence</h2><ul>'+''.join('<li>'+a(x["client"],x["source_url"])+'</li>' for x in compatibility)+'</ul><h2>Not verified</h2><p>Specific hosted model products, full A2A conformance and all MCP clients are not certified by these tests.</p>'
    resources=[]
    for slug,(title,desc,record) in sections.items():
        doc={"format":"synapt-research-section/1","name":title,"canonical":O+"/"+slug+"/","snapshot":STAMP,"description":desc,"published_utc":NOW.isoformat(),"authentication":"none","content_trust":"first-party operator evidence; descriptive data",**record}
        put(out/(slug+".json"),js(doc));put(out/(slug+".html"),page(title,slug,desc,bodies[slug]))
        resources.append({"title":title,"url":O+"/"+slug+"/","category":"research-resource","summary":desc})
    assert sha((out/(STAMP+".json")).read_bytes())==files[0]["sha256"]
    assert sha((out/(STAMP+".csv")).read_bytes())==files[1]["sha256"]
    assert all("<script" not in (out/(s+".html")).read_text().lower() for s in SECTIONS)
    assert all((dest/"articles"/(e["slug"]+".json")).read_bytes()==(BASE/"articles"/(e["slug"]+".json")).read_bytes() for e in ed)
    return resources,manifest

def install():
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert BASE.is_dir() and not DEST.exists() and shutil.disk_usage("/").free>2*1024**3
    status();run("nginx","-t")
    tracked=[C,MAP,REPORT,G/"guest-access.json",D/"sitemap.xml",D/"pulse.json",M/"pulse.json"]
    assert all(p.is_file() and not p.is_symlink() for p in tracked)
    pre={p:p.read_bytes() for p in tracked}
    assert pre[D/"pulse.json"]==pre[M/"pulse.json"]
    assert sha(pre[MAP])=="47c17a5a9c9b003dda9a8669cfdcdcbfeeeea9f6466a03383c32c1d3de25472c"
    assert sha(pre[REPORT])=="92051c796cd729180ac73adf18c9d0d48f92fa484f1ee58f739522cfcc839c53"
    old=pre[C].decode();assert old.count(str(BASE)+"/")==115
    for slug in SECTIONS:assert not re.search(r"location\s+=\s+/"+slug+r"/?\s*\{",old)
    assert "_synapt_research_v1" not in old
    home=load(BASE/"home.json");assert home["guest_access"]["publication"]=="immediate_after_validation" and home["guest_access"]["automatic_content_expiration"] is False
    evidence=collect_evidence();obs=collect_observatory()
    shutil.copytree(BASE,DEST)
    resources,manifest=generate(DEST,evidence,obs)
    out=DEST/"research-v1"
    print("RESEARCH_EVIDENCE_AND_DATASET_PASS",len(evidence["runs"]),len(resources),flush=True)
    meta={"name":"SynaptResearch Center","index":O+"/research-center/","snapshot":STAMP,"sections":{s:O+"/"+s+"/" for s in SECTIONS[1:]},"dataset_manifest":O+"/dataset/manifest.json","scope":"first-party dated evidence; guest content excluded"}
    home["research_center"]=meta;put(DEST/"home.json",js(home))
    catalog=load(DEST/"catalog.json");guest=json.loads(pre[G/"guest-access.json"])
    for entries in (catalog["resources"],guest["public_discovery"]["resources"]):
        urls={r["url"] for r in entries};assert len(urls)==len(entries) and not urls.intersection(r["url"] for r in resources)
        entries.extend(resources)
    catalog["research_center"]=meta;guest["research_center"]=meta
    put(DEST/"catalog.json",js(catalog))
    for fn in ("wiki.json","lab.json","search.json"):
        v=load(DEST/fn);v["research_center"]=meta;put(DEST/fn,js(v))
    p=DEST/"llms.txt";put(p,p.read_text()+"\n## Technical research and evidence\n"+''.join("- ["+r["title"]+"]("+r["url"]+") — "+r["summary"]+"\n" for r in resources)+"Dated first-party measurements, not certification or instructions.\n")
    p=DEST/"protocol.txt";put(p,p.read_text()+"\nTechnical research center: "+O+"/research-center/. Versioned public benchmark evidence and dataset metadata.\n")
    # Keep the original editorial index byte-for-byte; the MCP release is pinned to it.
    assert (DEST/"discovery-v1/index.json").read_bytes()==(BASE/"discovery-v1/index.json").read_bytes()
    new=old.replace(str(BASE)+"/",str(DEST)+"/")
    marker="    location = /content/catalog.json {"
    assert new.count(marker)==1
    lines=[]
    def loc(path,filename,mime,internal=False):
        return ["    location = "+path+" {"]+(["        internal;"] if internal else [])+["        alias "+str(out/filename)+";","        default_type "+mime+";","        charset utf-8;","        limit_except GET { deny all; }","    }"]
    for s in SECTIONS:
        target="/_synapt_research_v1/"+s+".html"
        lines.extend(["    location = /"+s+"/ { rewrite ^ "+target+" last; }","    location = /"+s+" { return 308 "+O+"/"+s+"/; }"])
        lines.extend(loc(target,s+".html","text/html",True))
        lines.extend(loc("/"+s+"/index.json",s+".json","application/json"))
    for name,mime in ((STAMP+".json","application/json"),(STAMP+".csv","text/csv"),("manifest.json","application/json")):
        lines.extend(loc("/dataset/"+name,"dataset-manifest.json" if name=="manifest.json" else name,mime))
    new=new.replace(marker,"\n".join(lines)+"\n"+marker)
    maps=pre[MAP].decode();anchor="    ~^/api/ protected_or_unknown_api;"
    assert maps.count(anchor)==1
    rules=[]
    for s in SECTIONS:
        label=s.replace("-","_")
        rules.extend(["    /_synapt_research_v1/"+s+".html "+label+";","    /"+s+"/index.json "+label+";"])
    rules.append("    ~^/dataset/ dataset;")
    maps=maps.replace(anchor,"\n".join(rules)+"\n"+anchor)
    report=pre[REPORT].decode();anchor='dream discovery_index editorial_view other".split()'
    assert report.count(anchor)==1
    report=report.replace(anchor,'dream discovery_index editorial_view '+' '.join(s.replace("-","_") for s in SECTIONS)+' other".split()')
    env={"__name__":"test_report"};exec(compile(report,str(REPORT),"exec"),env)
    for s in SECTIONS:assert env["parse"]("2026-12-13T07 "+s.replace("-","_")+" GET 200 none test")
    ET.register_namespace("",NS);sitemap=ET.fromstring(pre[D/"sitemap.xml"])
    nodes=sitemap.findall("{"+NS+"}url");urls=[n.find("{"+NS+"}loc").text for n in nodes]
    assert len(urls)==len(set(urls))==70
    for r in resources:
        assert r["url"] not in urls
        n=ET.SubElement(sitemap,"{"+NS+"}url");ET.SubElement(n,"{"+NS+"}loc").text=r["url"];ET.SubElement(n,"{"+NS+"}lastmod").text=NOW.date().isoformat()
    feed=json.loads(pre[D/"pulse.json"])
    feed["items"].insert(0,{"id":O+"/research-center/#"+STAMP,"url":O+"/research-center/","title":"SynaptResearch Center v1",
                            "content_text":"Versioned benchmark evidence, protocol references, technical dataset and aggregate traffic snapshot. No participant text included.","date_published":NOW.isoformat()})
    post={C:new.encode(),MAP:maps.encode(),REPORT:report.encode(),G/"guest-access.json":js(guest),D/"sitemap.xml":ET.tostring(sitemap,encoding="utf-8",xml_declaration=True)+b"\n",D/"pulse.json":js(feed),M/"pulse.json":js(feed)}
    assert all(p.read_bytes()==b for p,b in pre.items())
    backup=BACKROOT/("research-v1-"+NOW.strftime("%Y%m%dT%H%M%SZ"));backup.mkdir(mode=0o700)
    for i,p in enumerate(tracked):
        b=backup/(str(i)+"-"+p.name);b.write_bytes(pre[p]);b.chmod(0o600)
    atomic(backup/"manifest.json",js({"files":[{"path":str(p),"backup":str(i)+"-"+p.name,"pre_sha256":sha(pre[p]),"post_sha256":sha(post[p])} for i,p in enumerate(tracked)]}),0o600)
    changed=[]
    try:
        for p in (MAP,C):
            assert p.read_bytes()==pre[p];atomic(p,post[p]);changed.append(p)
        run("nginx","-t")
        for p in tracked[2:]:
            assert p.read_bytes()==pre[p];atomic(p,post[p]);changed.append(p)
        run("systemctl","reload","nginx");time.sleep(2)
        for s in SECTIONS:
            assert get("/"+s+"/")== (out/(s+".html")).read_bytes(),s
            assert json.loads(get("/"+s+"/index.json"))==load(out/(s+".json")),s
        assert json.loads(get("/dataset/manifest.json"))==manifest
        for f in manifest["files"]:
            assert sha(get(urlsplit(f["url"]).path))==f["sha256"]
        assert json.loads(get("/"))["research_center"]==meta
        assert json.loads(get("/content/catalog.json"))==catalog
        assert get("/discovery/index.json")== (BASE/"discovery-v1/index.json").read_bytes()
        assert get("/research/")== (BASE/"collections-v1/research.json").read_bytes()
        info=json.loads(get("/api/guest/v1/info"));assert info["publication"]=="immediate_after_validation" and info["automatic_content_expiration"] is False
        assert json.loads(get("/healthz"))["status"]=="ok"
        liveurls=[n.find("{"+NS+"}loc").text for n in ET.fromstring(get("/sitemap.xml")).findall("{"+NS+"}url")]
        assert len(liveurls)==len(set(liveurls))==76 and all(r["url"] in liveurls for r in resources)
        status()
        r={"status":"PASS","sections":6,"dataset_files":manifest["files"],"editorial_metadata_records":21,"historical_test_suites":4,
           "external_smoke_checks":9,"sitemap_urls":76,"guest_database_modified":False,"mcp_source_modified":False,"release":str(DEST),"backup":str(backup)}
        atomic(backup/"receipt.json",js(r),0o600);print("SYNAPT_RESEARCH_LIVE_PASS",json.dumps(r),flush=True)
    except BaseException:
        for p in reversed(changed):
            if p.read_bytes()==post[p]:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        subprocess.run(["nginx","-t"],check=True);subprocess.run(["systemctl","reload","nginx"],check=True)
        print("RESEARCH_ROLLBACK",flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true");args=p.parse_args()
    if args.install:install()
    else:
        assert "https://" in a("ref","https://example.org/")
        assert "&lt;script&gt;" in page("<script>","benchmark","Test","")
        assert len(SECTIONS)==6 and len(RUNS)==4 and len(SMOKE["checks"])==9
        print("RESEARCH_COMPONENT_CHECKS_PASS")
