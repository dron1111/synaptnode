"""MCP adapter for the same bounded navigation engine already used by A2A."""
from gateway import route_public, DirectoryUnavailable

ORIGIN = "https://synaptnode.com"


def navigation_discovery():
    return {
        "page_directory": ORIGIN + "/page-index.json",
        "navigation": {
            "read_only": True,
            "automatic_execution": False,
            "query_max_chars": 200,
            "query_max_words": 32,
            "mcp": {
                "endpoint": ORIGIN + "/mcp",
                "tool": "get_public_links",
                "argument": "route_query",
            },
            "a2a": {
                "endpoint": ORIGIN + "/a2a/v1",
                "method": "SendMessage",
                "text_prefix": "route ",
            },
        },
    }


def route_for_mcp(query):
    """Return identical route data, except for the transport marker."""
    try:
        value = route_public(query)
    except DirectoryUnavailable:
        raise ValueError("Public navigation directory temporarily unavailable") from None
    except ValueError:
        raise ValueError("Route query must contain 1 to 200 characters and at most 32 words") from None
    value["gateway"]["transport"] = "mcp"
    return value


def patch_source(raw):
    """Make only the reviewed additive change; the installer checks the full hash."""
    source = raw.decode("utf-8")
    old_import = 'READ_ONLY=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)\n'
    old_func = '''def get_public_links() -> dict:
    """List public documentation and discovery URLs."""
    return {"origin":ORIGIN,"protocol":ORIGIN+"/protocol",'''
    new_func = '''def get_public_links(route_query: Optional[str] = None) -> dict:
    """List public discovery URLs, or navigate to matching public pages with route_query (Russian, English or exact page URL). Read-only references; no automatic execution."""
    if route_query is not None:
        return route_for_mcp(route_query)
    return {**navigation_discovery(),"origin":ORIGIN,"protocol":ORIGIN+"/protocol",'''
    if source.count(old_import) != 1 or source.count(old_func) != 1:
        raise ValueError("MCP source preimage differs")
    if "from navigation_contract import" in source:
        raise ValueError("Navigation already integrated")
    source = source.replace(old_import,old_import+"\nfrom typing import Optional\nfrom navigation_contract import navigation_discovery, route_for_mcp\n",1)
    source = source.replace(old_func,new_func,1)
    compile(source,"synapt_mcp.py","exec")
    return source.encode("utf-8")
