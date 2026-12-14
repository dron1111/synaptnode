"""Verify actual installed historical snapshot and pinned Lab experiments with installed SDK."""
import asyncio,json
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from research_tools import register_research_tools,ResearchSnapshot
from lab_experiments import run_experiment
ROOT=Path(__file__).resolve().parent
def main():
    expected=json.loads((ROOT/"LAB_RESULTS.json").read_text())["results"]
    for r in expected:
        assert run_experiment(r["experiment_id"])==r
        print("ACTUAL_LAB_RESULT_PASS",r["experiment_id"],r["passed"],r["result_sha256"],flush=True)
    s=ResearchSnapshot()
    assert s.benchmark()["matches"]==4
    m=FastMCP("SynaptLab QA")
    register_research_tools(m,ToolAnnotations(readOnlyHint=True,destructiveHint=False))
    tools=asyncio.run(m.list_tools())
    assert {t.name for t in tools}=={"search_benchmark_results","compare_protocols","get_research_dataset","get_observatory_snapshot","get_compatibility_report"}
    t=next(t for t in tools if t.name=="search_benchmark_results")
    assert "experiment" in t.inputSchema["properties"] and "experiment" not in t.inputSchema.get("required",[])
    assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in tools)
    print("LAB_ACTUAL_SNAPSHOT_AND_SDK_PASS",flush=True)
if __name__=="__main__":main()
