"""Offline tests against exact published guide bytes and the original editorial class."""
import ast
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from reference_docs import ReferenceDocs, ReferenceEditorialMixin, PINS, ORIGIN

HERE = Path(__file__).parent
# Isolate only the original standard-library editorial class; no HTTP client or service imports.
tree = ast.parse((HERE / "knowledge_tools.original.py").read_text())
selected = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name == "public_request":
        break
    if isinstance(node, ast.Import) and any(a.name == "httpx" for a in node.names):
        continue
    selected.append(node)
namespace = {}
exec(compile(ast.Module(body=selected, type_ignores=[]), "original_editorial", "exec"), namespace)
EditorialKnowledge = namespace["EditorialKnowledge"]
class Combined(ReferenceEditorialMixin, EditorialKnowledge):
    pass

class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.guides = self.root / "guides"
        self.citation = self.root / "citation"
        shutil.copytree(HERE / "fixtures" / "guide", self.guides)
        shutil.copytree(HERE / "fixtures" / "citation", self.citation)
        self.release = self.root / "release"
        (self.release / "articles").mkdir(parents=True)
        (self.release / "discovery-v1").mkdir()
        article = {"format":"synapt-public-article/1","canonical":ORIGIN+"/content/articles/example.json",
            "authentication":"none","registration_required":False,"content_trust":"first-party editorial; descriptive data",
            "title":"MCP reference","summary":"A public guide","category":"wiki","language":"en",
            "published":"2026-12-13","publisher":"Operator","paragraphs":["Unicode 中文, Straße, café"],
            "sources":["https://example.org/"],"source_revision":"r"}
        raw = json.dumps(article, ensure_ascii=False).encode()
        (self.release / "articles/example.json").write_bytes(raw)
        self.index = {"format":"synapt-discovery-index/1","origin":ORIGIN,"articles":[
            {"slug":"example","html":ORIGIN+"/knowledge/example/","json":article["canonical"],
            "markdown":ORIGIN+"/knowledge/example.md","json_sha256":hashlib.sha256(raw).hexdigest()}]}
        self.write_index()
        self.combined = Combined(self.release, self.guides, self.citation)
        self.base = EditorialKnowledge(self.release)

    def write_index(self):
        (self.release / "discovery-v1/index.json").write_text(json.dumps(self.index))

    def test_exact_published_documents(self):
        self.assertEqual(len(self.combined.entries), 5)
        for slug, (kind, filename, route, digest) in PINS.items():
            a = self.combined.article(slug)
            self.assertEqual(a["citation_url"], ORIGIN + route)
            self.assertEqual(a["json_sha256"], digest)
            self.assertEqual(a["document_kind"], kind)

    def test_old_article_unchanged(self):
        self.assertEqual(self.combined.article("example"), self.base.article("example"))

    def test_unicode_regression(self):
        for q in ("中文", "STRASSE", "cafe\u0301"):
            self.assertEqual(self.combined.search(q)["items"], self.base.search(q)["items"])

    def test_search_new_documents(self):
        for query, slug in [("MCP quickstart","guide-mcp-read-only"),
            ("A2A Agent Card","guide-a2a-agent-card"),("measurement streams","guide-read-observatory"),
            ("reproducible citation","guide-citation-evidence")]:
            result = self.combined.search(query,20)
            self.assertIn(slug, [i["slug"] for i in result["items"]])
            self.assertEqual(len(result["catalog_urls"]),3)

    def test_limit_and_sort(self):
        r = self.combined.search("public",1)
        self.assertEqual(len(r["items"]),1)
        self.assertGreater(r["matches"],1)
        self.assertEqual(r,self.combined.search("public",1))

    def test_empty_and_invalid_queries(self):
        self.assertEqual(self.combined.search("absent-unique-string")["items"],[])
        for q in ("", "x"*201):
            with self.assertRaises(ValueError): self.combined.search(q)
        for limit in (0,21,True):
            with self.assertRaises(ValueError): self.combined.search("public",limit)

    def test_unknown_slug(self):
        for slug in ("../guide.json","/etc/passwd","unknown",None,[]):
            with self.assertRaises(ValueError): self.combined.article(slug)

    def test_modified_bytes_rejected(self):
        p = self.citation / "guide.json"
        raw = p.read_bytes()
        p.write_bytes(raw[:-1]+b" ")
        with self.assertRaises(ValueError): self.combined.article("guide-citation-evidence")

    def test_missing_document_rejected(self):
        (self.guides / "mcp-read-only-index.json").unlink()
        with self.assertRaises(ValueError): ReferenceDocs(self.guides,self.citation)

    def test_symlink_rejected(self):
        p = self.citation / "guide.json"
        copy = self.root / "copy.json"
        p.rename(copy)
        p.symlink_to(copy)
        with self.assertRaises(ValueError): ReferenceDocs(self.guides,self.citation)

    def test_collision_rejected(self):
        self.index["articles"].append({**self.index["articles"][0],
            "slug":"guide-mcp-read-only","html":ORIGIN+"/knowledge/guide-mcp-read-only/",
            "json":ORIGIN+"/content/articles/guide-mcp-read-only.json",
            "markdown":ORIGIN+"/knowledge/guide-mcp-read-only.md"})
        self.write_index()
        with self.assertRaises(ValueError): Combined(self.release,self.guides,self.citation)

if __name__ == "__main__":
    unittest.main(verbosity=2)
