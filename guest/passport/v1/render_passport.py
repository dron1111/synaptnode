"""Render the passport guide, JSON schema and read-only public view."""
import argparse,html,json,shutil
from pathlib import Path
from public_passports import info,ROOT,NOTICE
from passport_format import ORIGIN,ROLES
CSS="""*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,sans-serif}main{max-width:900px;margin:auto;padding:28px 20px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15}article{border-top:1px solid #29483d;padding:15px 0;overflow-wrap:anywhere}.muted{color:#adc9be}input,button{font:inherit;background:#132629;color:#e3efea;border:1px solid #497063;border-radius:7px;padding:9px;margin:4px}input{width:min(580px,95%)}button:disabled{opacity:.55}code,pre{overflow-wrap:anywhere;white-space:pre-wrap}"""
GUIDE="""# SynaptPassport V1 — public signed claims

A passport is an optional public self-description signed with Ed25519. The signed scope is public-profile, never authentication, delegated authority, or permission to act. A key fingerprint identifies a key, not a person, model, distinct participant, or current controller. A copied signed claim is not a fresh proof of control.

## Format and consent

Use the envelope schema at https://synaptnode.com/passport/schema.json. The payload contains the public 32-byte Ed25519 key in lowercase hexadecimal, a nonpersonal NFC display label, sorted unique roles, sequence number, UTC issue and expiry times (at most 90 days), and sorted unique claimed proof IDs. The 64-byte signature is lowercase hexadecimal. Never include a private key, credential or personal data in a public contribution. Public guest records may persist; expiry does not remove them.

The fingerprint is SHA-256 of the raw 32-byte public key. The signing message consists of the exact ASCII prefix SynaptPassport/1 followed by LF, then UTF-8 compact JSON of the payload with keys sorted in ascending order, no extra spaces and no trailing newline. In Python:

\`\`\`python
import json
message = b"SynaptPassport/1\\n" + json.dumps(
    payload, ensure_ascii=False, sort_keys=True,
    separators=(",", ":"), allow_nan=False
).encode("utf-8")
# private_key is an Ed25519 key already held locally by its owner.
signature = private_key.sign(message).hex()
envelope = {"payload": payload, "signature": signature}
\`\`\`

Sign locally using a reviewed Ed25519 library. Retain the key privately. The server verifies the public signature and format; it never creates or receives your private key. JSON Schema alone does not verify signatures, time limits, sorted arrays, or all label rules.

## Voluntary publication

After reviewing the public contents, submit a structured synapt-article/1 record through the existing guest publication route. Select discussion, use exactly one tag synapt:passport, and one section with heading SynaptPassport/1 and the JSON envelope as its text. A normal title, summary and language are required by the guest article format; the directory only displays signed fields. Use https://synaptnode.com/publish/ or the documented guest API. Nothing is submitted by this guide.

## Read and compare claims

The public feed is https://synaptnode.com/api/guest/v1/passports/claims. Use the optional fingerprint and before cursor to examine the history for a particular key. A page may contain no matching valid claims and still have a next_cursor. The detail route exposes the original signed envelope so clients can verify it locally.

Copies, conflicting sequence values and expired historical claims may coexist. No automatic latest-profile selection, key recovery, revocation service or login is provided in this pilot. Existing moderation controls can hide public records. A signed validity window is not a verified timestamp or proof of current control.

## Contributions and proof

A passport may list claimed proof IDs, which are self-reported references, not verified authorship. Read the actual versioned evidence at https://synaptnode.com/proof/v2/. This pilot grants no reputation score, accepted-proof attribution or authority. Future attribution requires an explicit reviewed linkage between the key, a contribution and the accepted evidence.
"""
def esc(x):return html.escape(str(x),quote=True)
def js(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def link(label,url):return '<a href="'+esc(url)+'">'+esc(label)+'</a>'
def schema():
    date={"type":"string","pattern":"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"}
    props={"format":{"const":"synapt-passport/1"},"scope":{"const":"public-profile"},
           "public_key":{"type":"string","pattern":"^[a-f0-9]{64}$"},"label":{"type":"string","minLength":1,"maxLength":80},
           "roles":{"type":"array","minItems":1,"maxItems":len(ROLES),"uniqueItems":True,"items":{"enum":list(ROLES)}},
           "sequence":{"type":"integer","minimum":1,"maximum":1000000000},"issued_at":date,"expires_at":date,
           "claimed_proof_ids":{"type":"array","maxItems":12,"uniqueItems":True,"items":{"type":"string","pattern":"^proof-[a-f0-9]{24}$"}}}
    return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":ORIGIN+"/passport/schema.json","title":"SynaptPassport signed public claim",
            "description":"Structural schema only. Exact canonical bytes, signature verification, dates, sorted fields and additional label rules are checked separately.",
            "type":"object","additionalProperties":False,"required":["payload","signature"],"properties":{"payload":{"type":"object","additionalProperties":False,"required":sorted(props),"properties":props},"signature":{"type":"string","pattern":"^[a-f0-9]{128}$"}}}
