import json
from pathlib import Path
import tempfile
import unittest
from ledger import Ledger
import public
import release_wallet as release


class ContractTest(unittest.TestCase):
    def test_owner_contract(self):
        with tempfile.TemporaryDirectory() as d:
            db = Ledger(Path(d)/"synapt-economy.sqlite3")
            db.init()
            old = {"page":public.documents(db)["economy.json"],"routes":b"# old\n",
                   "home":b'{"synapt_economy":{"owner_access":false},"other":"ok"}'}
            out = release.metadata(old)
            page = json.loads(out["page"])
            self.assertTrue(page["owner_access"]["enabled"])
            self.assertFalse(any(page[k] for k in ("public_wallet_creation","public_transfers",
                                                    "public_rewards","real_world_redemption")))
            self.assertEqual(json.loads(out["home"])["other"],"ok")
            self.assertEqual(set(page["owner_access"]["operations"]),set(release.w.ACTIONS))
            self.assertTrue(out["routes"].startswith(old["routes"]))
            self.assertFalse(b"sqlite" in out["routes"])
            with self.assertRaises(RuntimeError):
                release.metadata(out)
