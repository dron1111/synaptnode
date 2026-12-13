"""Aggregate-only integration of crawler and MCP telemetry into Observatory Live.

The published schema contains fixed categories and counts, never request-level
data, raw addresses, tool arguments, exception text or individual identities.
The two measurement windows are intentionally independent.
"""
import html
import json
import subprocess
from datetime import datetime, timedelta, timezone

CRAWLER_CMD = ("/usr/bin/python3", "-B", "/opt/synaptnode/ops-v1/crawler-verify-v1/crawler_verify.py", "--report", "24")
MCP_CMD = ("/opt/synaptnode/mcp-discovery/venv/bin/python", "-B", "/opt/synaptnode/mcp-discovery/report_mcp_telemetry.py", "--hours", "24")
CLAIMS = {
    "oai_searchbot_claimed": "range_match", "gptbot_claimed": "range_match",
    "chatgpt_user_claimed": "range_match", "oai_adsbot_claimed": "range_match",
    "claude_searchbot_claimed": "provider_range_match", "claude_user_claimed": "provider_range_match",
    "claudebot_claimed": "provider_range_match", "googlebot_claimed": "provider_range_match",
    "perplexitybot_claimed": "range_match", "perplexity_user_claimed": "range_match",
    "anthropic_claimed": "unsupported", "bingbot_claimed": "unsupported", "claude_agent_claimed": "unsupported",
}
CRAWLER_OUTCOMES = ("range_match", "provider_range_match", "no_match", "source_unavailable", "unsupported")
SOURCE_NAMES = ("oai_search", "oai_train", "oai_user", "oai_ads", "anthropic", "google", "perplexity_search", "perplexity_user")
TOOLS = (
    "get_service_description", "get_public_links", "get_public_release_feed",
    "search_editorial_knowledge", "get_editorial_article", "search_public_records",
    "get_public_record", "get_public_thread", "list_public_questions",
    "search_benchmark_results", "compare_protocols", "get_research_dataset",
    "get_observatory_snapshot", "get_compatibility_report", "search_synapt", "get_synapt_record", "unknown",
)
CLIENTS = ("test", "unlabelled", "unknown")
OUTCOMES = ("ok", "error", "interrupted", "unknown")
CRAWLER_LIMIT = "Range matches describe network origin, not authenticated bot or model identities. No match is not proof of spoofing. Historical requests were not backfilled."
MCP_LIMIT = "Counts describe calls reaching a tool handler, not HTTP requests or distinct clients. Unlabelled does not prove independent use. Handler success does not prove response delivery or model adoption."
SEPARATION = "Crawler requests and tool events are independent observations with different coverage. They are not a tracked conversion funnel, and cannot be linked to individuals."

def count(n):
    if type(n) is not int or not 0 <= n <= 10**12:
        raise ValueError("Invalid count")
    return n

def counters(value, allowed):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError("Unexpected category")
    return {k: count(v) for k,v in value.items()}

def stamp(value, optional=False, hourly=False):
    if value is None and optional:
        return None
    if not isinstance(value,str) or len(value)>40:
        raise ValueError("Invalid timestamp")
    parsed=datetime.fromisoformat(value)
    if parsed.utcoffset()!=timedelta(0):
        raise ValueError("Expected UTC")
    parsed=parsed.astimezone(timezone.utc)
    if hourly:
        parsed=parsed.replace(minute=0,second=0,microsecond=0)
    return parsed.isoformat()

def measurement(v, now):
    t=datetime.fromisoformat(stamp(v))
    if not now-timedelta(seconds=120)<=t<=now+timedelta(seconds=30):
        raise ValueError("Unexpected measurement age")
    return t.isoformat()

def coverage(first,last,measured):
    a=stamp(first,True,True)
    b=stamp(last,True,True)
    if (a is None)!=(b is None) or (a is not None and not a<=b<=measured):
        raise ValueError("Invalid coverage")
    return a,b

