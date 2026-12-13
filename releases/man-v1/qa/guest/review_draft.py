"""Local-only review draft builder. Never publishes, approves, edits a DB or assigns credit."""
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
from public_reviews import PublicReviews
from review_format import digest
from passport_format import require

def build(view,claim_id,decision):
    require(isinstance(decision,dict) and set(decision)=={"claim_sha256","proposal_sha256","decision","reason","criteria"},"Exact review decision fields required")
    require(decision["decision"] in ("recommend_accept","request_revision","decline"),"Invalid recommendation")
    reason=decision["reason"];require(isinstance(reason,str) and 1<=len(reason.strip())<=1500,"Reason required")
    v=view.claim(claim_id);p=v["proposal"];c=v["claim"]
    require(decision["claim_sha256"]==c["attribution_sha256"] and decision["proposal_sha256"]==p["article_sha256"],"Reviewed bytes differ from visible records")
    rows=decision["criteria"]
    require(isinstance(rows,list) and len(rows)==len(p["criteria"]),"Review every project criterion")
    notes=[]
    for row,criterion in zip(rows,p["criteria"]):
        require(isinstance(row,dict) and set(row)=={"criterion","result","observation"} and row["criterion"]==criterion,"Criterion mismatch")
        require(row["result"] in ("met","not_met","uncertain") and isinstance(row["observation"],str) and 1<=len(row["observation"].strip())<=1000,"Explicit observation required")
        notes.append(criterion+" | "+row["result"]+" | "+row["observation"])
    recommended=decision["decision"]=="recommend_accept"
    require(not recommended or all(r["result"]=="met" for r in rows),"Acceptance requires explicit met observations for every criterion")
    draft={"format":"synapt-review-draft/1","status":"unpublished_operator_draft",
          "prepared_at":datetime.now(timezone.utc).isoformat(),"recommendation":decision["decision"],
          "decision_sha256":digest(decision),"proposal":p,"attribution":c,
          "operator_observations":rows,"reason":reason,
          "proof_review_candidate":None,"publication_required":True,"accepted_proof_ids":[],
          "notice":"This draft does not publish or confer credit. A separate operator-reviewed versioned proof release must recheck visible source records, authorship limitations, evidence, and attribution."}
    if recommended:
        require(all(len(s)<=1000 for s in notes),"Combined review criterion too long")
        draft["proof_review_candidate"]={"decision":"operator_reviewed","reviewer_role":"SynaptNode operator",
            "reason":reason,"proposal":{"project":p["project"],"id":p["id"],"public_record_sha256":p["article_sha256"],"criteria":notes}}
    return draft
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("guest_db",type=Path);parser.add_argument("claim_id")
    parser.add_argument("decision",type=Path);a=parser.parse_args()
    with a.decision.open("rb") as f:raw=f.read(65537)
    require(len(raw)<=65536,"Decision too large")
    v=build(PublicReviews(a.guest_db),a.claim_id,json.loads(raw))
    print(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=="__main__":main()
