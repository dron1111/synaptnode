import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import deploy as d
import build as b
class DeployTests(unittest.TestCase):
 def test_config_uses_exact_paths(self):
  raw=d.config(Path("/tmp/example")).decode()
  self.assertIn("location = /human/ {",raw)
  self.assertIn("location = /captcha/ {",raw)
  self.assertIn("location = /_synapt_human_v1/captcha.html {",raw)
  self.assertEqual(raw.count("    internal;"),4)
  self.assertEqual(raw.count("limit_except GET"),len(d.PUBLIC)+2)
  self.assertIn("rewrite ^ /_synapt_human_v1/human.json last;",raw)
  self.assertIn("rewrite ^ /_synapt_human_v1/captcha.json last;",raw)
  self.assertNotIn("proxy_pass",raw)
  self.assertIn("form-action 'none'",raw)
 def test_rollback_after_reloaded_config(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td).resolve();files={k:root/k for k in d.FILES};old={k:("old "+k).encode() for k in files}
   for k,p in files.items():p.write_bytes(old[k])
   out={k:("new "+k).encode() for k in files};out["index"]=b.encode({"counts":{"pages":117}})
   docs=b.generate();back=root/"backups";back.mkdir()
   with patch.multiple(d,FILES=files,ROOT=root/"site",BACKUP=back),patch.object(d,"run",return_value=""),patch.object(d,"wait_pages",return_value=None),patch.object(d,"get",side_effect=RuntimeError("test failure")):
    with self.assertRaisesRegex(RuntimeError,"test failure"):d.install(old,docs,out)
    self.assertFalse(d.ROOT.exists())
    self.assertEqual({k:p.read_bytes() for k,p in files.items()},old)
 def test_no_mutations_in_templates(self):
  for key in ("request-template.json","response-template.json"):
   o=b.load(key)
   self.assertNotIn("credentials",o)
   self.assertNotIn("payment",o)
   self.assertTrue(o["title"].startswith("[Replace]"))
