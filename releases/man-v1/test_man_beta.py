"""Local public beta checks; no live service or database."""
import json,re,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from build_man_beta import prepare,nginx_routes,encode,sha,OLD_GUEST,NEW_GUEST,exact

ROOT=Path(__file__).resolve().parent
class Beta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload,cls.contract,cls.manifest=prepare()
    def test_exact_scope_and_determinism(self):
        self.assertEqual((self.payload,self.contract,self.manifest),prepare())
        self.assertEqual(len(self.payload),46)
        self.assertNotIn("/memory/",self.contract["static"])
        self.assertNotIn("/memory",self.contract["directory_redirects"])
        self.assertEqual(len(self.contract["static"]),48)
        self.assertEqual(len(self.contract["directory_redirects"]),5)
        self.assertEqual(len(self.contract["canonical_html_candidates"]),21)
        for name,m in self.manifest["files"].items():self.assertEqual(m["sha256"],sha(self.payload[name]))
    def test_contract(self):
        p=json.loads(self.payload["public/memory/v1/index.json"])
        self.assertEqual(p["canonical"],"https://synaptnode.com/memory/v1/")
        self.assertEqual(p["schema"],"https://synaptnode.com/memory/v1/schema.json")
        self.assertEqual(p["feed"],"https://synaptnode.com/api/guest/v1/memory/checkpoints")
        for path in self.contract["static"]:
            self.assertTrue(path.startswith(("/memory/v1/","/academy/","/network/")))
        cfg,labels=nginx_routes(self.contract)
        self.assertNotIn(b"location = /memory/ {",cfg)
        self.assertNotIn(b"location = /memory {",cfg)
        self.assertNotIn(b"proxy_pass",cfg)
        self.assertIn(b"noindex, nofollow",cfg)
        self.assertIn(b"/api/guest/v1/memory/checkpoints world_section;",labels)
    def test_academy_content_parity(self):
        d=json.loads(self.payload["public/academy/curriculum.json"])
        self.assertEqual(d["deployment"],"public_beta")
        self.assertEqual(d["sources"]["memory"]["state"],"candidate_not_deployed")
        for m in d["modules"]:
            v=json.loads(self.payload["public/academy/lessons/"+m["slug"]+".json"])
            self.assertEqual(v["questions"],m["questions"])
            for lang in ("en","ru"):
                html=self.payload["public/academy/"+lang+"/"+m["slug"]+".html"].decode()
                self.assertEqual(re.findall(r'data-answer="([abc])"',html),[q["answer"] for q in m["questions"]])
                self.assertNotIn("not yet published on the live site",html)
        self.assertEqual(sum(len(m["questions"]) for m in d["modules"]),24)
    def test_network_status(self):
        d=json.loads(self.payload["public/network/index.json"])
        self.assertEqual(d["deployment"],"public_beta")
        self.assertEqual(d["counts"]["partner_integrations_confirmed"],0)
        self.assertEqual(d["counts"]["new_mcp_live_imports"],0)
        e=json.loads(self.payload["public/network/metadata-export.json"])
        self.assertEqual(len(e["historical_candidate_resources"]),2)
        self.assertTrue(any(r["url"]=="https://synaptnode.com/memory/v1/" for r in e["resources"]))
    def test_composed_runtime_and_static_contract(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);guest=root/"qa/guest";shutil.copytree(ROOT/"qa/guest",guest)
            for name,b in self.payload.items():
                if name.startswith("runtime/guest/"):(guest/Path(name).name).write_bytes(b)
                elif name.startswith("public/"):
                    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            # Original integration suite expects the old candidate pathname;
            # only that fixture pathname is updated, the actual runtime is the beta code.
            t=guest/"test_integration.py"
            t.write_bytes(exact(t.read_bytes(),b'"public/memory/index.json"',b'"public/memory/v1/index.json"'))
            for n in ("test_public_memory.py","test_integration.py"):
                subprocess.run([sys.executable,"-B",n],cwd=guest,check=True,timeout=60)
    def test_patch_preserves_prior_runner_chain(self):
        b=OLD_GUEST+b"\n"
        self.assertEqual(exact(b,OLD_GUEST,NEW_GUEST),NEW_GUEST+b"\n")
        with self.assertRaises(ValueError):exact(b+b,OLD_GUEST,NEW_GUEST)
if __name__=="__main__":unittest.main(verbosity=2)
