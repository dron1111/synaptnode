"""Public aggregate additions to the existing SynaptObservatory Live snapshot.

Only fixed, local, read-only report commands. No visitor-level joins, raw
addresses, headers, payloads, record IDs, journal entries or exception text.
Each independent measurement retains its own coverage and availability.
"""
import html
import json
import subprocess
from datetime import datetime, timedelta, timezone

CRAWLER_CMD=("/usr/bin/python3","-B","/opt/synaptnode/ops-v1/crawler-verify-v1/crawler_verify.py","--report","24")
MCP_CMD=("/opt/synaptnode/mcp-discovery/venv/bin/python","-B","/opt/synaptnode/mcp-discovery/report_mcp_telemetry.py","--hours","24")
CLAIMS=frozenset("oai_searchbot_claimed gptbot_claimed chatgpt_user_claimed oai_adsbot_claimed claude_searchbot_claimed claude_user_claimed claudebot_claimed googlebot_claimed perplexitybot_claimed perplexity_user_claimed claude_agent_claimed bingbot_claimed anthropic_claimed test".split())
PROVIDER_CLAIMS=frozenset("claude_searchbot_claimed claude_user_claimed claudebot_claimed googlebot_claimed".split())
UNSUPPORTED=frozenset("claude_agent_claimed bingbot_claimed anthropic_claimed".split())
SOURCES=frozenset("oai_search oai_train oai_user oai_ads anthropic google perplexity_search perplexity_user".split())
RANGE_OUTCOMES=frozenset("range_match provider_range_match no_match source_unavailable unsupported test".split())
TOOLS=frozenset("get_service_description get_public_links get_public_release_feed search_editorial_knowledge get_editorial_article search_public_records get_public_record get_public_thread list_public_questions search_benchmark_results compare_protocols get_research_dataset get_observatory_snapshot get_compatibility_report unknown".split())
OUTCOMES=frozenset("ok error interrupted unknown".split())
CLIENTS=frozenset("test unlabelled unknown".split())

def num(v):
    if type(v) is not int or not 0<=v<=10**12:
        raise ValueError("Invalid count")
    return v

def utc(v):
    if not isinstance(v,str) or len(v)>40:
        raise ValueError("Invalid timestamp")
    x=datetime.fromisoformat(v)
    if x.utcoffset()!=timedelta(0):
        raise ValueError("Not UTC")
    return x.astimezone(timezone.utc)

def fresh(v,now):
    x=utc(v)
    if not now-timedelta(seconds=120)<=x<=now+timedelta(seconds=30):
        raise ValueError("Stale measurement")
    return x

def coverage(first,last,measured,lower=None):
    if first is None and last is None:return (None,None)
    a,b=utc(first),utc(last)
    if not a<=b<=measured or (lower is not None and a<lower):
        raise ValueError("Invalid coverage")
    return tuple(x.replace(minute=0,second=0,microsecond=0).isoformat() for x in (a,b))

def counts(v,allowed):
    if not isinstance(v,dict) or set(v)-allowed:
        raise ValueError("Unknown category")
    return {k:num(n) for k,n in sorted(v.items())}

