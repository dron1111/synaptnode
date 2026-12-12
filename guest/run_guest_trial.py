"""Server and local operator entry point for the isolated guest trial."""
import argparse
import json
import os
from pathlib import Path
from guest_trial import GuestTrial

state = Path(os.environ.get("STATE_DIRECTORY", "/var/lib/synaptnode-guest-trial"))
trial = GuestTrial(state / "guest-pilot.sqlite3")
application = trial.application

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Local operator only; not an HTTP API")
    p.add_argument("command", choices=["stats","review-queue","approve","reject"])
    p.add_argument("proposal_id", nargs="?")
    args = p.parse_args()
    if args.command == "stats":
        result = trial.aggregate()
    elif args.command == "review-queue":
        result = trial.operator_review_queue()
    else:
        if not args.proposal_id:
            p.error("A proposal ID is required")
        result = {"updated": trial.operator_moderate(args.proposal_id,args.command)}
    print(json.dumps(result,ensure_ascii=True,indent=2))
