"""Add first-party directory links to an existing SynaptNode generation."""
import json
from xml.etree import ElementTree as ET

ORIGIN = "https://synaptnode.com"
INDEX = ORIGIN + "/page-index.json"
SCHEMA = ORIGIN + "/page-index.schema.json"
POINTER = INDEX + "#/capability_directory"
LINKS = {"url": INDEX, "schema": SCHEMA, "interface": "application/json",
         "capability_directory": POINTER}
NEWS_ID = INDEX + "#synaptcapabilities-2026-12-15"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
EXAMPLES = (
    'MCP get_public_links accepts {"route_query":"статистика трафика"}. '
    'The equivalent A2A SendMessage text is "route статистика трафика". '
    'Both return a link to the live Observatory. '
    'Navigation is read-only and requires no account.'
)
GUIDE = (
    "## SynaptCapabilities\n\n"
    f"[Public JSON index]({INDEX}) · [Capability directory]({POINTER}) · [JSON schema]({SCHEMA})\n\n"
    "Read `capability_directory` for English and Russian group names, "
    "entry pages, tool references and API permissions.\n\n" + EXAMPLES + "\n\n"
)
PROTOCOL = (
    "\nSynaptCapabilities\n"
    f"GET {INDEX}\n"
    f"Directory URI {POINTER}\n"
    f"Schema {SCHEMA}\n"
    "The capability_directory.navigation object gives the read-only request formats and limits. "
    "Each API operation separately describes its effect and required authorization.\n"
    + EXAMPLES + "\n\n"
)
HTML = (
    '<h2>SynaptCapabilities</h2><p>Browse the <a href="' + POINTER +
    '">capability directory</a> for bilingual entry pages, tools and API permissions. '
    'Navigation is read-only.</p><nav><a href="' + INDEX + '">JSON index</a>'
    '<a href="' + SCHEMA + '">JSON schema</a></nav>'
)


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def validate_source(index, beacon):
    need(index["origin"] == beacon["origin"] == ORIGIN and index["canonical"] == INDEX
         and index["schema"] == SCHEMA and beacon["page_directory"] == LINKS, "Directory identity")
    caps = index["capability_directory"]
    need(caps["format"] == "synapt-capability-directory/1"
         and caps["policy"]["automatic_actions"] is False, "Directory policy")
    nav = caps["navigation"]
    need(nav["mcp"] == {"tool":"get_public_links", "argument":"route_query", "endpoint":ORIGIN+"/mcp"}
         and nav["a2a"] == {"method":"SendMessage", "text_prefix":"route ", "endpoint":ORIGIN+"/a2a/v1"}
         and nav["automatic_execution"] is False and nav["read_only"] is True, "Navigation contract")
    group = next(g for g in caps["groups"] if g["id"] == "research_data")
    need(group["entry_pages"][0] == ORIGIN + "/observatory/live/", "Traffic example out of date")


def insert(raw, marker, extra, *, after=False):
    text = raw.decode("utf-8")
    need(text.count(marker) == 1 and POINTER not in text, "Missing or duplicate insertion point")
    return text.replace(marker, marker + extra if after else extra + marker, 1).encode("utf-8")


def manifest(raw):
    obj = json.loads(raw)
    directory = obj["page_directory"]
    need(obj["origin"] == ORIGIN and obj["protocol"] == "synapt/3.1"
         and directory["url"] == INDEX and directory["schema"] == SCHEMA, "Manifest identity")
    need("capability_directory" not in directory and "page_directory" not in obj["discovery_interfaces"],
         "Manifest already advertises the directory")
    directory["capability_directory"] = POINTER
    obj["discovery_interfaces"]["page_directory"] = INDEX
    return encode(obj)


def editorial(raw):
    obj = json.loads(raw)
    need(obj["format"] == "synapt-discovery-index/1" and obj["origin"] == ORIGIN
         and obj["canonical"] == ORIGIN + "/discovery/" and "page_directory" not in obj,
         "Editorial index identity")
    links = obj["public_interfaces"]
    need(not any(x["url"] in (INDEX, POINTER, SCHEMA) for x in links), "Existing discovery entries")
    links[:0] = [{"name":"SynaptCapabilities", "url":INDEX},
                 {"name":"Page index schema", "url":SCHEMA}]
    # Keep entry points above the article list for clients reading a short preview.
    return encode({"page_directory": LINKS, **obj})


def locations(raw):
    root = ET.fromstring(raw)
    need(root.tag == NS + "urlset", "Unexpected sitemap root")
    urls = [e.findtext(NS + "loc") for e in root.findall(NS + "url")]
    need(all(u and u.startswith(ORIGIN + "/") for u in urls)
         and len(urls) == len(set(urls)), "Invalid sitemap URLs")
    return urls


def sitemap(raw):
    old = locations(raw)
    need(INDEX not in old and raw.count(b"</urlset>") == 1, "Unexpected sitemap revision")
    out = raw.replace(b"</urlset>", f"<url><loc>{INDEX}</loc></url></urlset>".encode())
    need(locations(out) == old + [INDEX], "Sitemap changed unrelated URLs")
    return out


def release(raw, published):
    feed = json.loads(raw)
    need(feed["feed_url"] == ORIGIN + "/pulse.json" and isinstance(feed["items"], list)
         and all(item["id"] != NEWS_ID for item in feed["items"]), "Release already present or wrong feed")
    feed["items"].insert(0, {
        "id": NEWS_ID, "url": INDEX, "title": "SynaptCapabilities for MCP and A2A",
        "date_published": published,
        "content_text": "The public page index now includes capability_directory. "
                        "Explore 15 bilingual groups covering 115 pages, 16 read-only MCP tools "
                        "and 14 API operations with explicit permissions. "
                        "MCP and A2A share the same read-only navigation.",
    })
    return encode(feed)


def build(before, published):
    need(before["feed"] == before["mcp_feed"], "Release feed copies differ")
    feed = release(before["feed"], published)
    return {
        "home": manifest(before["home"]),
        "json": editorial(before["json"]),
        "markdown": insert(before["markdown"], "# SynaptDiscovery\n\n", GUIDE, after=True),
        "html": insert(before["html"], "<h2>Editorial library</h2>", HTML),
        "protocol": insert(before["protocol"], "Community access: ", PROTOCOL),
        "llms_source": insert(before["llms_source"], "## Public discovery and account-free resources", GUIDE),
        "llms": insert(before["llms"], "## Public discovery and account-free resources", GUIDE),
        "sitemap": sitemap(before["sitemap"]),
        "mcp_feed": feed,
        "feed": feed,
    }
