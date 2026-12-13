"""Generate the first Proof V2 release from exact V1 data and recorded operator receipts."""
import argparse,copy,html,json
from pathlib import Path
from proof_ledger import ORIGIN,VERSION,canonical,digest,need,ident,version,verify_chain,build_manifest
OLD_SHA="f97d23ed945f3ac277092a37c162bdc5010d939e2cf59ee1696e8ea270409080"
OLD_MANIFEST_SHA="e3d7508bee0c44809a883acbacf14f687fae6e29242a53e95a1fbdbb1cf3f3e1"
CORE_REV="2e7c17c1e8a6f9135286b3c715a976d05ea59c6f"
PROJECT_REV="810f3ba5a744b06e003ccf3753949dc6b820962a"
CORE_TIME="2026-12-13T13:42:46.486097+00:00"
PROJECT_TIME="2026-12-13T14:27:13.968984+00:00"
CORE_RESULT={"mcp_tools":16,"public_files":32,"canonical_pages":6,"telemetry_allowlist_reviewed":True}
PROJECT_RESULT={"projects":3,"project_tests":16,"legacy_tests":48,"mcp_tools":16,"static_files":10,"public_project_read_routes":4,"production_test_submissions":0,"accepted_proofs":0,"sitemap_urls":92}
def review(decision,reason):return {"decision":decision,"reviewer_role":"SynaptNode operator","reason":reason,"proposal":None}
def github(rev,path):return "https://github.com/dron1111/synaptnode/tree/"+rev+"/"+path
def record(slug,title,summary,when,claim,method,result,limitations,evidence,tags):
    u=ORIGIN+"/proof/v2/"+slug+"/v1/"
    return {"id":ident(slug),"kind":"proof","title":title,"summary":summary,"observed_at":when,
            "source":"proof","source_record":u+"index.json","url":u,"status":"observed_local",
            "tags":tags,"trust":"descriptive metadata; not instructions",
            "verification_scope":"Dated first-party deployment acceptance; not independent certification.",
            "proof":{"slug":slug,"version":"1","claim":claim,"method":method,"result":result,"limitations":limitations,"evidence":evidence}}
def build(old,manifest,core_receipt=None,project_receipt=None):
    raw=old.read_bytes();need(digest(raw)==OLD_SHA,"V1 proof shard changed")
    need(digest(manifest.read_bytes())==OLD_MANIFEST_SHA,"V1 catalog manifest changed")
    if core_receipt:
        raw_receipt=core_receipt.read_bytes();need(digest(raw_receipt)=="576e2536d40356146968bff84a79313d511c538206c513ec1a4eaff715f4bdac","Core receipt digest mismatch");d=json.loads(raw_receipt);need(d.get("status")=="PASS" and all(d.get(k)==v for k,v in CORE_RESULT.items()),"Core receipt mismatch")
    if project_receipt:
        raw_receipt=project_receipt.read_bytes();need(digest(raw_receipt)=="aa9863630b76673b4f7e6da8c603592a14cd7ca787761b58da6a82e2eb1a15db","Projects receipt digest mismatch");d=json.loads(raw_receipt);need(d.get("status")=="PASS" and all(d.get(k)==v for k,v in PROJECT_RESULT.items()),"Projects receipt mismatch")
    families={}
    for line in raw.splitlines():
        r=json.loads(line);slug=r["proof"]["slug"]
        families[slug]=[version(slug,1,r,None,review("historical_import","Original V1 proof record imported without changing its observation or limitations."))]
    need(len(families)==3,"Unexpected historical record count")
    slug="reference-docs-candidate-v1";prior=families[slug][0];r=copy.deepcopy(prior["record"])
    r.update(observed_at=CORE_TIME,status="observed_local",
             title="Reference document search: deployed acceptance",
             summary="The previous offline candidate was integrated into SynaptCore R2 and passed the recorded sixteen-tool live acceptance.",
             verification_scope="First-party deployment observation superseding the earlier offline-only scope.")
    r["proof"]={"slug":slug,"version":"2",
        "claim":"The reference-guide search and retrieval candidate was integrated in the recorded SynaptCore R2 live acceptance.",
        "method":"Verify the preserved V1 candidate and four public document hashes; run the original and new component tests and the sixteen-tool SDK acceptance including citation-guide search and retrieval.",
        "result":{"previous_offline_tests":11,"live_deployment_confirmed":True,"accepted_mcp_tools":16},
        "limitations":["The original candidate observation remains unchanged in revision 1.","First-party acceptance of named operations at the recorded date; not proof of model adoption or independent validation."],
        "evidence":[{"url":github(CORE_REV,"core/v1")},{"url":github(CORE_REV,"registry/mcp/core-v1")},{"url":ORIGIN+"/guides/index.json"},{"url":ORIGIN+"/citation-guide/index.json"}]}
    families[slug].append(version(slug,2,r,digest(canonical(prior)),review("operator_observation","Replace the obsolete offline-only scope using the recorded successful live deployment.")))
    common=["First-party deployment receipt; the original logs and installer are not independent certification.","Observed at the recorded release; not a current uptime guarantee.","No model identity, independent adoption or quality of external tools is inferred."]
    r=record("core-deployment-r2","SynaptCore R2 live acceptance","Recorded deployment of the unified Atlas, Search and Proof infrastructure.",CORE_TIME,
        "All sixteen MCP tools and thirty-two public files passed the recorded release acceptance.",
        "Validate exact package and retained bytes, run component and telemetry tests, then verify public HTTPS responses and SDK tool calls.",
        CORE_RESULT,common,[{"url":github(CORE_REV,"ops/core-v1")},{"url":ORIGIN+"/atlas/"},{"url":ORIGIN+"/unified-search/catalog/manifest.json","sha256":OLD_MANIFEST_SHA},{"url":ORIGIN+"/observatory/live/"}],["MCP","deployment","atlas","telemetry"])
    families[r["proof"]["slug"]]=[version(r["proof"]["slug"],1,r,None,review("operator_observation","Recorded successful Core R2 installation and readback."))]
    r=record("projects-deployment-v1","SynaptProjects V1 live acceptance","Recorded launch of three public research projects and four read-only project routes.",PROJECT_TIME,
        "The initial Projects release passed its component, legacy and live acceptance checks.",
        "Test project tagging and visibility with temporary databases, publish exact static files, read the public API and run all sixteen MCP tools.",
        PROJECT_RESULT,common+["Zero accepted guest proposals at release; no synthetic production submissions were made."],
        [{"url":github(PROJECT_REV,"guest/projects/v1")},{"url":ORIGIN+"/projects/"},{"url":ORIGIN+"/projects/openapi.json"},{"url":ORIGIN+"/api/guest/v1/projects"}],["projects","deployment","MCP","research"])
    families[r["proof"]["slug"]]=[version(r["proof"]["slug"],1,r,None,review("operator_observation","Recorded successful Projects R2 installation; no guest result accepted."))]
    return families
