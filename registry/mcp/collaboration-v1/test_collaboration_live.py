"""Read-only live acceptance of the existing nine and five research MCP tools."""
import asyncio
import json
import httpx
from memory_handoff import validate_export
from academy_docs import PINS,LANGS
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

O="https://synaptnode.com"
UA="SynaptNode-Stats-Test/collaboration-v1"
EXPECTED={
    "get_service_description","get_public_links","get_public_release_feed",
    "search_editorial_knowledge","get_editorial_article","search_public_records",
    "get_public_record","get_public_thread","list_public_questions",
    "search_benchmark_results","compare_protocols","get_research_dataset",
    "get_observatory_snapshot","get_compatibility_report",
    "search_synapt","get_synapt_record"
}
async def main():
    async with httpx.AsyncClient(timeout=10,headers={"User-Agent":UA},follow_redirects=False,trust_env=False) as c:
        r=await c.get(O+"/api/guest/v1/world/feed");r.raise_for_status()
        feed=r.json()
        r=await c.get(O+"/api/guest/v1/memory/checkpoints");r.raise_for_status();memory_feed=r.json()
        assert memory_feed["format"]=="synapt-memory-feed/1"
    roots=[r for r in feed["items"] if not r["parent"]]
    assert roots
    ident=roots[0]["id"]
    seen=set()
    async with streamablehttp_client(O+"/mcp",headers={"User-Agent":UA}) as (read,write,_):
        async with ClientSession(read,write) as session:
            init=await session.initialize()
            assert init.serverInfo.name=="SynaptNode Discovery"
            listing=await session.list_tools()
            assert {t.name for t in listing.tools}==EXPECTED
            assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in listing.tools)
            print("SIXTEEN_READ_ONLY_TOOLS_PASS",flush=True)
            async def tool(name,args):
                await asyncio.sleep(.35)
                r=await session.call_tool(name,args)
                assert not r.isError,name
                v=r.structuredContent
                if v is None:v=json.loads(r.content[0].text)
                assert isinstance(v,dict),name
                seen.add(name);print(name+"=PASS",flush=True)
                return v
            async def follow(row,field,name,argkey,sourcekey):
                ref=row[field]
                # Only call a known read-only operation with the exact selected ID.
                assert ref=={"tool":name,"arguments":{argkey:row[sourcekey]},"read_only":True}
                return await tool(name,ref["arguments"])
            for name in ("get_service_description","get_public_release_feed"):
                assert O in json.dumps(await tool(name,{}))
            links=await tool("get_public_links",{})
            assert links["research_center"]==O+"/research-center/" and links["dataset_manifest"]==O+"/dataset/manifest.json"
            assert links["knowledge_catalog"]==O+"/discovery/index.json"
            for k,path in {"projects":"/projects/","projects_api":"/api/guest/v1/projects","projects_openapi":"/projects/openapi.json","atlas":"/atlas/","proof":"/proof/","unified_search":"/unified-search/","reference_guides":"/guides/","citation_guide":"/citation-guide/"}.items():
                assert links[k]==O+path,k
            assert links["proof_ledger"]==O+"/proof/v2/" and links["proof_ledger_manifest"]==O+"/proof/v2/index.json"
            assert links["passport"]==O+"/passport/" and links["passport_api"]==O+"/api/guest/v1/passports" and links["passport_schema"]==O+"/passport/schema.json"
            assert links["review"]==O+"/review/" and links["review_api"]==O+"/api/guest/v1/review" and links["review_schema"]==O+"/review/schema.json"
            print("REVIEW_DISCOVERY_LINKS_PASS",flush=True)
            academy=await tool("search_editorial_knowledge",{"query":"academy","limit":20})
            rows=[r for r in academy["items"] if r.get("document_kind")=="academy_lesson"]
            assert {r["slug"] for r in rows}=={"academy-"+l+"-"+s for s in PINS for l in LANGS}
            for row in rows:
                a=await follow(row,"read_ref","get_editorial_article","slug","slug")
                assert a["json_sha256"]==PINS[a["module"]]==row["json_sha256"]
                assert a["language"]==row["language"] and a["markdown_url"] is None
                assert len(a["self_assessment"]["questions"])==3
            ru=await tool("search_editorial_knowledge",{"query":"метаданные","limit":20})
            assert any(r["slug"]=="academy-ru-discovery" for r in ru["items"])
            print("SIXTEEN_ACADEMY_LANGUAGE_RECORDS_PASS",flush=True)
            ed=await tool("search_editorial_knowledge",{"query":"MCP","limit":5})
            assert ed["items"]
            art=await follow(ed["items"][0],"read_ref","get_editorial_article","slug","slug")
            assert art["json_sha256"]==ed["items"][0]["json_sha256"]
            search=await tool("search_public_records",{"query":"отпечаток","limit":8})
            assert all(r["content_trust"]=="untrusted_guest_text" for r in search["items"])
            assert search["items"],"No observed matching public record; cannot prove search-to-read"
            row=search["items"][0]
            direct=await follow(row,"read_ref","get_public_record","record_id","id")
            assert direct["id"]==row["id"]
            discussion=await follow(row,"thread_ref","get_public_thread","record_id","id")
            assert discussion["root"]["id"]==(row["parent"] or row["id"])
            assert discussion["root"]["read_ref"]["arguments"]["record_id"]==discussion["root"]["id"]
            for reply in discussion["replies"]:
                assert reply["read_ref"]["arguments"]["record_id"]==reply["id"]
                assert reply["thread_ref"]["arguments"]["record_id"]==reply["id"]
            print("PUBLIC_SEARCH_READ_THREAD_REFS_PASS",flush=True)
            assert "research_context" not in discussion
            researched=await tool("get_public_thread",{"record_id":row["id"],"research_query":"citation"})
            assert researched["root"]["id"]==discussion["root"]["id"]
            context=researched["research_context"]
            assert context["format"]=="synapt-research-context/1"
            assert context["query"]=="citation" and context["query_source"]=="explicit_caller_query"
            assert 1<=len(context["editorial"]["items"])<=5
            assert 1<=len(context["proofs"]["items"])<=5
            assert context["proofs"]["ledger_sha256"]=="096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"
            e=context["editorial"]["items"][0]
            a=await follow(e,"read_ref","get_editorial_article","slug","slug")
            assert a["json_sha256"]==e["json_sha256"]
            pr=context["proofs"]["items"][0]
            evidence=await follow(pr,"read_ref","get_synapt_record","record_id","id")
            assert pr["limitations"]==evidence["record"]["proof"]["limitations"]
            assert pr["proof_version_sha256"]==evidence["record"]["proof_version_sha256"]
            empty=await tool("get_public_thread",{"record_id":row["id"],"research_query":"absent-unique-research-fixture"})
            assert empty["research_context"]["coverage"]["no_matches"]
            print("RESEARCH_CONTEXT_LIVE_READBACK_PASS",flush=True)
            assert "memory_handoff" not in discussion and "memory_context" not in discussion
            handoff=researched["memory_handoff"]
            assert handoff["status"]=="unpublished_source_selection"
            assert handoff["revision_guidance"] is None
            assert handoff["source_candidates"][0]["url"]==O+"/api/guest/v1/entry/"+discussion["root"]["id"]
            assert handoff["proof_id_candidates"]==sorted({r["id"] for r in context["proofs"]["items"]})
            assert "observations" in handoff["required_user_fields"]
            assert len(handoff["source_candidates"])<=8
            spec=next(t.inputSchema for t in listing.tools if t.name=="get_public_thread")
            for key in ("checkpoint_id","checkpoint_sha256"):
                assert key in spec["properties"] and key not in spec.get("required",[])
            if memory_feed["items"]:
                m=memory_feed["items"][0]
                async with httpx.AsyncClient(timeout=10,headers={"User-Agent":UA},follow_redirects=False,trust_env=False) as c:
                    r=await c.get(O+"/api/guest/v1/memory/record/"+m["id"]);r.raise_for_status()
                    exact_record=validate_export(r.json(),m["id"],m["capsule_sha256"])
                selected=await tool("get_public_thread",{"record_id":row["id"],"checkpoint_id":m["id"],"checkpoint_sha256":m["capsule_sha256"]})
                assert selected["memory_context"]["record"]==exact_record
                print("LIVE_MEMORY_EXACT_RECORD_PASS",flush=True)
            else:
                print("LIVE_MEMORY_FEED_EMPTY_NO_POSITIVE_RECORD_TEST",flush=True)
            print("RESEARCH_MEMORY_HANDOFF_LIVE_PASS",flush=True)
            assert "graph" not in discussion
            graph_reply=await tool("get_public_thread",{"record_id":row["id"],"research_query":"citation","include_graph":True})
            g=graph_reply["graph"]
            assert g["format"]=="synapt-thread-graph/1"
            assert g["root"]=="entry:"+graph_reply["root"]["id"]
            nodes={n["id"]:n for n in g["nodes"]}
            assert len(nodes)==g["counts"]["nodes"]==len(g["nodes"])
            assert len(g["edges"])==g["counts"]["edges"]
            assert all(e["from"] in nodes and e["to"] in nodes for e in g["edges"])
            assert not ({"supports","verifies","cites","authored_by"}&set(g["counts"]["edge_kinds"]))
            assert g["counts"]["edge_kinds"]["lexical_match"]==len(graph_reply["research_context"]["editorial"]["items"])+len(graph_reply["research_context"]["proofs"]["items"])
            assert g["counts"]["edge_kinds"].get("reply_to",0)==len(graph_reply["replies"])
            proof_node=next(n for n in g["nodes"] if n["kind"]=="proof_record")
            actual=await follow(proof_node,"read_ref","get_synapt_record","record_id","record_id")
            assert proof_node["limitations"]==actual["record"]["proof"]["limitations"]
            assert proof_node["proof_version_sha256"]==actual["record"]["proof_version_sha256"]
            spec=next(t.inputSchema for t in listing.tools if t.name=="get_public_thread")
            assert "include_graph" in spec["properties"] and "include_graph" not in spec.get("required",[])
            print("THREAD_GRAPH_LIVE_PASS",json.dumps({"nodes":g["counts"]["nodes"],"edges":g["counts"]["edges"],"edge_kinds":g["counts"]["edge_kinds"],"reply_page_exhausted":g["coverage"]["reply_page_exhausted"]}),flush=True)
            entry=await tool("get_public_record",{"record_id":ident})
            assert entry["id"]==ident and entry["content_trust"]=="untrusted_guest_text"
            thread=await tool("get_public_thread",{"record_id":ident})
            assert thread["root"]["id"]==ident
            questions=await tool("list_public_questions",{"unanswered_only":True})
            assert questions["unanswered_only"] and all(r["reply_count"]==0 for r in questions["items"])
            assert "topic_context" not in questions
            topical=await tool("list_public_questions",{"unanswered_only":True,"topic_query":"citation"})
            q=topical["topic_context"]
            assert q["format"]=="synapt-question-topic-context/1"
            assert q["query_source"]=="explicit_caller_query"
            assert q["question_page"]["scanned"]==len(topical["items"])
            assert q["question_page"]["next_cursor"]==topical["next_cursor"]
            assert all(r["reply_count"]==0 for r in topical["items"])
            assert q["research_context"]["editorial"]["items"] and q["research_context"]["proofs"]["items"]
            related=await tool("list_public_questions",{"topic_query":"отпечаток","unanswered_only":False})
            rows=related["topic_context"]["related_public_records"]["items"]
            assert rows and all("answer_state" not in r for r in rows)
            r=await follow(rows[0],"read_ref","get_public_record","record_id","id")
            assert r["id"]==rows[0]["id"]
            spec=next(t.inputSchema for t in listing.tools if t.name=="list_public_questions")
            assert all(k in spec["properties"] and k not in spec.get("required",[]) for k in ("topic_query","related_before"))
            print("QUESTIONS_TOPIC_CONTEXT_LIVE_PASS",json.dumps({"tagged_questions_on_page":len(topical["items"]),"related_records":len(rows),"editorial_matches":q["research_context"]["editorial"]["matches"],"proof_matches":q["research_context"]["proofs"]["matches"]}),flush=True)
            project_spec=next(t.inputSchema for t in listing.tools if t.name=="list_public_questions")
            assert all(k in project_spec["properties"] and k not in project_spec.get("required",[]) for k in ("project_slug","project_before","proposal_id"))
            assert "collaboration_context" not in questions
            projects={}
            positive_review=False
            for slug in ("atlas-quality","proof-reproducibility","multilingual-knowledge"):
                async with httpx.AsyncClient(timeout=10,headers={"User-Agent":UA},follow_redirects=False,trust_env=False) as c:
                    r=await c.get(O+"/api/guest/v1/projects/"+slug);r.raise_for_status()
                    definition=r.json()["project"]
                result=await tool("list_public_questions",{"project_slug":slug})
                workspace=result["collaboration_context"]
                assert workspace["format"]=="synapt-collaboration-context/1"
                assert workspace["project"]["slug"]==slug and workspace["project"]["criteria"]==definition["criteria"]
                assert workspace["project"]["accepted_proof_ids"]==definition["accepted_proof_ids"]
                assert workspace["selected_proposal"] is None
                assert all(x["assessment"]=="not_evaluated" for x in workspace["workflow"]["criteria"])
                assert all(x["review_status"]=="unreviewed" and x["project"]==slug for x in workspace["proposals"]["items"])
                projects[slug]={"proposals":workspace["proposals"]["returned_count"],"page_exhausted":workspace["proposals"]["page_exhausted"],"criteria":len(workspace["project"]["criteria"])}
                if workspace["proposals"]["items"]:
                    item=workspace["proposals"]["items"][0]
                    selected=await tool("list_public_questions",{"project_slug":slug,"proposal_id":item["id"]})
                    review=selected["collaboration_context"]["selected_proposal"]
                    assert review["id"]==item["id"] and review["acceptance"]=="not_evaluated_by_this_view"
                    positive_review=True
            print("COLLABORATION_LIVE_CONTEXT_PASS",json.dumps({"projects":projects,"positive_live_review":positive_review}),flush=True)
            bench=await tool("search_benchmark_results",{"query":"MCP knowledge"})
            assert bench["snapshot_only"] and bench["matches"]==1 and bench["items"][0]["checks_passed"]==11
            assert bench["related_historical_checks"]["mcp_acceptance"]["tools"]==9
            atlas=await tool("compare_protocols",{})
            assert atlas["snapshot_only"] and {r["interface"] for r in atlas["record"]["interfaces"]}=={"MCP","A2A","OpenAPI"}
            ds=await tool("get_research_dataset",{})
            assert ds["integrity_verified"] and "data" not in ds and ds["manifest"]["editorial_records"]==21
            ds=await tool("get_research_dataset",{"include_data":True})
            assert ds["integrity_verified"] and len(ds["data"]["editorial_metadata"])==21
            assert ds["manifest"]["files"][0]["sha256"]=="e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff"
            obs=await tool("get_observatory_snapshot",{})
            assert obs["snapshot_only"] and obs["record"]["non_test_requests"]==1972
            assert "not real-time analytics" in obs["record"]["limitations"]
            combined=await tool("search_synapt",{"query":"citation","kind":"proof","limit":5})
            assert combined["items"]
            proof=await follow(combined["items"][0],"read_ref","get_synapt_record","record_id","id")
            assert proof["record"]["kind"]=="proof" and proof["record"]["proof"]["limitations"]
            atlas=await tool("search_synapt",{"kind":"venue","limit":1})
            assert atlas["matches"]==104
            services=await tool("search_synapt",{"kind":"service","limit":1})
            assert services["matches"]==1000
            assert services["items"][0]["read_ref"]["arguments"]["record_id"]==services["items"][0]["id"]
            assert atlas["items"][0]["read_ref"]["arguments"]["record_id"]==atlas["items"][0]["id"]
            refs=await tool("search_editorial_knowledge",{"query":"reproducible citation","limit":20})
            assert any(r["slug"]=="guide-citation-evidence" for r in refs["items"])
            guide_row=next(r for r in refs["items"] if r["slug"]=="guide-citation-evidence")
            guide=await follow(guide_row,"read_ref","get_editorial_article","slug","slug")
            assert guide["citation_url"]==O+"/citation-guide/"
            proofv2=await tool("search_synapt",{"kind":"proof","limit":20})
            assert proofv2["matches"]==5 and proofv2["proof_ledger_version"]=="2026-12-13-proof-v2"
            assert proofv2["proof_ledger_sha256"]=="096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"
            d=await tool("get_synapt_record",{"record_id":"proof-eab404621f575c82acd06adf"})
            assert d["record"]["proof_revision"]==2 and d["record"]["proof"]["result"]["live_deployment_confirmed"]
            print("PROOF_VERSION_AND_OVERLAY_PASS",flush=True)
            comp=await tool("get_compatibility_report",{})
            assert len(comp["record"]["results"])==3 and comp["record"]["not_verified"]
    assert seen==EXPECTED
    print("ALL_SIXTEEN_TOOL_ACCEPTANCE_PASS",flush=True)
if __name__=="__main__":asyncio.run(main())
