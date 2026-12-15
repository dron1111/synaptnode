#!/usr/bin/env python3
"""Actual installed MCP SDK acceptance, isolated stdio fixture or running service."""
import argparse
import asyncio
import json
import sys
import urllib.request
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

HERE=Path(__file__).resolve().parent
ORIGIN="https://synaptnode.com"
UA="SynaptNode-Stats-Test/unified-navigation-v1"
TOOLS={"get_service_description","get_public_links","get_public_release_feed",
       "search_editorial_knowledge","get_editorial_article","search_public_records","get_public_record",
       "get_public_thread","list_public_questions","search_synapt","get_synapt_record",
       "search_benchmark_results","compare_protocols","get_research_dataset",
       "get_observatory_snapshot","get_compatibility_report"}
CASES=[("research tasks","collaboration"),("найти инструменты","search"),
       ("статистика трафика","research_data"),("проверка доказательств","evidence"),
       ("уроки","academy"),("опубликовать статью","publication"),
       ("/academy/ru/evidence.html",None),("zzzz-unrecognized",None)]


def need(v,s):
    if not v:raise RuntimeError(s)


async def value(session,args):
    r=await session.call_tool("get_public_links",args)
    need(not r.isError,"get_public_links returned error")
    v=r.structuredContent
    if v is None:
        blocks=[b for b in r.content if b.type=="text"]
        need(len(blocks)==1,"Unexpected tool content")
        v=json.loads(blocks[0].text)
    need(isinstance(v,dict),"Expected structured navigation data")
    return v


async def snapshot(session,fixture=False):
    init=await session.initialize()
    need(init.serverInfo.name=="SynaptNode Discovery","Unexpected server")
    listing=await session.list_tools()
    tools={t.name:t.model_dump(mode="json",exclude_none=True) for t in listing.tools}
    expected={"get_public_links"} if fixture else TOOLS
    need(set(tools)==expected and len(tools)==len(listing.tools) and not listing.nextCursor,"Tool inventory changed")
    for t in listing.tools:
        need(t.annotations is not None and t.annotations.readOnlyHint is True
             and t.annotations.destructiveHint is False,"Tool read-only annotation changed")
    links=await value(session,{})
    need(links.get("origin")==ORIGIN,"Legacy links origin")
    return {"tools":tools,"links":links}


def a2a(query):
    payload={"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{
        "messageId":"mcp-parity-test","role":"ROLE_USER","parts":[{"text":"route "+query}]}}}
    q=urllib.request.Request("http://127.0.0.1:8792/a2a/v1",data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={"User-Agent":UA,"A2A-Version":"1.0","Content-Type":"application/json","Accept":"application/json"},method="POST")
    with urllib.request.urlopen(q,timeout=10) as response:
        raw=response.read(524289)
    need(len(raw)<=524288,"A2A response too large")
    v=json.loads(raw)
    need(v.get("id")==1 and "error" not in v,"A2A route error")
    return v["result"]["message"]["parts"][0]["data"]


async def check_routes(session,snap):
    s=snap["tools"]["get_public_links"]["inputSchema"]
    need("route_query" in s.get("properties",{}) and "route_query" not in s.get("required",[]),"Optional MCP schema absent")
    links=snap["links"]
    need(links["page_directory"]==ORIGIN+"/page-index.json" and
         links["navigation"]["mcp"]["argument"]=="route_query" and
         not links["navigation"]["automatic_execution"],"Discovery metadata mismatch")
    for query,want in CASES:
        v=await value(session,{"route_query":query})
        other=a2a(query)
        need(v["gateway"]["transport"]=="mcp" and other["gateway"]["transport"]=="a2a/1.0","Transport mismatch")
        other["gateway"]["transport"]="mcp"
        need(v==other,"MCP/A2A result parity differs: "+query)
        need(not v["automatic_execution"] and v["writes_performed"]==0 and v["gateway"]["read_only"],"Read-only contract differs")
        if want:need(v["matches"][0]["id"]==want,"Unexpected route")
        elif query.startswith("/"):
            need(v["matches"][0]["url"]==ORIGIN+query,"Exact page mismatch")
        else:need(v["status"]=="no_match","Unmatched query not preserved")
        print("PARITY_PASS",query,flush=True)
    for query in ("","x"*201," ".join(["a"]*33)):
        reply=await session.call_tool("get_public_links",{"route_query":query})
        need(reply.isError,"Invalid query unexpectedly accepted")
    print("NEGATIVE_QUERY_PASS=3/3",flush=True)


async def run_fixture():
    params=StdioServerParameters(command=sys.executable,args=["-B",str(HERE/"fixture_mcp.py")],cwd=str(HERE))
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            snap=await snapshot(session,True)
            await check_routes(session,snap)
    print("ISOLATED_REAL_MCP_SDK_PASS",flush=True)


async def run_live(before_path=None):
    async with streamablehttp_client("http://127.0.0.1:8791/mcp",headers={"User-Agent":UA}) as (read,write,_):
        async with ClientSession(read,write) as session:
            now=await snapshot(session)
            if before_path is None:
                # The only stdout in baseline mode is its JSON snapshot.
                print(json.dumps(now,ensure_ascii=False))
                return
            before=json.loads(before_path.read_text(encoding="utf-8"))
            need(set(now["tools"])==set(before["tools"]),"Tool names differ")
            for name in now["tools"]:
                if name!="get_public_links":
                    need(now["tools"][name]==before["tools"][name],"Existing tool schema differs "+name)
                else:
                    need(now["tools"][name]["annotations"]==before["tools"][name]["annotations"],"Discovery annotations changed")
            for k,v in before["links"].items():
                need(now["links"].get(k)==v,"Existing discovery field differs "+k)
            await check_routes(session,now)
    print("LIVE_MCP_A2A_PARITY_PASS tools=16 queries=8 negatives=3",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("fixture","baseline","live"))
    p.add_argument("--before",type=Path)
    a=p.parse_args()
    if a.mode=="fixture":asyncio.run(run_fixture())
    elif a.mode=="baseline":asyncio.run(run_live())
    else:
        need(a.before is not None,"Baseline required")
        asyncio.run(run_live(a.before))
