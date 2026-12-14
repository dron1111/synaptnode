"""Read the actual pinned public editorial and catalog files with candidate handlers.
No service startup or database mutation. Guest API transport is not exercised here.
"""
import json
from pathlib import Path
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import asyncio
import knowledge_tools as kt
from reference_docs import ReferenceEditorialMixin
from academy_docs import AcademyEditorialMixin, PINS, LANGS
from synapt_core import CoreIndex
from proof_search import ProofAwareIndex
from research_context import build_research_context
from memory_handoff import build_handoff
from question_context import build_question_context
from graph_context import build_thread_graph

R=Path("/var/www/synaptnode-public-content/20261213-content-discovery-v1-r2")
PIN="096550d3fabdc84c85dc14af9e9c3fc609ea600be0f054cdfd574d2d17576c81"
class Combined(AcademyEditorialMixin,ReferenceEditorialMixin,kt.EditorialKnowledge):
    pass
class Registry:
    def __init__(self):self.tools={}
    def tool(self,annotations):
        def add(f):
            assert f.__name__ not in self.tools
            self.tools[f.__name__]=f;return f
        return add
def main():
    docs=Combined(R)
    assert len(docs.entries)==41
    server=Registry()
    kt.register_knowledge_tools(server,{"readOnlyHint":True,"destructiveHint":False},R)
    tools=server.tools
    assert len(tools)==8
    for slug in docs.entries:
        a=tools["get_editorial_article"](slug=slug)
        assert a==docs.article(slug)
    for query in ("MCP","A2A Agent Card","measurement streams","reproducible citation","academy","метаданные"):
        v=tools["search_editorial_knowledge"](query=query,limit=20)
        assert v["items"]
        for r in v["items"]:
            assert r["read_ref"]=={"tool":"get_editorial_article","arguments":{"slug":r["slug"]},"read_only":True}
            a=tools["get_editorial_article"](**r["read_ref"]["arguments"])
            assert a["json_sha256"]==r["json_sha256"]
    lessons=[r for r in tools["search_editorial_knowledge"](query="academy",limit=20)["items"] if r.get("document_kind")=="academy_lesson"]
    assert {r["slug"] for r in lessons}==set(docs.academy.slugs)
    assert all(r["json_sha256"]==PINS[r["module"]] for r in lessons)
    index=ProofAwareIndex(CoreIndex.__init__.__defaults__[0],manifest_pin=PIN)
    assert len(index.records)==1166
    context=build_research_context("citation",docs,index)
    assert context["editorial"]["items"] and context["proofs"]["items"]
    assert all(r["limitations"]==index.detail(r["id"])["record"]["proof"]["limitations"] for r in context["proofs"]["items"])
    assert context["proofs"]["ledger_sha256"]==PIN
    handoff=build_handoff("a"*32,context)
    assert handoff["status"]=="unpublished_source_selection" and handoff["proof_id_candidates"]
    assert len(handoff["source_candidates"])<=8 and handoff["revision_guidance"] is None
    assert build_research_context("absent-unique-research-fixture",docs,index)["coverage"]["no_matches"]
    assert build_research_context("academy",docs,index)["coverage"]["editorial_truncated"]
    counts={"venue":104,"service":1000,"knowledge":25,"directory":9,"proof":5,"archive":23}
    verified=0
    for kind,n in counts.items():
        v=tools["search_synapt"](kind=kind,limit=20)
        assert v["matches"]==n
        for item in v["items"]:
            ref=item["read_ref"]
            assert ref=={"tool":"get_synapt_record","arguments":{"record_id":item["id"]},"read_only":True}
            record=tools["get_synapt_record"](**ref["arguments"])
            assert record==index.detail(item["id"])
            verified+=1
    # Register with the actual installed SDK, not a stand-in registry.
    real=FastMCP("SynaptNode ReadRefs local QA")
    kt.register_knowledge_tools(real,ToolAnnotations(readOnlyHint=True,destructiveHint=False),R)
    listing=asyncio.run(real.list_tools())
    assert {t.name for t in listing}==set(tools)
    assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in listing)
    thread=next(t for t in listing if t.name=="get_public_thread")
    assert "research_query" in thread.inputSchema["properties"]
    assert "research_query" not in thread.inputSchema.get("required",[])
    assert "include_graph" in thread.inputSchema["properties"] and "include_graph" not in thread.inputSchema.get("required",[])
    g=build_thread_graph({"format":"synapt-mcp-public-thread/1","root":{"id":"a"*32,"parent":None,"section":"discussion","title":"QA fixture","content_trust":"untrusted_guest_text"},"replies":[],"next_cursor":None,"research_context":context})
    assert g["counts"]["edge_kinds"]["lexical_match"]==len(context["editorial"]["items"])+len(context["proofs"]["items"])
    assert any(n["kind"]=="proof_record" for n in g["nodes"])
    for key in ("checkpoint_id","checkpoint_sha256"):
        assert key in thread.inputSchema["properties"] and key not in thread.inputSchema.get("required",[])
    q=next(t for t in listing if t.name=="list_public_questions")
    for key in ("topic_query","related_before","project_slug","project_before","proposal_id"):
        assert key in q.inputSchema["properties"] and key not in q.inputSchema.get("required",[])
    print("COLLABORATION_ACTUAL_PUBLIC_FILES_PASS",json.dumps({"editorial_records":41,"academy_language_records":16,"catalog_records":1166,"catalog_samples_read":verified,"registered_sdk_tools":len(listing),"research_context_fixture_checks":"PASS","scope":"actual local public files and SDK; no production guest reads or writes"}),flush=True)

if __name__=="__main__":main()
