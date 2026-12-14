import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

MODULE = Path(__file__).with_name("deploy_workspace.py")
SPEC = importlib.util.spec_from_file_location("deploy_workspace", MODULE)
DEPLOY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEPLOY)


class DeploymentWorkspaceTests(unittest.TestCase):
    def test_pinned_sources_match_static_targets(self):
        self.assertEqual(set(DEPLOY.SOURCE_SHA256), set(DEPLOY.STATIC_TARGETS))
        self.assertEqual(len(DEPLOY.SOURCE_SHA256), 11)
        self.assertEqual(len(set(DEPLOY.SOURCE_SHA256.values())), 11)

    def test_llms_update_is_idempotent(self):
        original = b"# SynaptNode\n\n- [SynaptResearch Exchange](https://synaptnode.com/research-exchange/)\n"
        once = DEPLOY.update_llms(original)
        twice = DEPLOY.update_llms(once)
        self.assertEqual(once, twice)
        self.assertEqual(once.count(DEPLOY.WORKSPACE_URL.encode()), 1)

    def test_llms_update_refuses_missing_anchor(self):
        with self.assertRaises(RuntimeError):
            DEPLOY.update_llms(b"# unrelated")

    def test_mcp_link_patch_is_exact_and_idempotence_is_not_silent(self):
        source = 'links={"research_exchange_report_template":ORIGIN+"/research-exchange/report-template.json"}'
        updated = DEPLOY.update_mcp_source(source.encode()).decode()
        self.assertIn('"research_exchange_workspace":ORIGIN+"/research-exchange/workspace/"', updated)
        with self.assertRaises(RuntimeError):
            DEPLOY.update_mcp_source(updated.encode())

    def test_home_and_catalog_metadata(self):
        home = {
            "public_content": {"sections": {}},
            "research_center": {"exchange": {}},
            "research_exchange": {}
        }
        DEPLOY.update_home(home)
        self.assertEqual(home["public_content"]["sections"]["research_workspace"], DEPLOY.WORKSPACE_URL)
        self.assertEqual(home["research_center"]["exchange"]["workspace"], DEPLOY.WORKSPACE_URL)
        self.assertEqual(home["research_exchange"]["workspace"], DEPLOY.WORKSPACE_URL)
        catalog = {"research_center": {"exchange": {}}, "research_exchange": {}, "resources": []}
        DEPLOY.update_catalog(catalog)
        self.assertEqual(catalog["research_exchange"]["workspace"], DEPLOY.WORKSPACE_URL)
        self.assertEqual(sum(r.get("url") == DEPLOY.WORKSPACE_URL for r in catalog["resources"]), 1)
        DEPLOY.update_catalog(catalog)
        self.assertEqual(sum(r.get("url") == DEPLOY.WORKSPACE_URL for r in catalog["resources"]), 1)

    def test_sitemap_update_is_valid_and_idempotent(self):
        original = b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://synaptnode.com/research-exchange/</loc></url></urlset>'
        once = DEPLOY.update_sitemap(original)
        twice = DEPLOY.update_sitemap(once)
        root = ET.fromstring(once)
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        locs = [n.text for n in root.findall(".//" + ns + "loc")]
        self.assertIn(DEPLOY.WORKSPACE_URL, locs)
        self.assertEqual(locs.count(DEPLOY.WORKSPACE_URL), 1)
        self.assertEqual(ET.fromstring(twice).tag, root.tag)

    def test_sitemap_without_namespace(self):
        original = b'<urlset><url><loc>https://synaptnode.com/research-exchange/</loc></url></urlset>'
        result = DEPLOY.update_sitemap(original)
        root = ET.fromstring(result)
        locs = [n.text for n in root.findall(".//loc")]
        self.assertIn(DEPLOY.WORKSPACE_URL, locs)

    def test_nginx_routes_are_get_only_and_internal_index_is_private(self):
        self.assertIn("location = /research-exchange/workspace/ {", DEPLOY.SNIPPET)
        self.assertIn("location = /_synapt_research_exchange_workspace_v1/index.html {", DEPLOY.SNIPPET)
        self.assertIn("internal;", DEPLOY.SNIPPET)
        self.assertGreaterEqual(DEPLOY.SNIPPET.count("limit_except GET { deny all; }"), 3)
        self.assertIn("frame-ancestors 'none'", DEPLOY.SNIPPET)
        self.assertIn("form-action 'none'", DEPLOY.SNIPPET)


    def test_external_mcp_acceptance_uses_official_session_client(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertIn("from mcp import ClientSession", source)
        self.assertIn("streamablehttp_client", source)
        self.assertIn('value.get("research_exchange_workspace") == "https://synaptnode.com/research-exchange/workspace/"', source)
        self.assertNotIn("mcp_request(", source)
        self.assertIn('"mcp_tools": len(tools)', source)


    def test_external_mcp_tool_count_is_parsed_from_sdk_output(self):
        source = MODULE.read_text(encoding="utf-8")
        self.assertIn('line.startswith("MCP_READ_ONLY_TOOLS=")', source)
        self.assertIn('"mcp_tools": tool_count', source)
        self.assertNotIn('"mcp_tools": len(tools)', source)
\n    def test_patch_json_file_writes_valid_json_without_touching_source(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.json"
            path.write_text('{"resources":[]}', encoding="utf-8")
            output = DEPLOY.patch_json_file(path, lambda value: value.update({"workspace": DEPLOY.WORKSPACE_URL}))
            self.assertEqual(path.read_text(encoding="utf-8"), '{"resources":[]}')
            self.assertEqual(__import__("json").loads(output)["workspace"], DEPLOY.WORKSPACE_URL)


if __name__ == "__main__":
    unittest.main()
