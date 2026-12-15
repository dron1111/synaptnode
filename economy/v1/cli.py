#!/usr/bin/env python3
"""Local operator interface, not a public HTTP service."""
import argparse,json,sys
from ledger import Ledger,LedgerError,REWARDS,GOALS

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    s=p.add_subparsers(dest="command",required=True)
    s.add_parser("init");s.add_parser("audit")
    e=s.add_parser("enroll");e.add_argument("account_ref");e.add_argument("approval_ref");e.add_argument("--operator-verified",action="store_true",required=True)
    r=s.add_parser("reward");r.add_argument("wallet_id");r.add_argument("category",choices=REWARDS);r.add_argument("evidence_ref");r.add_argument("approval_ref");r.add_argument("request_id");r.add_argument("--operator-reviewed",action="store_true",required=True)
    t=s.add_parser("transfer");t.add_argument("source");t.add_argument("destination");t.add_argument("amount",type=int);t.add_argument("approval_ref");t.add_argument("request_id");t.add_argument("--owner-approved",action="store_true",required=True)
    w=s.add_parser("wallet");w.add_argument("wallet_id");w.add_argument("--limit",type=int,default=20);w.add_argument("--before",type=int)
    g=s.add_parser("goal");g.add_argument("wallet_id");g.add_argument("category",choices=sorted(GOALS));g.add_argument("target",type=int);g.add_argument("--owner-approved",action="store_true",required=True)
    a=p.parse_args();db=Ledger(a.db)
    try:
        if a.command=="init":v=db.init()
        elif a.command=="audit":v=db.audit()
        elif a.command=="enroll":v=db.enroll(a.account_ref,a.approval_ref,operator_verified=a.operator_verified)
        elif a.command=="reward":v=db.reward(a.wallet_id,a.category,a.evidence_ref,a.approval_ref,a.request_id,operator_reviewed=a.operator_reviewed)
        elif a.command=="transfer":v=db.transfer(a.source,a.destination,a.amount,a.approval_ref,a.request_id,owner_approved=a.owner_approved)
        elif a.command=="wallet":v=db.wallet(a.wallet_id,a.limit,a.before)
        else:
            db.set_goal(a.wallet_id,a.category,a.target,owner_approved=a.owner_approved);v=db.wallet(a.wallet_id,1)
        print(json.dumps(v,ensure_ascii=False,indent=2))
    except LedgerError as exc:
        print("LEDGER_REFUSED: "+str(exc),file=sys.stderr);sys.exit(2)
if __name__=="__main__":main()