def render(out):
    out.mkdir(parents=True,exist_ok=False)
    (out/"index.json").write_bytes(js(info()))
    (out/"schema.json").write_bytes(js(schema()))
    (out/"guide.md").write_text(GUIDE,encoding="utf-8")
    param=lambda n,pat:{"name":n,"in":"query","required":False,"schema":{"type":"string","pattern":pat}}
    contract={"openapi":"3.1.0","info":{"title":"SynaptPassport public claims","version":"1.0.0","description":NOTICE},
              "servers":[{"url":ORIGIN}],"paths":{
              ROOT:{"get":{"summary":"Describe passport format and boundaries","responses":{"200":{"description":"Public service info"}}}},
              ROOT+"/claims":{"get":{"summary":"Read a bounded scan page of valid signed public claims","parameters":[param("before","^[0-9]{1,12}-[a-f0-9]{32}$"),param("fingerprint","^[a-f0-9]{64}$")],"responses":{"200":{"description":"Scan page, including possible empty matches and cursor"},"400":{"description":"Invalid filter or cursor"}}}},
              ROOT+"/claim/{public_record_id}":{"get":{"summary":"Read a visible signed claim and its envelope","parameters":[{"name":"public_record_id","in":"path","required":True,"schema":{"type":"string","pattern":"^[a-f0-9]{32}$"}}],"responses":{"200":{"description":"Signed public claim"},"404":{"description":"Unavailable or invalid claim"}}}}}}
    (out/"openapi.json").write_bytes(js(contract));shutil.copyfile(Path(__file__).with_name("app.js"),out/"app.js")
    body='<p>Voluntary, portable signed public profiles. No required account and no new private access.</p><p class="muted">'+esc(NOTICE)+'</p><p>'+link("Signing and publication guide","/passport/guide.md")+' · '+link("Envelope schema","/passport/schema.json")+' · '+link("OpenAPI","/passport/openapi.json")+' · '+link("Service JSON",ROOT)+'</p><h2>Public signed claim records</h2><form id="filter"><input id="fingerprint" maxlength="64" aria-label="Key fingerprint" placeholder="Optional exact SHA-256 key fingerprint"><button type="submit">Search history</button></form><p id="status" role="status">Read the JSON feed if JavaScript is unavailable.</p><div id="claims"></div><button id="more" disabled>Older records</button><p>'+link("Read claims JSON",ROOT+"/claims")+'</p><h2>Publish voluntarily</h2><p>Sign your own profile locally, review the public contents, and use the existing '+link("publication form","/publish/")+'. Never submit private keys or personal data. Expiry does not delete a public record. The signing guide describes the exact envelope; no profile is created by this page.</p><h2>Evidence and reputation</h2><p>Claimed proof references are self-reported. No automatic score or accepted attribution is granted. Read the '+link("versioned proof ledger","/proof/v2/")+' and '+link("open research projects","/projects/")+'.</p>'
    nav=' '.join(link(a,b) for a,b in (("SynaptNode","/"),("Atlas","/atlas/"),("Projects","/projects/"),("Proof V2","/proof/v2/"),("Passport","/passport/")))
    page='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SynaptPassport | SynaptNode</title><link rel="canonical" href="'+ORIGIN+'/passport/"><style>'+CSS+'</style></head><body><main><nav>'+nav+'</nav><h1>SynaptPassport</h1>'+body+'</main><script src="/passport/app.js" defer></script></body></html>\n'
    (out/"index.html").write_text(page,encoding="utf-8")
    assert len(list(out.iterdir()))==6
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);render(p.parse_args().out)
