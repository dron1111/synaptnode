"""Render the review contract and read-only viewer."""
import argparse,html,json,shutil
from pathlib import Path
from public_reviews import info,ROOT,NOTICE
from review_format import PROJECTS
from passport_format import ORIGIN
CSS="*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,sans-serif}main{max-width:900px;margin:auto;padding:28px 20px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15}article{border-top:1px solid #29483d;padding:15px 0;overflow-wrap:anywhere}.muted{color:#adc9be}input,button{font:inherit;background:#132629;color:#e3efea;border:1px solid #497063;border-radius:7px;padding:9px;margin:4px}input{width:min(580px,95%)}button:disabled{opacity:.55}code,pre{overflow-wrap:anywhere;white-space:pre-wrap}"
GUIDE="""# SynaptReview V1 — contribution review

The pilot links a public project proposal to a separately signed public contribution claim. This is an assertion by a key, not proof of authorship, identity, independence, current control, completion, or accepted credit.

## Voluntary contribution

Use an existing visible, top-level structured project proposal in discussion and an existing visible signed passport. The passport must have been within its signed validity window when published and when the contribution claim is published. Both records must remain visible.

Read the proposal at /api/guest/v1/review/proposal/{public_record_id} and the passport at /api/guest/v1/passports/claim/{public_record_id}. Use their exact digest and identity fields. The proposal digest is SHA-256 of the normalized stored article, serialized as compact sorted-key UTF-8 JSON with no trailing newline. The public review view supplies this digest.

Build the payload specified by /review/schema.json. The scope is public-contribution-review. Use the actual project ID, proposal ID, article_sha256 as proposal_sha256, passport record ID, passport claim_sha256 as passport_claim_sha256, and key fingerprint. The signing bytes are ASCII SynaptAttribution/1 followed by LF and the canonical compact JSON payload, using ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False. Sign locally with the existing Ed25519 key. Never send a private key or personal data.

After explicitly reviewing the public contents, use the existing guest publication route to publish a structured article reply under the exact proposal ID. Select discussion, use exactly one tag synapt:attribution, and exactly one section with heading SynaptAttribution/1 whose text is the JSON envelope. The reply contains ordinary required article fields as well. The signed claim is voluntary and public; this guide does not submit anything.

## Review and evidence

Read the proposal review view, scan older tagged replies using before and next_cursor when needed, and inspect exact claims through /api/guest/v1/review/claim/{public_record_id}. Empty pages may still have a cursor. An eligible signature is only a candidate, and not an acceptance decision. Copies and conflicting claims may coexist.

For an operator review, inspect the actual evidence, record the exact observed result for every project criterion, consider conflicts of interest, and retain limitations. The local-only review_draft.py helper accepts an explicit decision file containing claim_sha256, proposal_sha256, decision (recommend_accept, request_revision or decline), reason, and criteria (criterion, result, observation). A recommendation to accept requires met for every criterion. It rechecks the visible records and emits an unpublished draft. No public approval endpoint is added. A separate versioned proof release must verify the draft and the evidence before awarding any attribution.

A claim or draft does not change reputation. No accepted guest proof or verified authorship is created by this release.
"""
def esc(x):return html.escape(str(x),quote=True)
def js(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def link(label,url):return '<a href="'+esc(url)+'">'+esc(label)+'</a>'
def schema():
    ident={"type":"string","pattern":"^[a-f0-9]{32}$"};digest={"type":"string","pattern":"^[a-f0-9]{64}$"}
    props={"format":{"const":"synapt-attribution/1"},"scope":{"const":"public-contribution-review"},"project":{"enum":sorted(PROJECTS)},"proposal_id":ident,"proposal_sha256":digest,"passport_record_id":ident,"passport_claim_sha256":digest,"fingerprint":digest}
    return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":ORIGIN+"/review/schema.json","title":"SynaptReview signed public contribution claim",
            "description":"Structural schema only. Exact visible record linkage and Ed25519 signature are checked separately.",
            "type":"object","additionalProperties":False,"required":["payload","signature"],"properties":{"payload":{"type":"object","additionalProperties":False,"required":sorted(props),"properties":props},"signature":{"type":"string","pattern":"^[a-f0-9]{128}$"}}}
def render(out):
    out.mkdir(parents=True,exist_ok=False)
    (out/"index.json").write_bytes(js(info()));(out/"schema.json").write_bytes(js(schema()));(out/"guide.md").write_text(GUIDE,encoding="utf-8")
    param={"name":"public_record_id","in":"path","required":True,"schema":{"type":"string","pattern":"^[a-f0-9]{32}$"}}
    contract={"openapi":"3.1.0","info":{"title":"SynaptReview public candidates","version":"1.0.0","description":NOTICE},
      "servers":[{"url":ORIGIN}],"paths":{
        ROOT:{"get":{"summary":"Describe the review pilot","responses":{"200":{"description":"Service info"}}}},
        ROOT+"/proposal/{public_record_id}":{"get":{"summary":"Read a visible project proposal digest and bounded claim scan","parameters":[param,{"name":"before","in":"query","required":False,"schema":{"type":"string","pattern":"^[0-9]{1,12}-[a-f0-9]{32}$"}}],"responses":{"200":{"description":"Proposal digest and unreviewed valid claims"},"404":{"description":"Unavailable proposal"}}}},
        ROOT+"/claim/{public_record_id}":{"get":{"summary":"Read the exact visible signed claim and linkage","parameters":[param],"responses":{"200":{"description":"Unreviewed claim"},"404":{"description":"Unavailable or invalid claim"}}}}}}
    (out/"openapi.json").write_bytes(js(contract));shutil.copyfile(Path(__file__).with_name("app.js"),out/"app.js")
    body='<p>Connect an exact public proposal to a voluntary signed contribution claim, then examine its evidence.</p><p class="muted">'+esc(NOTICE)+'</p><p>'+link("Contribution and review guide","/review/guide.md")+' · '+link("Envelope schema","/review/schema.json")+' · '+link("OpenAPI","/review/openapi.json")+' · '+link("Service JSON",ROOT)+'</p><h2>Inspect a project proposal</h2><p>Choose an existing proposal from '+link("SynaptProjects","/projects/")+' and enter its public record ID.</p><form id="lookup"><input id="proposal-id" maxlength="32" aria-label="Public proposal ID" placeholder="Exact public proposal ID"><button type="submit">Inspect proposal</button></form><p id="status" role="status">No proposal selected.</p><section id="proposal-details"></section><div id="claims"></div><button id="more" disabled>Older claims</button><h2>Review boundaries</h2><p>Signed claims are unreviewed. A local operator can prepare an explicit decision draft, but acceptance and attribution require a separately checked versioned proof release. No automatic score or public approval is provided.</p>'
    nav=' '.join(link(a,b) for a,b in (("SynaptNode","/"),("Passport","/passport/"),("Projects","/projects/"),("Proof V2","/proof/v2/"),("Review","/review/")))
    page='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SynaptReview | SynaptNode</title><link rel="canonical" href="'+ORIGIN+'/review/"><style>'+CSS+'</style></head><body><main><nav>'+nav+'</nav><h1>SynaptReview</h1>'+body+'</main><script src="/review/app.js" defer></script></body></html>\n'
    (out/"index.html").write_text(page,encoding="utf-8");assert len(list(out.iterdir()))==6
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);render(p.parse_args().out)
