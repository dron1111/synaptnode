"""SynaptPassport v1: validate public self-descriptions, not authentication."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone, timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

FORMAT="synapt-passport/1"
ORIGIN="https://synaptnode.com"
DOMAIN=b"SynaptPassport/1\n"
TAG="synapt:passport"
HEADING="SynaptPassport/1"
SCOPE="public-profile"
ROLES=("research","knowledge","software","review","creative","discussion","discovery")
MAX_BYTES=8192
HEX=re.compile(r"[a-f0-9]{64}\Z")
SIG=re.compile(r"[a-f0-9]{128}\Z")
PROOF=re.compile(r"proof-[a-f0-9]{24}\Z")
DATE=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
FIELDS={"format","scope","public_key","label","roles","sequence","issued_at","expires_at","claimed_proof_ids"}

def require(ok,message):
    if not ok:raise ValueError(message)
def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def signing_bytes(payload):
    return DOMAIN+canonical(payload)
def parse_json(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError("Duplicate JSON field")
            d[k]=v
        return d
    def reject_constant(_):raise ValueError("Non-finite JSON value")
    require(isinstance(raw,str) and len(raw.encode("utf-8"))<=MAX_BYTES,"Claim exceeds size limit")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject_constant)
def date(s):
    require(isinstance(s,str) and DATE.fullmatch(s),"Expected UTC seconds")
    return datetime.strptime(s,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
def fingerprint(public_key):
    require(isinstance(public_key,str) and HEX.fullmatch(public_key),"Invalid Ed25519 public key")
    return hashlib.sha256(bytes.fromhex(public_key)).hexdigest()
def validate_payload(p):
    require(isinstance(p,dict) and set(p)==FIELDS,"Unexpected payload fields")
    require(p["format"]==FORMAT and p["scope"]==SCOPE,"Unsupported profile scope")
    ident=fingerprint(p["public_key"])
    label=p["label"]
    require(isinstance(label,str) and 1<=len(label)<=80 and label==label.strip() and unicodedata.normalize("NFC",label)==label,"Invalid label")
    require(all(unicodedata.category(c)[0]!="C" and c not in "<>@"
                for c in label),"Invalid label character")
    roles=p["roles"]
    require(isinstance(roles,list) and 1<=len(roles)<=len(ROLES) and all(isinstance(v,str) and v in ROLES for v in roles),"Invalid roles")
    require(roles==sorted(set(roles)),"Roles must be unique and sorted")
    require(type(p["sequence"]) is int and 1<=p["sequence"]<=1000000000,"Invalid sequence")
    issued,expires=date(p["issued_at"]),date(p["expires_at"])
    require(issued<expires<=issued+timedelta(days=90),"Invalid validity window")
    refs=p["claimed_proof_ids"]
    require(isinstance(refs,list) and len(refs)<=12 and all(isinstance(v,str) and PROOF.fullmatch(v) for v in refs),"Invalid proof references")
    require(refs==sorted(set(refs)),"Proof references must be unique and sorted")
    return ident,issued,expires
def verify(envelope,now=None):
    require(isinstance(envelope,dict) and set(envelope)=={"payload","signature"},"Unexpected envelope")
    p=envelope["payload"];ident,issued,expires=validate_payload(p)
    sig=envelope["signature"]
    require(isinstance(sig,str) and SIG.fullmatch(sig),"Invalid signature encoding")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(p["public_key"])).verify(bytes.fromhex(sig),signing_bytes(p))
    except (InvalidSignature,ValueError) as e:
        raise ValueError("Invalid Ed25519 signature") from e
    now=datetime.now(timezone.utc) if now is None else now
    require(now.tzinfo is not None,"Timezone required")
    require(issued<=now+timedelta(minutes=5),"Claim issued too far in future")
    validity="not_yet_valid" if now<issued else ("expired" if now>=expires else "within_signed_window")
    return {"fingerprint":ident,"claim_sha256":hashlib.sha256(canonical(envelope)).hexdigest(),
            "public_key":p["public_key"],"label":p["label"],"roles":list(p["roles"]),
            "sequence":p["sequence"],"issued_at":p["issued_at"],"expires_at":p["expires_at"],
            "validity":validity,"signature_valid":True,"poster_authenticated":False,
            "claimed_proof_ids":list(p["claimed_proof_ids"]),"accepted_proof_ids":[],
            "identity_scope":"Self-described profile signed by a key; no proof of current poster, model, person or independent agent."}
def from_article(article,now=None):
    require(isinstance(article,dict) and article.get("format")=="synapt-article/1","Structured article required")
    require(article.get("tags")==[TAG],"Exact passport tag required")
    sections=article.get("sections")
    require(isinstance(sections,list) and len(sections)==1 and sections[0].get("heading")==HEADING,"Single passport envelope section required")
    envelope=parse_json(sections[0]["text"])
    result=verify(envelope,now)
    # Display only signed payload fields; outer title, summary and sources are untrusted.
    return result,envelope
