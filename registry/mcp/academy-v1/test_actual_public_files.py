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
    print("ACADEMY_ACTUAL_PUBLIC_FILES_PASS",json.dumps({"editorial_records":41,"academy_language_records":16,"catalog_records":1166,"catalog_samples_read":verified,"registered_sdk_tools":len(listing),"scope":"actual local public files and SDK; no production guest reads or writes"}),flush=True)

if __name__=="__main__":main()