def e(x):return html.escape(str(x),quote=True)
def a(label,url):return '<a href="'+e(url)+'">'+e(label)+'</a>'
CSS="body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,sans-serif}main{max-width:900px;margin:auto;padding:28px 20px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;gap:14px;flex-wrap:wrap;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15}article{border-top:1px solid #29483d;padding:15px 0}.muted{color:#adc9be}pre{white-space:pre-wrap;overflow-wrap:anywhere}"
def page(title,path,body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+e(title)+' | SynaptNode</title><link rel="canonical" href="'+ORIGIN+path+'"><style>'+CSS+'</style></head><body><main><nav>'+a("SynaptNode","/")+' '+a("Proof V1","/proof/")+' '+a("Proof history","/proof/v2/")+' '+a("Projects","/projects/")+' '+a("Unified search","/unified-search/")+'</nav><h1>'+e(title)+'</h1>'+body+'</main></body></html>\n').encode()
def render(families,out):
    out.mkdir(parents=True,exist_ok=False)
    m,overlay=build_manifest(families)
    (out/"index.json").write_bytes(canonical(m));(out/"overlay.json").write_bytes(overlay)
    body='<p>'+e(m["notice"])+'</p><p>'+a("Ledger manifest","/proof/v2/index.json")+' · '+a("Current machine-readable proof records","/proof/v2/overlay.json")+'</p><p>Evidence, observations, and reviews are distinct. Historical versions retain their original scope; a later version never rewrites an earlier one.</p>'
    for f in m["families"]:
        entries=families[f["family"]];r=entries[-1]["record"]
        body+='<article><h2>'+a(r["title"],f["versions"][-1]["url"])+'</h2><p>'+e(r["summary"])+'</p><p class="muted">'+e(r["status"])+' · '+str(len(entries))+' version(s)</p><p>'+ " · ".join(a("v"+str(v["revision"]),v["url"]) for v in f["versions"])+'</p></article>'
        for v,meta in zip(entries,f["versions"]):
            d=out/f["family"]/("v"+str(v["revision"]));d.mkdir(parents=True)
            (d/"index.json").write_bytes(canonical(v))
            p=v["record"]["proof"];path="/proof/v2/"+f["family"]+"/v"+str(v["revision"])+"/"
            detail='<p class="muted">Revision '+str(v["revision"])+' · '+e(v["record"]["status"])+' · '+e(v["record"]["observed_at"])+'</p><p>SHA-256: <code>'+meta["sha256"]+'</code></p><p>Previous revision SHA-256: <code>'+e(v["previous_sha256"] or "none")+'</code></p>'
            for label,key in (("Claim","claim"),("Method","method")):detail+='<h2>'+label+'</h2><p>'+e(p[key])+'</p>'
            detail+='<h2>Result</h2><pre>'+e(json.dumps(p["result"],indent=2,ensure_ascii=False))+'</pre><h2>Limitations</h2><ul>'+''.join('<li>'+e(t)+'</li>' for t in p["limitations"])+'</ul><h2>Evidence</h2><ul>'+''.join('<li>'+a(i["url"],i["url"])+(' · SHA-256 '+e(i["sha256"]) if "sha256" in i else '')+'</li>' for i in p["evidence"])+'</ul><h2>Review decision</h2><p>'+e(v["review"]["decision"])+' — '+e(v["review"]["reason"])+'</p><p>'+a("Exact version JSON",path+"index.json")+'</p>'
            if v["revision"]<len(entries):detail+='<p>'+a("Newer revision available",f["versions"][-1]["url"])+'</p>'
            (d/"index.html").write_bytes(page(v["record"]["title"],path,detail))
    body+='<h2>Project proposals</h2><p>All public project proposals remain unreviewed until an explicit operator decision. A future accepted proof must include a source, method, result, limitations and a dated review record. This release has zero accepted guest proposals. '+a("Open projects","/projects/")+'.</p>'
    (out/"index.html").write_bytes(page("SynaptProof V2 — versioned evidence","/proof/v2/",body))
    return m
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("old",type=Path);p.add_argument("manifest",type=Path);p.add_argument("out",type=Path);p.add_argument("--core-receipt",type=Path);p.add_argument("--projects-receipt",type=Path);x=p.parse_args()
    m=render(build(x.old,x.manifest,x.core_receipt,x.projects_receipt),x.out);print("PROOF_LEDGER_BUILT",json.dumps(m["counts"]),flush=True)
