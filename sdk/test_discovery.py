import unittest
from unittest.mock import patch
import synaptnode_discovery as sdk

class DiscoveryTests(unittest.TestCase):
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
