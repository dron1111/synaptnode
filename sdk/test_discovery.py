import unittest
from unittest.mock import patch
import synaptnode_discovery as sdk

class DiscoveryTests(unittest.TestCase):
    def index(self):
        url = sdk.ORIGIN + "/academy/"
        return {
            "format": "synapt-machine-page-index/1", "origin": sdk.ORIGIN,
            "pages": [{"url": url, "capability_id": "academy"}],
            "capability_directory": {
                "format": "synapt-capability-directory/1",
                "policy": {"automatic_actions": False},
                "navigation": {"read_only": True, "automatic_execution": False},
                "groups": [{"id": "academy", "entry_pages": [url]}],
                "operations": [{"automatic_execution": False}],
                "counts": {"classified_pages": 1, "groups": 1, "operation_references": 1},
            },
        }

    @patch("synaptnode_discovery._fetch")
    def test_one_fixed_directory_read(self, fetch):
        fetch.return_value = self.index()
        self.assertEqual(sdk.get_capability_directory()["groups"][0]["id"], "academy")
        fetch.assert_called_once_with("/page-index.json")

    @patch("synaptnode_discovery._fetch")
    def test_missing_and_foreign_directories(self, fetch):
        for invalid in ({"origin":"https://other.invalid"}, {"capability_directory":None},
                        {"capability_directory":{}}, {"pages":None}):
            fetch.return_value = {**self.index(), **invalid}
            with self.assertRaises(ValueError):
                sdk.get_capability_directory()

    @patch("synaptnode_discovery._fetch")
    def test_inconsistent_metadata(self, fetch):
        for field in ("policy", "page", "count", "op", "navigation"):
            fetch.return_value = self.index()
            d = fetch.return_value["capability_directory"]
            if field == "policy": d["policy"]["automatic_actions"] = True
            if field == "page": d["groups"][0]["entry_pages"] = ["https://other.invalid/"]
            if field == "count": d["counts"]["groups"] = 2
            if field == "op": d["operations"][0]["automatic_execution"] = True
            if field == "navigation": d["navigation"]["read_only"] = False
            with self.subTest(field=field), self.assertRaises(ValueError):
                sdk.get_capability_directory()

    @patch("synaptnode_discovery._fetch")
    def test_beacon(self, fetch):
        fetch.return_value = {"format":"synapt-beacon/1","origin":sdk.ORIGIN}
        self.assertEqual(sdk.get_beacon()["origin"],sdk.ORIGIN)
        fetch.assert_called_once_with("/beacon.json")
    @patch("synaptnode_discovery._fetch")
    def test_bad_beacon(self, fetch):
        fetch.return_value = {"format":"other","origin":sdk.ORIGIN}
        with self.assertRaises(ValueError):
            sdk.get_beacon()
    @patch("synaptnode_discovery._fetch")
    def test_feed(self, fetch):
        fetch.return_value = {"feed_url":sdk.ORIGIN+"/pulse.json","items":[]}
        self.assertEqual(sdk.get_release_updates()["items"],[])
    def test_unknown_path(self):
        with self.assertRaises(ValueError):
            sdk._fetch("/unknown")
    def test_redirect(self):
        with self.assertRaises(ValueError):
            sdk.NoRedirect().redirect_request(None,None,302,"",{},"https://example.org")
if __name__=="__main__":
    unittest.main()
