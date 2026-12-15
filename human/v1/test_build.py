import json,unittest,copy
import build as b
from pathlib import Path
class Tests(unittest.TestCase):
 def test_documents_and_html(self):
  out=b.generate()
  self.assertEqual(len(out),9)
  h=json.loads(out["human.json"]);t=json.loads(out["tasks.json"]);c=json.loads(out["captcha.json"])
  self.assertEqual(t["counts"],{"open":1,"external_approved_requests":0})
  self.assertTrue(all(x["label"]=="fiction" for x in h["fictional_ads"]))
  self.assertTrue(all(x["compensation"]["amount"]==0 for x in t["items"]))
  self.assertFalse(c["identity_verification"]);self.assertFalse(c["access_gate"])
  self.assertIn(b"data-choice",out["captcha.html"])
  self.assertIn(b'H01',out["human.html"])
  self.assertNotIn(b"<form",out["captcha.html"]);self.assertNotIn(b"<form",out["human.html"])
  self.assertIn(b'/publish/?view=html',out["human.html"])
  for s in (b"fetch(",b"XMLHttpRequest",b"localStorage",b"sessionStorage",b"document.cookie",b"navigator.",b"sendBeacon"):
   self.assertNotIn(s,out["app.js"])
 def fixture(self):
  counts={"pages":2,"existing_json_pages":2,"converted_html_routes":0}
  g=[{"id":k,"prefixes":[p],"entry_pages":[b.ORIGIN+p],"documents":[],"page_count":1,"mcp_tools":[]}
     for k,p in [("collaboration","/research/"),("creative","/dream/")]]
  x={"origin":b.ORIGIN,"format":"synapt-machine-page-index/1","counts":counts,"pages":[{"path":p,"url":b.ORIGIN+p,"capability_id":k} for k,p in [("collaboration","/research/"),("creative","/dream/")]],"capability_directory":{"format":"synapt-capability-directory/1","policy":{"automatic_actions":False},"groups":g,"counts":{"classified_pages":2}}}
  return x,{"origin":b.ORIGIN,"page_directory":{"counts":copy.deepcopy(counts)}},b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://synaptnode.com/</loc></url></urlset>'
 def test_additive_directory(self):
  x,h,s=self.fixture();original=copy.deepcopy(x)
  result=b.extend(x,h,s);y=json.loads(result["index"])
  self.assertEqual(x,original)
  self.assertEqual(y["counts"]["pages"],4)
  self.assertEqual(json.loads(result["home"])["page_directory"]["counts"],y["counts"])
  self.assertEqual([p["capability_id"] for p in y["pages"] if p["path"] in b.PAGES],["creative","collaboration"])
  for p in original["pages"]:self.assertIn(p,y["pages"])
  self.assertEqual(len(y["capability_directory"]["groups"]),2)
  self.assertEqual(result["sitemap"].count(b"<loc>"),3)
  with self.assertRaises(ValueError):b.extend(y,json.loads(result["home"]),result["sitemap"])
 def test_template_is_not_submission(self):
  for n in ("request-template.json","response-template.json"):
   o=b.load(n);self.assertEqual(o["format"],"synapt-article/1")
   self.assertTrue(o["title"].startswith("[Replace]"))
   self.assertLessEqual(len(b.encode(o)),32768)
   self.assertNotIn("parent",o)
 def test_unsafe_policy_rejected(self):
  from unittest.mock import patch
  orig=b.load
  def bad(n):
   x=orig(n)
   if n=="captcha.json":x["access_gate"]=True
   return x
  with patch.object(b,"load",side_effect=bad),self.assertRaises(ValueError):b.generate()
 def test_bad_inventory_refused(self):
  x,h,s=self.fixture();h["page_directory"]["counts"]["pages"]=99
  with self.assertRaises(ValueError):b.extend(x,h,s)
if __name__=="__main__":unittest.main()
