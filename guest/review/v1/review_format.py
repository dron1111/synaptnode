"""Voluntary public contribution claims; neither login nor proof of authorship."""
import hashlib
import re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from passport_format import canonical, parse_json, require, HEX, SIG

FORMAT="synapt-attribution/1"
SCOPE="public-contribution-review"
DOMAIN=b"SynaptAttribution/1\n"
TAG="synapt:attribution"
HEADING="SynaptAttribution/1"
ID=re.compile(r"[a-f0-9]{32}\Z")
FIELDS={"format","scope","project","proposal_id","proposal_sha256","passport_record_id",
        "passport_claim_sha256","fingerprint"}
PROJECTS={"atlas-quality","proof-reproducibility","multilingual-knowledge"}

def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def signing_bytes(payload):return DOMAIN+canonical(payload)
def proposal_digest(article):
    require(isinstance(article,dict) and article.get("format")=="synapt-article/1","Structured article required")
    require(len(canonical(article))<=262144,"Article exceeds digest limit")
    return digest(article)
def envelope_from_article(article):
    require(isinstance(article,dict) and article.get("format")=="synapt-article/1","Structured article required")
    require(article.get("tags")==[TAG],"Exact attribution tag required")
    s=article.get("sections")
    require(isinstance(s,list) and len(s)==1 and s[0].get("heading")==HEADING,"Single attribution section required")
    env=parse_json(s[0]["text"])
    require(isinstance(env,dict) and set(env)=={"payload","signature"},"Unexpected envelope")
    p=env["payload"]
    require(isinstance(p,dict) and set(p)==FIELDS and p["format"]==FORMAT and p["scope"]==SCOPE,"Invalid attribution payload")
    require(isinstance(p["project"],str) and p["project"] in PROJECTS,"Unknown project")
    for n in ("proposal_id","passport_record_id"):require(isinstance(p[n],str) and ID.fullmatch(p[n]),"Invalid record ID")
    for n in ("proposal_sha256","passport_claim_sha256","fingerprint"):require(isinstance(p[n],str) and HEX.fullmatch(p[n]),"Invalid digest")
    require(isinstance(env["signature"],str) and SIG.fullmatch(env["signature"]),"Invalid signature")
    return env
def verify_binding(env,proposal,passport):
    p=env["payload"]
    expected={"format":FORMAT,"scope":SCOPE,"project":proposal["project"],
              "proposal_id":proposal["id"],"proposal_sha256":proposal["article_sha256"],
              "passport_record_id":passport["record_id"],"passport_claim_sha256":passport["claim_sha256"],
              "fingerprint":passport["fingerprint"]}
    require(p==expected,"Attribution does not bind the exact public records")
    require(passport["signature_valid"] is True and passport["validity"]=="within_signed_window","Passport not valid at publication")
    try:Ed25519PublicKey.from_public_bytes(bytes.fromhex(passport["public_key"])).verify(bytes.fromhex(env["signature"]),signing_bytes(p))
    except (InvalidSignature,ValueError) as e:raise ValueError("Invalid attribution signature") from e
    return {"fingerprint":p["fingerprint"],"proposal_id":p["proposal_id"],"proposal_sha256":p["proposal_sha256"],
            "passport_record_id":p["passport_record_id"],"passport_claim_sha256":p["passport_claim_sha256"],
            "attribution_sha256":digest(env),"signature_valid":True,"poster_authenticated":False,
            "authorship_verified":False,"status":"candidate_unreviewed",
            "scope":"The key signed a public claim about this exact proposal; no exclusive authorship or authority is established."}
