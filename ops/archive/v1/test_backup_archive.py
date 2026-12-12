import gzip,json,sqlite3,tempfile,unittest
from pathlib import Path
from backup_archive import backup,digest
class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.db=self.root/"guest-pilot.sqlite3";self.out=self.root/"backups"
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE proposals(id TEXT,body TEXT)")
            c.execute("CREATE TABLE articles(id TEXT)")
            c.execute("INSERT INTO proposals VALUES(?,?)",("x","原文 Привет"))
    def test_roundtrip(self):
        before=digest(self.db)
        r=backup(self.db,self.out,reserve=0)
        self.assertTrue(r["restore_verified"])
        self.assertEqual(r["counts"],{"records":1,"articles":0})
        restored=self.root/"restored.sqlite3"
        restored.write_bytes(gzip.decompress((Path(r["snapshot"])/"archive.sqlite3.gz").read_bytes()))
        self.assertEqual(digest(restored),r["sqlite_sha256"])
        with sqlite3.connect(restored) as c:self.assertEqual(c.execute("SELECT body FROM proposals").fetchone()[0],"原文 Привет")
        self.assertEqual(digest(self.db),before)
    def test_rotation_and_unrelated_files(self):
        first=backup(self.db,self.out,keep=1,reserve=0)
        unrelated=self.out/"manual-copy";unrelated.mkdir()
        (unrelated/"file").write_text("preserve")
        second=backup(self.db,self.out,keep=1,reserve=0)
        self.assertFalse(Path(first["snapshot"]).exists())
        self.assertTrue(Path(second["snapshot"]).exists())
        self.assertTrue((unrelated/"file").exists())
    def test_failed_backup_retains_previous(self):
        r=backup(self.db,self.out,reserve=0)
        with self.assertRaises(RuntimeError):backup(self.db,self.out,budget=1,reserve=0)
        self.assertTrue(Path(r["snapshot"]).exists())
    def test_not_private_db(self):
        with self.assertRaises(ValueError):backup(self.root/"community.sqlite3",self.out,reserve=0)
if __name__=="__main__":unittest.main()
