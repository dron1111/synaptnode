"""Read the fixed-category log only. All user-supplied header values are discarded by Nginx."""
import gzip,json,re
from collections import Counter
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROUTES=set("home beacon a2a_card a2a_rpc mcp robots sitemap llms protocol openapi terms release_feed catalog guest_docs guest_info guest_board guest_submit catalog_search world_info world_search world_feed world_topics world_graph world_view world_thread guest_entry articles unknown_gallery world_section browser_publish section other".split())
SOURCES=set("other none internal chatgpt claude perplexity gemini copilot arena a2acards mcp_registry github huggingface google bing".split())
CLIENTS=set("other none test openai_claimed anthropic_claimed perplexity_claimed googlebot_claimed bingbot_claimed a2acards_claimed mcp_claimed browser_like http_client".split())
NAME=re.compile(r"synaptnode-categories[.]log(?:[.]\d+(?:[.]gz)?)?\Z")
def parse(line):
    fields=line.strip().split()
    if len(fields)!=6:return None
    h,r,m,s,ref,client=fields
    if r not in ROUTES or m not in ("GET","HEAD","POST","OTHER") or ref not in SOURCES or client not in CLIENTS:return None
    if not re.fullmatch(r"[1-5][0-9][0-9]",s):return None
    try:hour=datetime.strptime(h,"%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    except ValueError:return None
    return hour,r,m,int(s),ref,client
def collect(paths,now=None):
    now=now or datetime.now(timezone.utc)
    start=now.replace(hour=0,minute=0,second=0,microsecond=0)
    # This log uses hour buckets: the previous 24 complete hour buckets plus current partial hour.
    cutoff=now.replace(minute=0,second=0,microsecond=0)-timedelta(hours=24)
    periods={"today_utc":start,"last_24_complete_hours_plus_current":cutoff,"current_hour":now.replace(minute=0,second=0,microsecond=0)}
    state={k:{"total":0,"test_requests":0,"non_test_requests":0,"status":Counter(),"routes":Counter(),"referrer_categories":Counter(),"claimed_client_categories":Counter(),"successful_non_test_routes":Counter()} for k in periods}
    invalid=0;first=None;latest=None
    for p in paths:
        if p.is_symlink() or not p.is_file():continue
        with (gzip.open if p.suffix==".gz" else open)(p,"rt",encoding="utf-8",errors="replace") as f:
            for line in f:
                row=parse(line)
                if row is None:invalid+=1;continue
                h,r,m,status,ref,client=row
                if h>now:continue
                first=h if first is None else min(first,h)
                latest=h if latest is None else max(latest,h)
                for k,lower in periods.items():
                    if h<lower:continue
                    s=state[k];s["total"]+=1
                    if client=="test":s["test_requests"]+=1;continue
                    s["non_test_requests"]+=1;s["status"][str(status//100)+"xx"]+=1
                    s["routes"][r]+=1;s["referrer_categories"][ref]+=1;s["claimed_client_categories"][client]+=1
                    if 200<=status<300:s["successful_non_test_routes"][r]+=1
    return {"checked_utc":now.isoformat(),"coverage_first_hour_utc":first.isoformat() if first else None,
            "coverage_latest_hour_utc":latest.isoformat() if latest else None,"invalid_lines_ignored":invalid,
            "windows":state,"limits":"Request counts only, not unique visitors or verified agents. Referrer and user-agent categories are self-reported and may be absent or misleading. Historical raw-log data is not backfilled."}
if __name__=="__main__":
    p=Path("/var/log/nginx")
    print(json.dumps(collect(sorted(x for x in p.glob("synaptnode-categories.log*") if NAME.fullmatch(x.name))),indent=2))
