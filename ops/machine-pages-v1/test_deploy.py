import json
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy as d

class MachinePagesTests(unittest.TestCase):
    def setUp(self):
        self.c=d.load_config()
        self.routes=self.c["routes"]

    def test_inventory(self):
        self.assertEqual(len(self.routes),85)
        self.assertEqual(len(self.c["existing_json_pages"]),30)
        self.assertEqual(len({r["path"] for r in self.routes}),85)
        self.assertTrue(all(not r["path"].startswith("/api/") for r in self.routes))

    def test_exact_native_targets(self):
        mapping={r["path"]:r.get("source") for r in self.routes}
        self.assertEqual(mapping["/observatory/live/"],"/observatory/live.json")
        self.assertEqual(mapping["/knowledge/openapi-contracts/"],"/content/articles/openapi-contracts.json")
        self.assertEqual(mapping["/academy/ru/evidence.html"],"/academy/lessons/evidence.json")
        self.assertEqual(mapping["/research-exchange/"],"/research-exchange/index.json")

    def test_map_get_head_only(self):
        s=d.render_maps(self.routes).decode()
        self.assertIn("volatile;",s)
        self.assertIn("html 0;",s)
        self.assertIn("original 0;",s)
        self.assertEqual(s.count('"GET:1:'),85)
        self.assertEqual(s.count('"HEAD:1:'),85)
        self.assertNotIn("POST:1:",s)
        self.assertNotIn("http_user_agent",s)

    def test_html_discovery(self):
        text="location = /one/ { rewrite ^ /_old/index.html last; }\nlocation = /_old/index.html {\nlocation = /academy/en/index.html {\n"
        self.assertEqual(d.discover_html([text]),{"/one/","/academy/en/index.html"})

    def test_patch_site_refuses_duplicates(self):
        data=b"server {\n    server_name synaptnode.com;\n}\n"
        result=d.patch_site(data)
        self.assertIn(str(d.MAPS).encode(),result)
        self.assertIn(str(d.ROUTE_CONF).encode(),result)
        with self.assertRaises(RuntimeError):d.patch_site(result)

    def test_generated_descriptors(self):
        r=next(r for r in self.routes if r["path"]=="/publish/")
        x=d.document(r)
        self.assertEqual(x["human_view"],d.ORIGIN+"/publish/?view=html")
        self.assertTrue(x["read_only"])
        self.assertFalse(x["publication"]["automatic_submission"])
        self.assertEqual(x["publication"]["endpoint"],d.ORIGIN+"/api/guest/v1/proposals")

    def test_index_preserves_specialized_formats(self):
        sources={r["source"] for r in self.routes if r["kind"]=="native_json"}|set(self.c["existing_json_pages"])
        fetched={p:("application/json",d.encode({"format":"native-test/1"})) for p in sources}
        docs,index=d.build(self.c,fetched)
        self.assertEqual(index["counts"]["pages"],115)
        self.assertEqual(index["counts"]["converted_html_routes"],85)
        self.assertEqual(len(index["pages"]),115)
        r=next(r for r in index["pages"] if r["path"]=="/proof/v2/")
        self.assertEqual(r["data_format"],"native-test/1")
        self.assertEqual(r["data_url"],d.ORIGIN+"/proof/v2/index.json")
        self.assertIn("page-index.schema.json",docs)

    def test_home_additive_and_browser_link(self):
        obj={"protocol":"synapt/3.1","sentinel":42,"guest_access":{"browser_submission":{"url":d.ORIGIN+"/publish/"}}}
        x=json.loads(d.update_home(d.encode(obj),{"counts":{"pages":115}}))
        self.assertEqual(x["sentinel"],42)
        self.assertEqual(x["guest_access"]["browser_submission"]["url"],d.ORIGIN+"/publish/?view=html")
        self.assertEqual(x["page_directory"]["url"],d.ORIGIN+d.INDEX)

    def test_no_direct_internal_route(self):
        s=d.render_routes().decode()
        self.assertIn("internal;",s)
        self.assertIn("limit_except GET { deny all; }",s)
        self.assertIn("rewrite ^ $synapt_machine_v1_target last;",s)
        self.assertNotIn("proxy_pass",s)

    def test_reload_readiness_waits_for_old_worker_to_finish(self):
        index = {"format":"new-generation"}
        attempts = []
        def response(path):
            if path == d.INDEX:
                attempts.append(path)
                if len(attempts) == 1:
                    raise RuntimeError("HTTP 404: old worker")
                return "application/json", d.encode(index)
            if path.endswith("?view=html"):
                return "text/html", b"<html>original</html>"
            return "application/json", d.encode({"format":"native"})
        with patch.object(d, "get", side_effect=response), patch.object(d.time, "sleep"):
            d.wait_for_generation(index)
        self.assertEqual(len(attempts), 3)

    def test_reload_readiness_rejects_wrong_representation(self):
        with patch.object(d, "get", return_value=("text/html", b"<html>old</html>")):
            with self.assertRaisesRegex(RuntimeError, "NEW_NGINX_GENERATION_NOT_READY"):
                d.wait_for_generation({}, timeout=0)
