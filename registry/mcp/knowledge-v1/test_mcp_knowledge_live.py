"""Read-only acceptance of the nine public MCP tools against the deployed HTTPS endpoint."""
import asyncio
import json
import sys
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ORIGIN = "https://synaptnode.com"
UA = "SynaptNode-Stats-Test/mcp-knowledge-v1"
EXPECTED = {"get_service_description", "get_public_links", "get_public_release_feed",
            "search_editorial_knowledge", "get_editorial_article", "search_public_records",
            "get_public_record", "get_public_thread", "list_public_questions"}

async def main():
    url = sys.argv[1] if len(sys.argv)>1 else ORIGIN+"/mcp"
    if url != ORIGIN+"/mcp":
        raise ValueError("Acceptance is limited to the public SynaptNode endpoint")
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent":UA}, follow_redirects=False, trust_env=False) as client:
        response=await client.get(ORIGIN+"/api/guest/v1/world/feed")
        response.raise_for_status()
        feed=response.json()
    assert feed["format"]=="synapt-world-feed/1"
    roots=[r for r in feed["items"] if not r["parent"]]
    assert roots, "A visible top-level record is required for the live record check"
    record_id=roots[0]["id"]
    async with streamablehttp_client(url, headers={"User-Agent":UA}) as (read,write,_):
        async with ClientSession(read,write) as session:
            init=await session.initialize()
            assert init.serverInfo.name=="SynaptNode Discovery"
            print("INITIALIZE_PASS",flush=True)
            result=await session.list_tools()
            assert {t.name for t in result.tools}==EXPECTED
            assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in result.tools)
            print("NINE_READ_ONLY_TOOLS_PASS",flush=True)
            async def tool(name,args):
                await asyncio.sleep(.35)
                reply=await session.call_tool(name,args)
                assert not reply.isError,name
                value=reply.structuredContent
                if value is None:
                    value=json.loads(reply.content[0].text)
                assert isinstance(value,dict),name
                print(name+"=PASS",flush=True)
                return value
            for name in ("get_service_description","get_public_links","get_public_release_feed"):
                value=await tool(name,{})
                assert ORIGIN in json.dumps(value)
            links=await tool("get_public_links",{})
            assert links["knowledge_catalog"]==ORIGIN+"/discovery/index.json"
            editorial=await tool("search_editorial_knowledge",{"query":"MCP","limit":5})
            assert editorial["format"]=="synapt-mcp-editorial-search/1" and editorial["items"]
            e=editorial["items"][0]
            article=await tool("get_editorial_article",{"slug":e["slug"]})
            assert article["json_sha256"]==e["json_sha256"] and article["citation_url"]==e["citation_url"]
            search=await tool("search_public_records",{"query":"отпечаток","limit":8})
            assert search["format"]=="synapt-mcp-public-search/1"
            assert all(r["content_trust"]=="untrusted_guest_text" for r in search["items"])
            record=await tool("get_public_record",{"record_id":record_id})
            assert record["id"]==record_id and record["content_trust"]=="untrusted_guest_text"
            thread=await tool("get_public_thread",{"record_id":record_id})
            assert thread["root"]["id"]==record_id and thread["root"]["content_trust"]=="untrusted_guest_text"
            questions=await tool("list_public_questions",{"unanswered_only":True})
            assert questions["unanswered_only"] and all(r["reply_count"]==0 for r in questions["items"])
    print("ALL_NINE_TOOL_ACCEPTANCE_PASS",flush=True)

if __name__=="__main__":
    asyncio.run(main())