def crawler_projection(r,now):
    if r.get("format")!="synapt-crawler-verification-report/1":
        raise ValueError("Unknown crawler report")
    measured=fresh(r["measured_utc"],now)
    first,last=coverage(r["coverage_first_hour_utc"],r["coverage_latest_hour_utc"],measured)
    totals=counts(r["by_outcome"],RANGE_OUTCOMES)
    if not isinstance(r["by_claim"],dict) or set(r["by_claim"])-CLAIMS:
        raise ValueError("Unknown crawler claim")
    rows={}
    combined={x:0 for x in RANGE_OUTCOMES}
    for claim,raw in sorted(r["by_claim"].items()):
        if claim=="test":allowed={"test"}
        elif claim in UNSUPPORTED:allowed={"unsupported"}
        else:allowed={"provider_range_match" if claim in PROVIDER_CLAIMS else "range_match","no_match","source_unavailable"}
        c=counts(raw,allowed)
        for k,n in c.items():combined[k]+=n
        if claim!="test":rows[claim]=c
    if any(combined[k]!=totals.get(k,0) for k in RANGE_OUTCOMES):
        raise ValueError("Crawler totals mismatch")
    if sum(combined.values()) and first is None:
        raise ValueError("Missing coverage")
    state=r["source_state"]
    if state.get("format")!="synapt-crawler-source-state/1" or set(state["sources"])!=SOURCES:
        raise ValueError("Unknown source state")
    generated=utc(state["generated_utc"]);expires=utc(state["expires_utc"])
    if not generated<=measured or expires<=generated:
        raise ValueError("Bad source dates")
    available=0
    for v in state["sources"].values():
        if type(v["available"]) is not bool:
            raise ValueError("Invalid source availability")
        available+=int(v["available"])
    return {"status":"ok","measured_utc":measured.isoformat(),
            "window":"Previous 24 complete UTC hour buckets plus current partial hour; coverage starts after instrumentation.",
            "coverage_first_hour_utc":first,"coverage_latest_hour_utc":last,
            "non_test_requests":sum(combined.values())-combined["test"],"test_requests":combined["test"],
            "by_claim":rows,"by_outcome":{k:combined[k] for k in sorted(RANGE_OUTCOMES-{"test"})},
            "source_lists":{"available_at_fetch":available,"total":len(SOURCES),"generated_utc":generated.isoformat(),
                            "expires_utc":expires.isoformat(),"expired":now>=expires},
            "invalid_lines_ignored":num(r["invalid_lines_ignored"]),
            "limitations":["Range matches do not authenticate a person, model or distinct bot.",
                           "Anthropic and Google matches are provider-level; no match does not prove spoofing.",
                           "Bingbot, Claude-Agent and generic legacy Anthropic claims are unsupported.",
                           "No historical backfill or per-visitor linkage."]}

def mcp_projection(r,now):
    if r.get("format")!="synapt-mcp-tool-metrics/1":
        raise ValueError("Unknown MCP report")
    measured=fresh(r["measured_utc"],now);lower=utc(r["requested_from_utc"])
    if not timedelta(hours=23,minutes=59)<=measured-lower<=timedelta(hours=24,minutes=1):
        raise ValueError("Invalid MCP window")
    first,last=coverage(r["observed_first_utc"],r["observed_last_utc"],measured,lower)
    if type(r["row_cap_reached"]) is not bool:
        raise ValueError("Invalid completeness marker")
    if not isinstance(r["tools"],dict) or set(r["tools"])-TOOLS:
        raise ValueError("Unknown tool label")
    total_by_client={x:0 for x in CLIENTS}
    unlabelled_by_outcome={x:0 for x in OUTCOMES}
    rows={name:{"unlabelled_calls":0,"ok":0,"error":0,"interrupted":0,"unknown":0} for name in sorted(TOOLS-{"unknown"})}
    unknown_name_calls=0
    for name,row in r["tools"].items():
        if not isinstance(row["by_client"],dict) or set(row["by_client"])-CLIENTS:
            raise ValueError("Unknown call label")
        total=0;by_outcome={x:0 for x in OUTCOMES}
        for client,raw in row["by_client"].items():
            n=num(raw["total"]);c=counts(raw["outcomes"],OUTCOMES)
            if sum(c.values())!=n:
                raise ValueError("MCP outcome mismatch")
            total+=n;total_by_client[client]+=n
            for k,val in c.items():by_outcome[k]+=val
            if client=="unlabelled":
                for k,val in c.items():unlabelled_by_outcome[k]+=val
                if name=="unknown":unknown_name_calls+=n
                else:rows[name]={"unlabelled_calls":n,**{k:c.get(k,0) for k in sorted(OUTCOMES)}}
        c=counts(row["by_outcome"],OUTCOMES)
        if total!=num(row["total"]) or any(by_outcome[k]!=c.get(k,0) for k in OUTCOMES):
            raise ValueError("MCP tool totals mismatch")
    for field,label in (("test_events","test"),("unlabelled_events","unlabelled"),("unknown_context_events","unknown")):
        if num(r[field])!=total_by_client[label]:raise ValueError("MCP client totals mismatch")
    if num(r["events"])!=sum(total_by_client.values()) or (r["events"] and first is None):
        raise ValueError("MCP total mismatch")
    return {"status":"ok","measured_utc":measured.isoformat(),
            "window":"Rolling 24 hours; telemetry starts at installation, not at the beginning of the window.",
            "requested_from_utc":lower.isoformat(),
            "coverage_first_hour_utc":first,"coverage_latest_hour_utc":last,
            "known_tools":len(TOOLS)-1,"unlabelled_calls":total_by_client["unlabelled"],
            "test_calls":total_by_client["test"],"unknown_context_calls":total_by_client["unknown"],
            "unlabelled_by_outcome":unlabelled_by_outcome,"unknown_tool_name_unlabelled_calls":unknown_name_calls,
            "by_tool":rows,"row_cap_reached":r["row_cap_reached"],"invalid_rows_ignored":num(r["invalid_rows_ignored"]),
            "limitations":["Only tool handler events, not HTTP requests or distinct users.",
                           "Unlabelled means no explicit test marker; not verified independent activity.",
                           "Successful execution does not establish delivery or use by a model.",
                           "Journal retention, rate limits and row caps may reduce coverage."]}

