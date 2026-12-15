"""Only the actual patched discovery function is loaded, in an isolated stdio MCP server."""
import ast
from pathlib import Path
from typing import Optional
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from navigation_contract import navigation_discovery, route_for_mcp

ORIGIN="https://synaptnode.com"
READ_ONLY=ToolAnnotations(readOnlyHint=True, destructiveHint=False,idempotentHint=True,openWorldHint=False)
server=FastMCP("SynaptNode Discovery")
source=Path(__file__).with_name("candidate_synapt_mcp.py").read_text(encoding="utf-8")
tree=ast.parse(source)
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="get_public_links"]
if len(nodes)!=1:raise RuntimeError("Unexpected candidate discovery function")
exec(compile(ast.Module(body=nodes,type_ignores=[]),"candidate-discovery","exec"))
if __name__=="__main__":
    server.run(transport="stdio")