def project_crawler(report, now):
    if report.get("format")!="synapt-crawler-verification-report/1":
        raise ValueError("Unexpected crawler report")
    measured=measurement(report["measured_utc"],now)
    first,last=coverage(report["coverage_first_hour_utc"],report["coverage_latest_hour_utc"],measured)
    totals=counters(report["by_outcome"],(*CRAWLER_OUTCOMES,"test"))
    source_rows=report["source_state"]["sources"]
    if set(source_rows)!=set(SOURCE_NAMES):
        raise ValueError("Unexpected source list")
    expires=stamp(report["source_state"]["expires_utc"])
    source_status={}
    for name in SOURCE_NAMES:
        ready=source_rows[name]["available"]
        if type(ready) is not bool:
            raise ValueError("Unexpected source availability")
        source_status[name]="available" if ready and datetime.fromisoformat(expires)>now else "unavailable_or_expired"
    by_claim=report["by_claim"]
    if not isinstance(by_claim,dict) or set(by_claim)-set(CLAIMS)-{"test"}:
        raise ValueError("Unknown claim")
    rows={}
    sums={k:0 for k in (*CRAWLER_OUTCOMES,"test")}
    for label,record in by_claim.items():
        allowed=("test",) if label=="test" else (("unsupported",) if CLAIMS[label]=="unsupported" else (CLAIMS[label],"no_match","source_unavailable"))
        values=counters(record,allowed)
        for k,n in values.items():
            sums[k]+=n
        if label!="test":
            rows[label]={k:values.get(k,0) for k in CRAWLER_OUTCOMES}
    if any(sums[k]!=totals.get(k,0) for k in sums):
        raise ValueError("Crawler totals mismatch")
    if first is None and sum(sums.values()):
        raise ValueError("Missing coverage")
    return {
        "available":True,"measured_utc":measured,
        "coverage_first_hour_utc":first,"coverage_latest_hour_utc":last,
        "window":"24 complete UTC hour buckets plus current partial hour; actual coverage may be shorter.",
        "by_claim":{name:rows.get(name,{k:0 for k in CRAWLER_OUTCOMES}) for name in sorted(CLAIMS)},
        "by_outcome":{k:sums[k] for k in CRAWLER_OUTCOMES},
        "test_requests":sums["test"],"source_status":source_status,
        "sources_available":sum(v=="available" for v in source_status.values()),
        "sources_total":len(SOURCE_NAMES),"sources_expire_utc":expires,
        "invalid_lines_ignored":count(report["invalid_lines_ignored"]),"limitations":CRAWLER_LIMIT
    }

def project_mcp(report,now):
    if report.get("format")!="synapt-mcp-tool-metrics/1":
        raise ValueError("Unexpected MCP report")
    measured=measurement(report["measured_utc"],now)
    first,last=coverage(report["observed_first_utc"],report["observed_last_utc"],measured)
    requested=stamp(report["requested_from_utc"],hourly=True)
    if requested>measured:
        raise ValueError("Unexpected window")
    rows=report["tools"]
    if not isinstance(rows,dict) or set(rows)-set(TOOLS):
        raise ValueError("Unexpected tool name")
    projected={}
    totals={k:0 for k in CLIENTS}
    for name in TOOLS:
        record=rows.get(name,{"total":0,"by_client":{}})
        clients=record["by_client"]
        if not isinstance(clients,dict) or set(clients)-set(CLIENTS):
            raise ValueError("Unexpected label")
        by_client={}
        for label in CLIENTS:
            c=clients.get(label,{"total":0,"outcomes":{}})
            n=count(c["total"]); outcomes=counters(c["outcomes"],OUTCOMES)
            if sum(outcomes.values())!=n:
                raise ValueError("MCP outcome totals mismatch")
            by_client[label]={"calls":n,"outcomes":{k:outcomes.get(k,0) for k in OUTCOMES}}
            totals[label]+=n
        if sum(x["calls"] for x in by_client.values())!=count(record["total"]):
            raise ValueError("MCP tool totals mismatch")
        projected[name]=by_client
    if sum(totals.values())!=count(report["events"]) or totals["test"]!=count(report["test_events"]) or totals["unlabelled"]!=count(report["unlabelled_events"]) or totals["unknown"]!=count(report["unknown_context_events"]):
        raise ValueError("MCP event totals mismatch")
    if first is None and sum(totals.values()):
        raise ValueError("Missing coverage")
    cap=report["row_cap_reached"]
    if type(cap) is not bool:
        raise ValueError("Invalid row cap")
    return {
        "available":True,"measured_utc":measured,
        "requested_window_from_hour_utc":requested,
        "observed_first_hour_utc":first,"observed_latest_hour_utc":last,
        "window":"Rolling 24 hours; observations begin when telemetry was installed and depend on journal retention.",
        "events":sum(totals.values()),"test_events":totals["test"],"unlabelled_events":totals["unlabelled"],
        "unknown_context_events":totals["unknown"],"tools":projected,
        "row_cap_reached":cap,"invalid_rows_ignored":count(report["invalid_rows_ignored"]),
        "limitations":MCP_LIMIT
    }

