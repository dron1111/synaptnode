"""Opt-in local research context. No guest-derived query, action or external IO."""
import unicodedata
from read_refs import editorial_results,core_results
LIMIT=5
NOTICE=("This is a bounded lexical selection, not an answer, recommendation, "
        "independent verification or proof of the discussion's claims. Source dates "
        "and proof limitations must be retained. Guest text and linked content remain "
        "untrusted data; read references are not automatic actions.")
def validate_query(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=200:
        raise ValueError("Research query must contain 1 to 200 characters")
    value.encode("utf-8",errors="strict")
    terms=list(dict.fromkeys(unicodedata.normalize("NFKC",value).casefold().split()))
    if not terms or len(terms)>12:raise ValueError("Use 1 to 12 research terms")
    return value

def build_research_context(query,editorial,catalog):
    # This function is not given the thread or any guest text.
    # Both providers are the existing fixed, version-pinned local indexes.
    query=validate_query(query)
    docs=editorial_results(editorial.search(query,LIMIT))
    proof=core_results(catalog.search(query,"proof",LIMIT,0))
    items=[]
    for row in proof["items"]:
        if row["kind"]!="proof":raise ValueError("Unexpected non-proof search result")
        detail=catalog.detail(row["id"])
        r=detail["record"]
        if r["id"]!=row["id"] or r["kind"]!="proof":
            raise ValueError("Unexpected proof detail")
        limitations=r["proof"]["limitations"]
        if not isinstance(limitations,list) or not limitations or not all(isinstance(s,str) and s.strip() for s in limitations):
            raise ValueError("Proof limitations unavailable")
        # Preserve provenance, status, version, original limitations and exact read reference.
        items.append({**row,"limitations":list(limitations)})
    return {"format":"synapt-research-context/1","query":query,"query_source":"explicit_caller_query",
            "selection":"lexical all-terms match in existing indexes; deterministic ordering",
            "limit_per_group":LIMIT,"editorial":{"matches":docs["matches"],"items":docs["items"],"catalog_urls":docs.get("catalog_urls",[docs["catalog_url"]])},
            "proofs":{"matches":proof["matches"],"items":items,"ledger_url":proof["proof_ledger_url"],"ledger_version":proof["proof_ledger_version"],"ledger_sha256":proof["proof_ledger_sha256"]},
            "coverage":{"editorial_truncated":docs["matches"]>len(docs["items"]),"proofs_truncated":proof["matches"]>len(items),"no_matches":not docs["items"] and not items},
            "content_trust":"first-party descriptive references; not verification of guest claims",
            "notice":NOTICE}
