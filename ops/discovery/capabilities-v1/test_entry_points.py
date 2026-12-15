import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import entry_points as e
import publish as p

STAMP = "2026-12-15T00:00:00+00:00"


def examples():
    origin = e.ORIGIN
    home = e.encode({"origin":origin, "protocol":"synapt/3.1", "discovery_interfaces":{"foo":42},
                     "page_directory":{"url":e.INDEX, "schema":e.SCHEMA, "counts":{"pages":115}}})
    catalog = e.encode({"origin":origin, "format":"synapt-discovery-index/1", "canonical":origin+"/discovery/",
                        "articles":[{"slug":"kept","json_sha256":"a"*64}],
                        "public_interfaces":[{"url":origin+"/mcp"}]})
    feed = e.encode({"feed_url":origin+"/pulse.json", "items":[{"id":"previous"}]})
    llms = b"# Intro\n## Public discovery and account-free resources\n## Other\n"
    return {"home":home, "json":catalog, "llms":llms, "llms_source":llms+b"More\n",
            "markdown":b"# SynaptDiscovery\n\nArchive", "html":b"<h2>Editorial library</h2>Archive",
            "protocol":b"# Test\nCommunity access: existing", "feed":feed, "mcp_feed":feed,
            "sitemap":b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                      b'<url><loc>https://synaptnode.com/</loc></url></urlset>'}


class EntryPoints(unittest.TestCase):
    def setUp(self):
        self.before = examples()
        self.after = e.build(self.before, STAMP)

    def test_only_declared_targets(self):
        self.assertEqual(self.before, examples())
        self.assertEqual(set(self.after), set(p.FILES))
        self.assertEqual(set(p.PIN), set(p.FILES))
        self.assertTrue(set(p.PROTECTED).isdisjoint(p.PUBLIC))

    def test_manifest_and_editorial_preserved(self):
        home = json.loads(self.after["home"])
        self.assertEqual(home["discovery_interfaces"].pop("page_directory"), e.INDEX)
        self.assertEqual(home["page_directory"].pop("capability_directory"), e.POINTER)
        self.assertEqual(home, json.loads(self.before["home"]))
        index = json.loads(self.after["json"])
        self.assertEqual(index.pop("page_directory"), e.LINKS)
        self.assertEqual([x["url"] for x in index["public_interfaces"][:2]], [e.INDEX,e.SCHEMA])
        del index["public_interfaces"][:2]
        self.assertEqual(index, json.loads(self.before["json"]))

    def test_alternate_views_are_additive(self):
        for key, block in (("markdown",e.GUIDE),("html",e.HTML),("llms",e.GUIDE),
                           ("llms_source",e.GUIDE),("protocol",e.PROTOCOL)):
            self.assertEqual(self.after[key].count(e.POINTER.encode()), 1)
            self.assertEqual(self.after[key].replace(block.encode(), b""), self.before[key])

    def test_sitemap_and_mirrored_feed(self):
        self.assertEqual(e.locations(self.after["sitemap"]), [e.ORIGIN+"/", e.INDEX])
        self.assertEqual(self.after["feed"], self.after["mcp_feed"])
        f = json.loads(self.after["feed"])
        self.assertEqual(f["items"].pop(0)["id"], e.NEWS_ID)
        self.assertEqual(f, json.loads(self.before["feed"]))

    def test_refuse_duplicates_and_missing_markers(self):
        for key in self.after:
            with self.subTest(key=key), self.assertRaises(ValueError):
                e.build({**self.before, key:self.after[key]}, STAMP)
        with self.assertRaises(ValueError):
            e.build({**self.before, "protocol":b"changed"}, STAMP)
        with self.assertRaises(ValueError):
            e.release(self.after["feed"], STAMP)

    def test_navigation_contract(self):
        root = Path(__file__).resolve().parents[3]
        beacon = json.loads((root / "beacon.json").read_bytes())
        self.assertEqual(beacon, json.loads((root / "beacon.min.json").read_bytes()))
        self.assertEqual(beacon["page_directory"], e.LINKS)
        nav = {"automatic_execution":False, "read_only":True,
               "mcp":{"tool":"get_public_links","argument":"route_query","endpoint":e.ORIGIN+"/mcp"},
               "a2a":{"method":"SendMessage","text_prefix":"route ","endpoint":e.ORIGIN+"/a2a/v1"}}
        index = {"origin":e.ORIGIN, "canonical":e.INDEX, "schema":e.SCHEMA,
                 "capability_directory":{"format":"synapt-capability-directory/1",
                     "policy":{"automatic_actions":False},"navigation":nav,
                     "groups":[{"id":"research_data", "entry_pages":[e.ORIGIN+"/observatory/live/"]}]}}
        e.validate_source(index, beacon)
        nav["automatic_execution"] = True
        with self.assertRaises(ValueError):
            e.validate_source(index, beacon)


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.before = examples()
        self.after = e.build(self.before, STAMP)
        files = {k:root/k for k in self.before}
        for key, path in files.items():
            path.write_bytes(self.before[key])
            path.chmod(0o640)
        env = patch.multiple(p, FILES=files, BACKUPS=root)
        env.start()
        self.addCleanup(env.stop)

    def test_success_and_backup(self):
        with patch.object(p,"verify") as verify:
            p.commit(self.before, self.after, STAMP)
            verify.assert_called_once_with(self.after)
        receipts = list(p.BACKUPS.glob("*/receipt.json"))
        self.assertEqual(len(receipts), 1)
        for key, path in p.FILES.items():
            self.assertEqual(p.read(path), self.after[key])
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            self.assertEqual((receipts[0].parent / (key+".pre")).read_bytes(), self.before[key])

    def test_rollback_all_files(self):
        with patch.object(p,"verify",side_effect=ValueError("test mismatch")):
            with self.assertRaisesRegex(ValueError, "test mismatch"):
                p.commit(self.before, self.after, STAMP)
        self.assertEqual({k:p.read(f) for k,f in p.FILES.items()}, self.before)
        self.assertFalse(list(p.BACKUPS.glob("*/receipt.json")))

    def test_concurrent_change_not_overwritten(self):
        p.FILES["protocol"].write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Concurrent"):
            p.commit(self.before, self.after, STAMP)
        self.assertEqual(p.FILES["protocol"].read_bytes(), b"changed")
        self.assertEqual(p.FILES["home"].read_bytes(), self.before["home"])

    def test_rollback_keeps_unrelated_newer_edit(self):
        def changed(_):
            p.FILES["protocol"].write_bytes(b"newer")
            raise RuntimeError("drift")
        with patch.object(p, "verify", side_effect=changed):
            with self.assertRaisesRegex(RuntimeError, "Rollback requires review"):
                p.commit(self.before, self.after, STAMP)
        self.assertEqual(p.FILES["protocol"].read_bytes(), b"newer")
        for key in set(p.FILES) - {"protocol"}:
            self.assertEqual(p.read(p.FILES[key]), self.before[key])


if __name__ == "__main__":
    unittest.main()