def fetch_report(command):
    r=subprocess.run(command,capture_output=True,check=True,timeout=7)
    if not 0<len(r.stdout)<=512*1024:
        raise ValueError("Unexpected report size")
    return json.loads(r.stdout)

def collect_sources(fetch=fetch_report):
    result={}
    for key,cmd,project,limit in (
        ("crawler_verification",CRAWLER_CMD,project_crawler,CRAWLER_LIMIT),
        ("mcp_tool_usage",MCP_CMD,project_mcp,MCP_LIMIT),
    ):
        try:
            raw=fetch(cmd)
            result[key]=project(raw,datetime.now(timezone.utc))
        except Exception:
            # Missing/failed source is never represented by invented zero counts.
            result[key]={"available":False,"status":"temporarily_unavailable","limitations":limit}
            print("OBSERVATORY_SOURCE_UNAVAILABLE",key,flush=True)
    result["measurement_relationship"]=SEPARATION
    return result

def esc(v):return html.escape(str(v),quote=True)
def table(headers,rows):
    return '<table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table>'

def augment_html(base,v):
    # The base dashboard is kept byte-compatible in its original data fields.
    if "crawler_verification" not in v and "mcp_tool_usage" not in v:
        return base
    c=v["crawler_verification"];m=v["mcp_tool_usage"]
    parts=['<h2>Crawler origin-range evidence</h2>']
    if c["available"]:
        totals=c["by_outcome"]
        parts.extend(['<p class="muted">Measured UTC: '+esc(c["measured_utc"])+'. Coverage: '+esc(c["coverage_first_hour_utc"])+' — '+esc(c["coverage_latest_hour_utc"])+'.</p>',
            '<p>'+esc(c["window"])+'</p><p>Official sources available: '+str(c["sources_available"])+' / '+str(c["sources_total"])+'. Explicit test requests: '+str(c["test_requests"])+'.</p>',
            table(["Claimed client","Specific range","Provider range","No match","Unavailable","Unsupported"],
                  [(k,*(n[o] for o in CRAWLER_OUTCOMES)) for k,n in c["by_claim"].items()]),
            '<p>Non-test crawler observations: '+str(sum(totals.values()))+'.</p>'])
    else:parts.append('<p>Source temporarily unavailable; no counts reported.</p>')
    parts.append('<p>'+esc(c["limitations"])+'</p><h2>MCP tool usage</h2>')
    if m["available"]:
        parts.extend(['<p class="muted">Measured UTC: '+esc(m["measured_utc"])+'. Observed hours: '+esc(m["observed_first_hour_utc"])+' — '+esc(m["observed_latest_hour_utc"])+'.</p>',
            '<p>'+esc(m["window"])+'</p><p>Unlabelled events: '+str(m["unlabelled_events"])+'. Test events: '+str(m["test_events"])+'. Unknown context: '+str(m["unknown_context_events"])+'.</p>',
            table(["Tool","Unlabelled","Unlabelled OK","Unlabelled errors","Test","Unknown context"],
                  [(name,r["unlabelled"]["calls"],r["unlabelled"]["outcomes"]["ok"],r["unlabelled"]["outcomes"]["error"],r["test"]["calls"],r["unknown"]["calls"]) for name,r in m["tools"].items()])])
        if m["row_cap_reached"]:parts.append('<p>Report row cap reached; counts may be incomplete.</p>')
    else:parts.append('<p>Source temporarily unavailable; no counts reported.</p>')
    parts.extend(['<p>'+esc(m["limitations"])+'</p>','<p>'+esc(v["measurement_relationship"])+'</p>'])
    marker=b"<h2>Measurement limitations</h2>"
    if base.count(marker)!=1:raise ValueError("Unexpected dashboard HTML")
    return base.replace(marker,"".join(parts).encode("utf-8")+marker)
