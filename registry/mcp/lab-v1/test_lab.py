import ast,copy,hashlib,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from lab_experiments import run_experiment,canonical,PIN,load,EXPERIMENTS
import research_tools
from run_lab import ARCHIVE
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()=="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f"
        with zipfile.ZipFile(ARCHIVE) as z:
            for n in z.namelist():
                p="public/unified-search/catalog/"
                if n.startswith(p) and n!=p:
                    leaf=n[len(p):];assert "/" not in leaf and leaf not in (".","..")
                    (cls.root/leaf).write_bytes(z.read(n))
    def run_lab(self,k):return run_experiment(k,root=self.root)
    def test_index_no_file_io(self):
        v=run_experiment("list",root=Path("/nonexistent"))
        self.assertEqual({e["id"] for e in v["experiments"]},set(EXPERIMENTS))
        self.assertEqual(v["snapshot_sha256"],PIN)
    def test_integrity(self):
        v=self.run_lab("catalog-integrity-v1")
        self.assertEqual((v["passed"],v["total"],v["status"]),(8,8,"PASS"))
        self.assertEqual(v["input"]["manifest_sha256"],PIN)
    def test_search_consistency(self):
        v=self.run_lab("search-consistency-v1")
        self.assertEqual((v["passed"],v["total"],v["status"]),(12,12,"PASS"))
    def test_stable_digest(self):
        for k in EXPERIMENTS:
            a=self.run_lab(k);self.assertEqual(a,self.run_lab(k))
            d=a.pop("result_sha256")
            self.assertEqual(d,hashlib.sha256(canonical(a)).hexdigest())
    def test_no_external_io_or_writes(self):
        before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()}
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("urllib.request.urlopen",side_effect=AssertionError("network disabled")):
            for k in EXPERIMENTS:self.run_lab(k)
        self.assertEqual(before,{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir()})
    def test_invalid_experiment(self):
        for e in (None,True,[],{},"../x","https://example.org/","unknown"):
            with self.assertRaises(ValueError):run_experiment(e,root=self.root)
    def copied(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        return Path(shutil.copytree(self.root,Path(t.name)/"catalog"))
    def test_tampered_manifest(self):
        r=self.copied();p=r/"manifest.json";p.write_bytes(p.read_bytes()+b" ")
        with self.assertRaises(ValueError):run_experiment("catalog-integrity-v1",root=r)
    def test_tampered_shard(self):
        r=self.copied();p=next(r.glob("service-*.jsonl"));p.write_bytes(p.read_bytes()+b" ")
        with self.assertRaises(ValueError):run_experiment("search-consistency-v1",root=r)
    def test_missing_and_symlink(self):
        r=self.copied();p=next(r.glob("service-*.jsonl"));n=p.name;p.unlink()
        with self.assertRaises(ValueError):run_experiment("catalog-integrity-v1",root=r)
        p.symlink_to(self.root/n)
        with self.assertRaises(ValueError):run_experiment("catalog-integrity-v1",root=r)
    def test_tool_registration_and_legacy_result(self):
        class Fake:
            def __init__(self):self.tools={}
            def tool(self,annotations):
                def add(f):self.tools[f.__name__]=f;return f
                return add
        class Snapshot:
            def __init__(self,*a):pass
            def benchmark(self,query,limit):return {"format":"legacy","items":[],"matches":0}
        s=Fake()
        with patch.object(research_tools,"ResearchSnapshot",Snapshot):
            research_tools.register_research_tools(s,{"readOnlyHint":True})
        self.assertEqual(set(s.tools),{"search_benchmark_results","compare_protocols","get_research_dataset","get_observatory_snapshot","get_compatibility_report"})
        f=s.tools["search_benchmark_results"];old=f()
        self.assertEqual(old,{"format":"legacy","items":[],"matches":0})
        v=f(experiment="list");self.assertEqual({k:v[k] for k in old},old)
        self.assertEqual(v["lab"]["format"],"synapt-lab-index/1")
if __name__=="__main__":unittest.main(verbosity=2)
