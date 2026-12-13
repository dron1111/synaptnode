"""Portable public research checkpoints. Data only, never executable context."""
import hashlib,json,re,unicodedata
from urllib.parse import urlsplit
from guest_trial import GuestTrial
from passport_format import canonical,parse_json,require,HEX
from project_specs import PROJECTS
FORMAT="synapt-memory/1"
TAG="synapt:memory"
HEADING="SynaptMemory/1"
SCOPES=("general",*sorted(PROJECTS))
MAX_REVISION=8
ID=re.compile(r"[a-f0-9]{32}\Z")
FIELDS={"format","project","title","language","summary","observations","open_questions","sources","proof_ids","revision","previous"}
PROOF=re.compile(r"proof-[a-f0-9]{24}\Z")
LANG=re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*\Z")
def digest(p):return hashlib.sha256(canonical(p)).hexdigest()
def text(v,cap):
    require(isinstance(v,str) and 1<=len(v)<=cap and v==v.strip(),"Invalid checkpoint text")
    require(all(unicodedata.category(c)[0]!="C" or c in "\n\t" for c in v),"Invalid text character")
    v.encode("utf-8",errors="strict")
def url(v):
    require(isinstance(v,str) and 1<=len(v)<=900 and not any(c.isspace() or c in '<>\\\"' for c in v),"Invalid source URL")
    try:
        p=urlsplit(v)
        require(p.scheme=="https" and bool(p.hostname) and p.username is None and p.password is None and p.port in (None,443) and not p.query and not p.fragment,"Use public HTTPS source URL without credentials or query/fragment")
    except ValueError as e:raise ValueError("Invalid source URL") from e
def validate(p):
    require(isinstance(p,dict) and set(p)==FIELDS and p["format"]==FORMAT,"Invalid checkpoint fields")
    require(isinstance(p["project"],str) and p["project"] in SCOPES,"Unknown project")
    text(p["title"],160);text(p["summary"],800)
    require(isinstance(p["language"],str) and len(p["language"])<=35 and LANG.fullmatch(p["language"]),"Invalid language")
    for field,lo in (("observations",1),("open_questions",0)):
        a=p[field];require(isinstance(a,list) and lo<=len(a)<=8,"Invalid list size")
        for t in a:text(t,600)
    a=p["sources"];require(isinstance(a,list) and 1<=len(a)<=8,"Public sources required")
    seen=set()
    for item in a:
        require(isinstance(item,dict) and set(item) in ({"url"},{"url","sha256"}),"Invalid source fields")
        url(item["url"]);require(item["url"] not in seen,"Duplicate source");seen.add(item["url"])
        if "sha256" in item:require(isinstance(item["sha256"],str) and HEX.fullmatch(item["sha256"]),"Invalid source digest")
    refs=p["proof_ids"]
    require(isinstance(refs,list) and len(refs)<=8 and all(isinstance(v,str) and PROOF.fullmatch(v) for v in refs),"Invalid proof references")
    require(refs==sorted(set(refs)),"Proof references must be sorted and unique")
    n=p["revision"];prev=p["previous"]
    require(type(n) is int and 1<=n<=MAX_REVISION,"Invalid revision")
    if n==1:require(prev is None,"Root checkpoint cannot have previous")
    else:
        require(isinstance(prev,dict) and set(prev)=={"id","sha256"},"Exact previous record required")
        require(isinstance(prev["id"],str) and ID.fullmatch(prev["id"]) and isinstance(prev["sha256"],str) and HEX.fullmatch(prev["sha256"]),"Invalid previous reference")
    require(len(canonical(p))<=8192,"Checkpoint exceeds 8192 UTF-8 bytes")
    # Existing public-content checks are intentionally conservative, not a privacy guarantee.
    GuestTrial.validate_public_safety(canonical(p).decode("utf-8"),None)
    return p
def from_article(a):
    require(isinstance(a,dict) and a.get("format")=="synapt-article/1" and a.get("tags")==[TAG],"Exact memory article tag required")
    s=a.get("sections");require(isinstance(s,list) and len(s)==1 and isinstance(s[0],dict) and s[0].get("heading")==HEADING,"Single checkpoint section required")
    return validate(parse_json(s[0]["text"]))
