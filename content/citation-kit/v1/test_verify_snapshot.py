"""Tests against an exact local copy of the published files. No network."""
import argparse
import shutil
import tempfile
import unittest
from pathlib import Path
from verify_snapshot import EXPECTED,VERSION,verify,pinned_read

SNAPSHOT=None
class Tests(unittest.TestCase):
    def test_exact_snapshot(self):
        r=verify(SNAPSHOT)
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(r["snapshot"],VERSION)
        self.assertEqual(len(r["checked_files"]),3)
        self.assertEqual(r["editorial_metadata_records"],21)
        self.assertEqual(r["historical_test_suite_records"],4)
        self.assertEqual(r["csv_suite_records"],4)
        self.assertTrue(r["suite_counts_agree"])
    def test_fixed_names(self):
        with self.assertRaises(ValueError):pinned_read(SNAPSHOT,"other.json")
    def test_changed_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            for name in EXPECTED:shutil.copyfile(SNAPSHOT/name,target/name)
            (target/"manifest.json").write_bytes(b"{}")
            with self.assertRaises(ValueError):verify(target)
    def test_same_size_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            for name in EXPECTED:shutil.copyfile(SNAPSHOT/name,target/name)
            file=target/(VERSION+".json");b=bytearray(file.read_bytes());b[-1]^=1;file.write_bytes(b)
            with self.assertRaises(ValueError):verify(target)
    def test_extra_byte_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            for name in EXPECTED:shutil.copyfile(SNAPSHOT/name,target/name)
            with (target/(VERSION+".csv")).open("ab") as f:f.write(b"\n")
            with self.assertRaises(ValueError):verify(target)
    def test_missing_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            for name in EXPECTED:
                if name!="manifest.json":shutil.copyfile(SNAPSHOT/name,target/name)
            with self.assertRaises(ValueError):verify(target)
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)
            for name in EXPECTED:shutil.copyfile(SNAPSHOT/name,target/name)
            path=target/"manifest.json";path.unlink();path.symlink_to(SNAPSHOT/"manifest.json")
            with self.assertRaises(ValueError):verify(target)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    SNAPSHOT=p.parse_args().directory.resolve()
    unittest.main(argv=["test_verify_snapshot"],verbosity=2)