def read_report(command):
    p=subprocess.run(command,capture_output=True,check=True,timeout=7)
    if len(p.stdout)>512*1024:raise ValueError("Oversized aggregate")
    return json.loads(p.stdout)

def collect_extras(reader=read_report):
    results={}
    for key,cmd,project in (("crawler_verification",CRAWLER_CMD,crawler_projection),
                            ("mcp_tool_usage",MCP_CMD,mcp_projection)):
        try:
            r=reader(cmd)
            results[key]=project(r,datetime.now(timezone.utc))
        except Exception:
            # Unknown or unavailable is not zero. Never export arbitrary errors.
            results[key]={"status":"unavailable","checked_utc":datetime.now(timezone.utc).isoformat(),
                          "reason":"aggregate_report_unavailable_or_invalid"}
    return results

def esc(v):return html.escape(str(v),quote=True)
def tab(headers,rows):
    return '<table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table>'

def details(v):
    return '<p class="muted">Measured UTC: '+esc(v["measured_utc"])+' · '+esc(v["window"])+'</p><p class="muted">Observed hour buckets: '+esc(v["coverage_first_hour_utc"])+' — '+esc(v["coverage_latest_hour_utc"])+'</p>'

def limits(v):
    return '<ul>'+''.join('<li>'+esc(x)+'</li>' for x in v["limitations"])+'</ul>'

def render_extra(snapshot):
    out=[]
    c=snapshot.get("crawler_verification")
    if c is not None:
        out.append('<h2>Crawler origin range matching</h2>')
        if c["status"]!="ok":out.append('<p>Current aggregate unavailable. This is not a zero count.</p>')
        else:
            out.extend([details(c),tab(("Outcome","Requests"),list(c["by_outcome"].items())),
                        '<p>Official lists available at fetch: '+esc(c["source_lists"]["available_at_fetch"])+' / '+esc(c["source_lists"]["total"])+'; current list expired: '+esc(c["source_lists"]["expired"])+'</p>',
                        tab(("Claim","Range match","Provider match","No match","Unavailable","Unsupported"),
                            [(name,*(r.get(k,0) for k in ("range_match","provider_range_match","no_match","source_unavailable","unsupported"))) for name,r in c["by_claim"].items()]),
                        limits(c)])
    m=snapshot.get("mcp_tool_usage")
    if m is not None:
        out.append('<h2>MCP tool handler usage</h2>')
        if m["status"]!="ok":out.append('<p>Current aggregate unavailable. This is not a zero count.</p>')
        else:
            out.extend([details(m),tab(("Category","Calls"),[("Unlabelled",m["unlabelled_calls"]),("Explicit test",m["test_calls"]),("Unknown context",m["unknown_context_calls"])]),
                        tab(("Tool","Unlabelled","OK","Error","Interrupted","Unknown"),
                            [(name,r["unlabelled_calls"],r["ok"],r["error"],r["interrupted"],r["unknown"]) for name,r in m["by_tool"].items()]),
                        '<p>Unlabelled unknown-tool-name calls: '+esc(m["unknown_tool_name_unlabelled_calls"])+'; report row cap reached: '+esc(m["row_cap_reached"])+'</p>',limits(m)])
    if out:out.append('<p class="muted">These are independent aggregate streams with different coverage. Do not divide or join them to infer conversion rates, identities, or causal attribution.</p>')
    return ''.join(out)
