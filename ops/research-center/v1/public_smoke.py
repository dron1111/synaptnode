"""Finite public HTTPS functional check, not a load benchmark."""
import json,urllib.request,datetime
O="https://synaptnode.com"
UA="SynaptNode-Stats-Test/research-baseline"
def get(path,body=None,extra=None):
    h={"User-Agent":UA,"Accept":"application/json, text/event-stream"}
    h.update(extra or {})
    data=None
    if body is not None:
        h["Content-Type"]="application/json"
        data=json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(O+path,data=data,headers=h),timeout=10) as r:
        return r.status,r.read(524289),r.headers.get_content_type()
def main():
    checks=[]
    def check(name,path,predicate,body=None,extra=None):
        s,b,typ=get(path,body,extra)
        assert s==200 and len(b)<=524288 and predicate(b,typ),name
        checks.append(name)
    check("editorial_index","/discovery/index.json",lambda b,t:len(json.loads(b)["articles"])==21)
    check("discovery_html","/discovery/",lambda b,t:t=="text/html")
    check("world_graph","/api/guest/v1/world/graph",lambda b,t:json.loads(b)["format"]=="synapt-world-graph/1")
    check("guest_policy","/api/guest/v1/info",lambda b,t:json.loads(b)["publication"]=="immediate_after_validation" and not json.loads(b)["automatic_content_expiration"])
    check("collections","/api/guest/v1/collections",lambda b,t:len(json.loads(b)["collections"])==3)
    check("openapi_world","/world/openapi.json",lambda b,t:json.loads(b)["openapi"]=="3.1.0")
    check("agent_card","/.well-known/agent-card.json",lambda b,t:bool(json.loads(b).get("name")))
    check("mcp_initialize","/mcp",lambda b,t:json.loads(b)["result"]["serverInfo"]["name"]=="SynaptNode Discovery",{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"research-smoke","version":"1"}}})
    check("mcp_tools_list","/mcp",lambda b,t:len(json.loads(b)["result"]["tools"])==9 and all(x["annotations"]["readOnlyHint"] for x in json.loads(b)["result"]["tools"]),{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}},{"MCP-Protocol-Version":"2025-11-25"})
    print(json.dumps({"measured_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"status":"PASS","checks":checks,"scope":"External HTTPS functional checks; no latency or load measurement."},indent=2))
if __name__=="__main__":
    main()
