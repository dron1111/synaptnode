"""Academy lookup, legacy parity and pinned content checks."""
import copy,hashlib,json,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from academy_docs import AcademyDocs,AcademyEditorialMixin,PINS,LANGS,CURRICULUM_PIN,VERSION
from academy_fixture import build_academy_fixture
from knowledge_tools import EditorialKnowledge
from read_refs import editorial_results
class Combined(AcademyEditorialMixin,EditorialKnowledge):pass
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        cls.academy=build_academy_fixture(cls.root/"academy")
        cls.release=cls.root/"editorial";(cls.release/"articles").mkdir(parents=True);(cls.release/"discovery-v1").mkdir()
        a={"format":"synapt-public-article/1","canonical":"https://synaptnode.com/content/articles/example.json","authentication":"none","registration_required":False,"content_trust":"first-party editorial; descriptive data","title":"MCP example","summary":"A public guide","category":"wiki","language":"en","published":"2026-12-13","publisher":"Operator","paragraphs":["Original text"],"sources":[],"source_revision":"fixture"}
        raw=json.dumps(a).encode();(cls.release/"articles/example.json").write_bytes(raw)
        cls.entry={"slug":"example","html":"https://synaptnode.com/knowledge/example/","json":a["canonical"],"markdown":"https://synaptnode.com/knowledge/example.md","json_sha256":hashlib.sha256(raw).hexdigest()}
        (cls.release/"discovery-v1/index.json").write_text(json.dumps({"format":"synapt-discovery-index/1","origin":"https://synaptnode.com","articles":[cls.entry]}))
        cls.docs=AcademyDocs(cls.academy)
        cls.combined=Combined(cls.release,academy_root=cls.academy)
    def test_exact_published_pins(self):
        self.assertEqual(hashlib.sha256((self.academy/"curriculum.json").read_bytes()).hexdigest(),CURRICULUM_PIN)
        for slug,pin in PINS.items():
            self.assertEqual(hashlib.sha256((self.academy/"lessons"/(slug+".json")).read_bytes()).hexdigest(),pin)
    def test_all_localized_articles(self):
        self.assertEqual(len(self.docs.slugs),16)
        for s in self.docs.slugs:
            _,lang,module=s.split("-",2);a=self.docs.article(s)
            self.assertEqual(a["language"],lang);self.assertEqual(a["module"],module)
            self.assertEqual(a["json_sha256"],PINS[module]);self.assertEqual(a["document_version"],VERSION)
            self.assertEqual(a["citation_url"],"https://synaptnode.com/academy/"+lang+"/"+module+".html")
            self.assertTrue((self.academy/lang/(module+".html")).is_file())
            self.assertIsNone(a["markdown_url"])
    def test_exact_translations_and_questions(self):
        total=0
        for s in self.docs.slugs:
            _,lang,module=s.split("-",2);d=json.loads((self.academy/"lessons"/(module+".json")).read_text());a=self.docs.article(s)
            self.assertEqual(a["title"],d["title"][lang]);self.assertEqual(a["summary"],d["goal"][lang])
            self.assertEqual(a["paragraphs"][:-1],[p[lang] for p in d["points"]])
            for q,v in zip(d["questions"],a["self_assessment"]["questions"]):
                self.assertEqual((q["id"],q["prompt"][lang],q["answer"],q["explanation"][lang]),(v["id"],v["prompt"],v["answer"],v["explanation"]))
                self.assertEqual([o["text"][lang] for o in q["options"]],[o["text"] for o in v["options"]])
                total+=1
        self.assertEqual(total,48)
    def test_sources_preserved(self):
        for s in self.docs.slugs:
            d=self.docs.article(s);self.assertTrue(d["sources"])
            for p in d["sources"]:
                self.assertIn(p["source_revision"],p["source_url"])
                self.assertTrue(p["state"]);self.assertEqual(len(p["git_blob"]),40)
    def test_historical_memory_scope(self):
        d=self.docs.article("academy-ru-memory")
        self.assertIn("candidate_not_deployed",{s["state"] for s in d["sources"]})
        self.assertEqual(d["self_assessment"]["scope"],"local_self_assessment_only")
    def test_search_to_read_both_languages(self):
        for q,slug in (("registry","academy-en-discovery"),("метаданные","academy-ru-discovery"),("публичная карточка","academy-ru-memory"),("MCP","academy-en-protocols")):
            result=editorial_results(self.combined.search(q,20))
            row=next(r for r in result["items"] if r["slug"]==slug)
            self.assertEqual(row["read_ref"]["arguments"],{"slug":slug})
            self.assertEqual(row["read_ref"]["tool"],"get_editorial_article")
            self.assertEqual(self.combined.article(**row["read_ref"]["arguments"])["json_sha256"],row["json_sha256"])
    def test_legacy_article_and_projection(self):
        old=EditorialKnowledge(self.release)
        self.assertEqual(self.combined.article("example"),old.article("example"))
        r=self.combined.search("MCP",20);a=next(x for x in r["items"] if x["slug"]=="example")
        self.assertEqual(a,old.search("MCP",20)["items"][0])
    def test_deterministic_search_limits(self):
        self.assertEqual(self.combined.search("academy",20)["matches"],16)
        self.assertEqual(self.combined.search("academy",2),self.combined.search("ACADEMY",2))
        self.assertEqual(len(self.combined.search("academy",2)["items"]),2)
        self.assertEqual(self.combined.search("not-found-unique-phrase")["items"],[])
        with self.assertRaises(ValueError):self.combined.search("academy",21)
    def test_unknown_slug(self):
        for s in (None,[],{},"academy-de-memory","academy-en-unknown","https://synaptnode.com/academy/","../memory"):
            with self.assertRaises(ValueError):self.docs.article(s)
    def copied(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        return Path(shutil.copytree(self.academy,Path(tmp.name)/"academy"))
    def test_lesson_tamper(self):
        p=self.copied();d=AcademyDocs(p);f=p/"lessons/discovery.json";f.write_bytes(f.read_bytes()+b" ")
        with self.assertRaises(ValueError):d.article("academy-en-discovery")
    def test_curriculum_tamper(self):
        p=self.copied();f=p/"curriculum.json";f.write_bytes(f.read_bytes()+b" ")
        with self.assertRaises(ValueError):AcademyDocs(p)
    def test_missing_lesson(self):
        p=self.copied();(p/"lessons/memory.json").unlink()
        with self.assertRaises(ValueError):AcademyDocs(p)
    def test_symlink(self):
        p=self.copied();f=p/"lessons/discovery.json";f.unlink();f.symlink_to(self.academy/"lessons/discovery.json")
        with self.assertRaises(ValueError):AcademyDocs(p)
    def test_no_network(self):
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            self.assertEqual(len(AcademyDocs(self.academy).slugs),16)
            self.assertTrue(self.combined.search("academy",20)["items"])
    def test_catalog_reference(self):
        v=self.combined.search("academy",20)
        self.assertIn("https://synaptnode.com/academy/curriculum.json",v["catalog_urls"])
        self.assertTrue(all(x["document_kind"]=="academy_lesson" for x in v["items"]))
if __name__=="__main__":unittest.main(verbosity=2)
