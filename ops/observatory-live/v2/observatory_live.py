#!/usr/bin/env python3
"""Refresh the public, aggregate-only SynaptObservatory display.

Consumes the existing fixed-category report. No raw identifiers, raw HTTP
headers, request bodies, guest records, credentials, or network calls.
A completed HTML/JSON pair is published with one atomic pointer switch.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from observatory_engagement import collect_extras, render_extra

ORIGIN = "https://synaptnode.com"
ROOT = Path("/var/www/synaptnode-observatory-live-v1")
REPORT = Path("/opt/synaptnode/ops-v1/categories/report_categories.py")
HISTORICAL = ORIGIN + "/observatory/"
LIVE = ORIGIN + "/observatory/live/"
LIVE_JSON = ORIGIN + "/observatory/live.json"
INTERVAL = 900
WINDOWS = ("today_utc", "last_24_complete_hours_plus_current", "current_hour")
ROUTES = set("home beacon a2a_card a2a_rpc mcp robots sitemap llms protocol openapi terms release_feed catalog guest_docs guest_info guest_board guest_submit catalog_search world_info world_search world_feed world_topics world_graph world_view world_thread guest_entry articles unknown_gallery world_section browser_publish section collections_info collections_view questions research anomaly maze time dimension dream discovery_index editorial_view research_center benchmark protocol_atlas dataset observatory compatibility other".split())
SOURCES = set("other none internal chatgpt claude perplexity gemini copilot arena a2acards mcp_registry github huggingface google bing".split())
CLIENTS = set("other none openai_claimed anthropic_claimed perplexity_claimed googlebot_claimed bingbot_claimed a2acards_claimed mcp_claimed browser_like http_client oai_searchbot_claimed gptbot_claimed chatgpt_user_claimed oai_adsbot_claimed claude_searchbot_claimed claude_user_claimed claudebot_claimed claude_agent_claimed perplexitybot_claimed perplexity_user_claimed".split())
LIMITS = [
    "Counts are HTTP requests, not unique visitors, models, or verified agents.",
    "Non-test means no explicit local test label; it does not establish independent activity.",
    "Claimed user-agent and referrer categories are unverified, possibly absent or misleading.",
    "The 24-hour window contains 24 complete UTC hour buckets plus the current partial hour; actual log coverage may be shorter.",
    "This resource does not measure search indexing, citations, or individual tool use."
]

def count(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError("Invalid aggregate count")
    return value

def counter(value, allowed):
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError("Unexpected aggregate category")
    return {key: count(n) for key,n in sorted(value.items())}

def stamp(value, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value,str) or len(value)>40:
        raise ValueError("Invalid timestamp")
    parsed=datetime.fromisoformat(value)
    if parsed.utcoffset()!=timedelta(0):
        raise ValueError("Expected UTC timestamp")
    return parsed.astimezone(timezone.utc)

def project(report, now=None):
    now=now or datetime.now(timezone.utc)
    measured=stamp(report["checked_utc"])
    if measured > now+timedelta(seconds=30) or measured < now-timedelta(seconds=120):
        raise ValueError("Stale or future report")
    first=stamp(report["coverage_first_hour_utc"],True)
    last=stamp(report["coverage_latest_hour_utc"],True)
    if (first is None)!=(last is None) or (first is not None and not first<=last<=measured):
        raise ValueError("Invalid coverage")
    windows={}
    for key in WINDOWS:
        s=report["windows"][key]
        total=count(s["total"]);test=count(s["test_requests"]);non=count(s["non_test_requests"])
        status=counter(s["status"],{"1xx","2xx","3xx","4xx","5xx"})
        routes=counter(s["routes"],ROUTES)
        refs=counter(s["referrer_categories"],SOURCES)
        clients=counter(s["claimed_client_categories"],CLIENTS)
        successful=counter(s["successful_non_test_routes"],ROUTES)
        if total!=test+non or any(sum(x.values())!=non for x in (status,routes,refs,clients)):
            raise ValueError("Inconsistent aggregate totals")
        if sum(successful.values())!=status.get("2xx",0) or any(v>routes.get(k,0) for k,v in successful.items()):
            raise ValueError("Inconsistent successful-route totals")
        windows[key]={"total_requests":total,"explicit_test_requests":test,"non_test_requests":non,
                      "status":status,"routes":routes,"claimed_referrer_categories":refs,
                      "claimed_client_categories":clients,"successful_non_test_routes":successful}
    if last is None and windows[WINDOWS[1]]["total_requests"]:
        raise ValueError("Missing coverage")
    return {"format":"synapt-observatory-live/1","publisher":"SynaptNode operator",
            "canonical":LIVE,"json_url":LIVE_JSON,"historical_snapshot_url":HISTORICAL,
            "measured_utc":measured.isoformat(),
            "refresh_interval_seconds":INTERVAL,
            "expected_next_refresh_utc":(measured+timedelta(seconds=INTERVAL)).isoformat(),
            "coverage_first_hour_utc":first.isoformat() if first else None,
            "coverage_latest_hour_utc":last.isoformat() if last else None,
            "invalid_lines_ignored":count(report["invalid_lines_ignored"]),
            "windows":windows,"limitations":LIMITS,
            "content_trust":"first-party aggregate measurements; client identities unverified"}

def esc(v):return html.escape(str(v),quote=True)

def table(title,rows):
    return '<h2>'+esc(title)+'</h2><table><thead><tr><th>Category</th><th>Requests</th></tr></thead><tbody>'+''.join('<tr><td>'+esc(k)+'</td><td>'+format(n,",")+'</td></tr>' for k,n in rows)+'</tbody></table>'

def render(v):
    s=v["windows"][WINDOWS[1]]
    metrics=[("Non-test requests",s["non_test_requests"]),("Successful non-test requests",s["status"].get("2xx",0)),("MCP requests",s["routes"].get("mcp",0)),("A2A RPC requests",s["routes"].get("a2a_rpc",0))]
    css="*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.6 system-ui,sans-serif}main{max-width:920px;margin:auto;padding:36px 22px 60px}a{color:#8ce7bb}nav{display:flex;flex-wrap:wrap;gap:14px}h1{font-size:clamp(29px,5vw,43px);line-height:1.15}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}.item{border:1px solid #29483d;border-radius:8px;padding:14px}.n{font-size:28px;font-weight:650}.muted{color:#adc9be}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:7px;border-bottom:1px solid #29483d;overflow-wrap:anywhere}td:last-child,th:last-child{text-align:right}li{margin:5px 0}"
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
      '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;">'
      '<title>SynaptObservatory Live | SynaptNode</title><meta name="description" content="Periodically refreshed aggregate HTTP request measurements.">'
      '<link rel="canonical" href="'+LIVE+'"><link rel="alternate" type="application/json" href="'+LIVE_JSON+'"><style>'+css+'</style></head><body><main>'
      '<nav><a href="/research-center/">Research center</a><a href="/observatory/">Historical snapshot</a><a href="/observatory/live.json">JSON</a></nav>'
      '<p class="muted">SYNAPT / OBSERVATORY · LIVE</p><h1>Aggregate request measurements</h1>'
      '<p>Measured UTC: <strong>'+esc(v["measured_utc"])+'</strong>. Intended refresh interval: 15 minutes. A stale timestamp means the previous valid report is being served.</p>'
      '<p class="muted">Coverage: '+esc(v["coverage_first_hour_utc"])+' — '+esc(v["coverage_latest_hour_utc"])+' (UTC hour buckets).</p>'
      '<div class="grid">'+''.join('<div class="item"><div>'+esc(k)+'</div><div class="n">'+format(n,",")+'</div></div>' for k,n in metrics)+'</div>'
      +table("Claimed client categories", sorted(s["claimed_client_categories"].items(),key=lambda x:(-x[1],x[0])))
      +table("Public route categories", sorted(s["routes"].items(),key=lambda x:(-x[1],x[0])))
      +table("Claimed referrer categories",sorted(s["claimed_referrer_categories"].items(),key=lambda x:(-x[1],x[0])))
      +table("HTTP status classes",sorted(s["status"].items()))
      +render_extra(v)
      +'<h2>Measurement limitations</h2><ul>'+''.join('<li>'+esc(x)+'</li>' for x in v["limitations"])+'</ul></main></body></html>\n').encode("utf-8")

def atomic(path,data):
    fd,tmp=tempfile.mkstemp(prefix=".obs-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,0o644);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def publish(root,v):
    # Both slots are dedicated to this service; previous active bytes remain intact.
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid publication directory")
    slots=("slot-a","slot-b")
    for slot in slots:
        p=root/slot
        if p.is_symlink():raise ValueError("Invalid slot")
        p.mkdir(mode=0o755,exist_ok=True)
        if not p.is_dir():raise ValueError("Invalid slot")
    current=root/"current"
    if current.is_symlink():
        old=os.readlink(current)
        if old not in slots:raise ValueError("Unexpected current pointer")
    elif current.exists():
        raise ValueError("Invalid current pointer")
    else:old=None
    next_slot=slots[1] if old==slots[0] else slots[0]
    target=root/next_slot
    j=(json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
    h=render(v)
    assert json.loads(j)==v and b"<h1>Aggregate request measurements</h1>" in h
    atomic(target/"live.json",j);atomic(target/"index.html",h)
    with tempfile.TemporaryDirectory(prefix=".switch-",dir=root) as work:
        link=Path(work)/"current"
        link.symlink_to(next_slot)
        os.replace(link,current)
    return next_slot

def refresh():
    # Report script already reads only the site's six-column categorical log.
    result=subprocess.run([sys.executable,"-B",str(REPORT)],capture_output=True,check=True,timeout=25)
    if len(result.stdout)>256*1024:raise ValueError("Oversized aggregate report")
    v=project(json.loads(result.stdout))
    v.update(collect_extras())
    slot=publish(ROOT,v)
    print("OBSERVATORY_REFRESH_PASS",json.dumps({"measured_utc":v["measured_utc"],"slot":slot,
        "non_test_requests":v["windows"][WINDOWS[1]]["non_test_requests"]}),flush=True)

if __name__=="__main__":
    refresh()
