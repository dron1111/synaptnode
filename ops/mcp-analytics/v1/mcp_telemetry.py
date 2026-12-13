"""Fixed-category MCP telemetry for the pinned SynaptNode SDK.

Only a known tool name (or unknown), result class, test-marker category and
elapsed-time bucket are recorded. No arguments, request IDs, response data,
raw headers, client identities or exception messages are included.
"""
import asyncio
import sys
import time

from mcp import types
from importlib.metadata import version

PREFIX = "SYNAPT_MCP_METRIC_V1"
KNOWN = frozenset({
    "get_service_description", "get_public_links", "get_public_release_feed",
    "search_editorial_knowledge", "get_editorial_article", "search_public_records",
    "get_public_record", "get_public_thread", "list_public_questions",
    "search_benchmark_results", "compare_protocols", "get_research_dataset",
    "get_observatory_snapshot", "get_compatibility_report",
    "search_synapt", "get_synapt_record",
})
TOOLS = KNOWN | {"unknown"}
OUTCOMES = frozenset({"ok", "error", "interrupted", "unknown"})
CLIENTS = frozenset({"test", "unlabelled", "unknown"})
BUCKETS = ("lt10ms", "lt100ms", "lt1s", "lt5s", "ge5s")

def category(name):
    return name if isinstance(name, str) and name in KNOWN else "unknown"

def test_category(server):
    try:
        request = server.get_context().request_context.request
        if request is None:
            return "unknown"
        headers = request.headers
        value = headers.get("user-agent", "")
        if not isinstance(value, str):
            return "unknown"
        return "test" if "synaptnode-stats-test" in value.lower() else "unlabelled"
    except Exception:
        return "unknown"

def duration_bucket(seconds):
    if seconds < 0.01:
        return BUCKETS[0]
    if seconds < 0.1:
        return BUCKETS[1]
    if seconds < 1:
        return BUCKETS[2]
    if seconds < 5:
        return BUCKETS[3]
    return BUCKETS[4]

def result_category(result):
    value = getattr(result, "root", None)
    if isinstance(value, types.CallToolResult):
        return "error" if value.isError else "ok"
    return "unknown"

def emit(tool, outcome, client, bucket):
    # Closed allowlists even for internal callers; never interpolate raw values.
    if tool not in TOOLS or outcome not in OUTCOMES or client not in CLIENTS or bucket not in BUCKETS:
        return
    try:
        print(PREFIX, tool, outcome, client, bucket, flush=True)
    except Exception:
        # Instrumentation must not change a tool's result.
        pass

def instrument_handler(server, original, sink=emit, clock=time.monotonic):
    async def wrapped(request):
        tool=category(request.params.name)
        client=test_category(server)
        started=clock()
        outcome="unknown"
        try:
            result=await original(request)
            outcome=result_category(result)
            return result
        except asyncio.CancelledError:
            outcome="interrupted"
            raise
        except Exception:
            outcome="error"
            raise
        finally:
            try:
                sink(tool,outcome,client,duration_bucket(max(0,clock()-started)))
            except Exception:
                pass
    return wrapped

def install_mcp_telemetry(server):
    # Verified against the installed 1.30.0 handler API. Fail closed on version
    # drift rather than silently instrumenting a different SDK implementation.
    if version("mcp") != "1.30.0":
        raise RuntimeError("MCP telemetry needs review for this SDK version")
    handlers=server._mcp_server.request_handlers
    original=handlers[types.CallToolRequest]
    if getattr(original, "_synapt_metric_v1", False):
        raise RuntimeError("MCP telemetry already installed")
    actual={t.name for t in server._tool_manager.list_tools()}
    if actual != KNOWN:
        raise RuntimeError("MCP telemetry tool allowlist needs review")
    wrapped=instrument_handler(server,original)
    wrapped._synapt_metric_v1=True
    handlers[types.CallToolRequest]=wrapped
