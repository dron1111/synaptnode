#!/usr/bin/env python3
"""Operator-only aggregate of exact fixed MCP telemetry journal entries."""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import json
import re
import subprocess
from pathlib import Path
from mcp_telemetry import PREFIX, TOOLS, OUTCOMES, CLIENTS, BUCKETS

MAX_ROWS=50000
UNIT="synaptnode-discovery-mcp.service"
TOKEN=re.compile(r"^"+PREFIX+r" ([a-z_]+) ([a-z]+) ([a-z]+) ([a-z0-9]+)$")

def parse(message):
    if not isinstance(message,str):return None
    m=TOKEN.fullmatch(message)
    if not m:return None
    tool,outcome,client,bucket=m.groups()
    if tool not in TOOLS or outcome not in OUTCOMES or client not in CLIENTS or bucket not in BUCKETS:return None
    return tool,outcome,client,bucket

def collect(rows, lower, upper):
    counts=Counter();seen=0;bad=0;first=None;last=None
    for row in rows:
        seen+=1
        try:
            if row.get("_SYSTEMD_UNIT")!=UNIT:raise ValueError("Unexpected unit")
            ts=datetime.fromtimestamp(int(row["__REALTIME_TIMESTAMP"])/1e6,timezone.utc)
            fields=parse(row["MESSAGE"])
            if fields is None or not lower<=ts<=upper:raise ValueError("Invalid metric")
        except (ValueError,TypeError,KeyError,OverflowError):
            bad+=1;continue
        first=ts if first is None else min(first,ts)
        last=ts if last is None else max(last,ts)
        counts[fields]+=1
    tools={}
    for (tool,outcome,client,bucket),n in sorted(counts.items()):
        s=tools.setdefault(tool,{"total":0,"by_client":{},"by_outcome":{},"by_duration_bucket":{}})
        s["total"]+=n
        client_data=s["by_client"].setdefault(client,{"total":0,"outcomes":{},"duration_buckets":{}})
        client_data["total"]+=n
        for d,k in [(s["by_outcome"],outcome),(s["by_duration_bucket"],bucket),
                    (client_data["outcomes"],outcome),(client_data["duration_buckets"],bucket)]:
            d[k]=d.get(k,0)+n
    totals={c:sum(n for (_,_,label,_),n in counts.items() if label==c) for c in sorted(CLIENTS)}
    return {"format":"synapt-mcp-tool-metrics/1","measured_utc":upper.isoformat(),"requested_from_utc":lower.isoformat(),
            "observed_first_utc":first.isoformat() if first else None,"observed_last_utc":last.isoformat() if last else None,
            "events":sum(counts.values()),"test_events":totals["test"],"unlabelled_events":totals["unlabelled"],
            "unknown_context_events":totals["unknown"],"invalid_rows_ignored":bad,"row_cap_reached":seen>=MAX_ROWS,
            "tools":tools,"limitations":["Metrics start at installation; no backfill.",
              "Calls reaching the MCP tool handler only, not HTTP requests or client identities.",
              "Unlabelled is not proof of independent use; test marker is self-reported.",
              "Handler success does not prove delivery or use by a model.",
              "Journal retention, rate limits and the report row cap can reduce coverage."]}

def report(hours):
    if type(hours) is not int or not 1<=hours<=168:raise ValueError("Hours must be 1..168")
    now=datetime.now(timezone.utc);lower=now-timedelta(hours=hours)
    args=["journalctl","-u",UNIT,"--since",lower.strftime("%Y-%m-%d %H:%M:%S UTC"),"--until",now.strftime("%Y-%m-%d %H:%M:%S UTC"),
          "--grep","^"+PREFIX+" ","--lines",str(MAX_ROWS),"-o","json","--no-pager"]
    p=subprocess.run(args,capture_output=True,timeout=30)
    # journalctl returns 1 for no grep matches on some versions.
    if p.returncode!=0 and (p.returncode!=1 or p.stdout.strip() or p.stderr.strip()):
        raise RuntimeError("Metric journal query failed")
    if len(p.stdout)>32*1024*1024:raise RuntimeError("Metric output size limit")
    rows=[json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    return collect(rows,lower,now)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--hours",type=int,default=24);args=p.parse_args()
    print(json.dumps(report(args.hours),indent=2))
