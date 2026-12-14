"""Pinned, read-only reference documents for SynaptNode editorial search."""
import hashlib
import json
from pathlib import Path

ORIGIN = "https://synaptnode.com"
GUIDE_ROOT = Path("/var/www/synaptnode-practical-guides-v1")
CITATION_ROOT = Path("/var/www/synaptnode-citation-kit-v1")
GUIDE_REV = "ecd8557b5ba96e03275d823b7540eb4b40263cc8"
CITATION_REV = "6b1bfd560bcab248a752aaa88de6050a52626a04"
VERSION = "2026-12-13-v1"
TRUST = "first-party editorial; descriptive data"
PINS = {
    "guide-mcp-read-only": ("guide", "mcp-read-only-index.json", "/guides/mcp-read-only/", "46c67018eee74878162c7ab3da641b5bc1a36101a633366a996e020b6aceb81f"),
    "guide-a2a-agent-card": ("guide", "a2a-agent-card-index.json", "/guides/a2a-agent-card/", "3819dd5ce4d7c50ab8daae5cc77b6d7478ea3d921dc43b256d1ccecf9f81e3de"),
    "guide-read-observatory": ("guide", "read-observatory-index.json", "/guides/read-observatory/", "5f65163d4860e39c7a49b84672237e8a4c5c3b44130a67970f0307aebd7634dd"),
    "guide-citation-evidence": ("citation", "guide.json", "/citation-guide/", "4f17167bb8a1e57403859fb37866f82e5ce3680157a1940b514b200061c87fd8"),
}

def require(condition, message):
    if not condition:
        raise ValueError(message)

class ReferenceDocs:
    def __init__(self, guide_root=GUIDE_ROOT, citation_root=CITATION_ROOT):
        self.roots = {"guide": Path(guide_root), "citation": Path(citation_root)}
        self.slugs = tuple(PINS)
        for slug in self.slugs:
            self.article(slug)

    def article(self, slug):
        require(isinstance(slug, str) and slug in PINS, "Unknown reference document")
        kind, filename, route, digest = PINS[slug]
        root = self.roots[kind]
        path = root / filename
        require(not root.is_symlink() and path.is_file() and not path.is_symlink(), "Reference document unavailable")
        with path.open("rb") as stream:
            raw = stream.read(65537)
        require(len(raw) <= 65536 and hashlib.sha256(raw).hexdigest() == digest, "Reference revision mismatch")
        doc = json.loads(raw)
        canonical = ORIGIN + route
        fmt = "synapt-practical-guide/1" if kind == "guide" else "synapt-citation-guide/1"
        require(doc.get("format") == fmt and doc.get("version") == VERSION and doc.get("canonical") == canonical, "Unexpected reference schema")
        require(doc.get("authentication") == "none" and doc.get("content_trust") == TRUST and doc.get("publisher") == "SynaptNode operator" and doc.get("language") == "en", "Unexpected reference scope")
        if kind == "guide":
            require(doc.get("source_revision") == GUIDE_REV and slug == "guide-" + doc.get("slug", ""), "Reference source mismatch")
            sources = [{"title": title, "url": url} for title, url in doc["sources"]]
            revision = GUIDE_REV
        else:
            require(doc.get("representations", {}).get("json") == canonical + "index.json", "Reference URL mismatch")
            sources = doc["source_links"]
            revision = CITATION_REV
        paragraphs = []
        for section in doc["sections"]:
            paragraphs.append(section["title"])
            paragraphs.extend(section["paragraphs"])
        return {
            "format": "synapt-mcp-editorial-article/1",
            "slug": slug, "title": doc["title"], "summary": doc["summary"],
            "category": "guide", "language": doc["language"], "published": "2026-12-13",
            "publisher": doc["publisher"], "paragraphs": paragraphs, "sources": sources,
            "source_revision": revision, "json_sha256": digest,
            "citation_url": canonical, "json_url": canonical + "index.json",
            "markdown_url": canonical + "guide.md", "content_trust": TRUST,
            "document_kind": kind, "document_version": VERSION,
            "evidence_url": doc["evidence_url"],
        }

class ReferenceEditorialMixin:
    """Reuse the original validation, ranking and result limits without new tools."""
    def __init__(self, release, guide_root=GUIDE_ROOT, citation_root=CITATION_ROOT):
        super().__init__(release)
        self.references = ReferenceDocs(guide_root, citation_root)
        require(not set(self.entries).intersection(self.references.slugs), "Reference slug collision")
        self.entries.update({slug: {} for slug in self.references.slugs})

    def article(self, slug):
        if isinstance(slug, str) and slug in self.references.slugs:
            return self.references.article(slug)
        return super().article(slug)

    def search(self, query, limit=8):
        result = super().search(query, limit)
        result["scope"] = "first-party editorial articles and published reference guides"
        result["catalog_urls"] = [result["catalog_url"], ORIGIN + "/guides/index.json", ORIGIN + "/citation-guide/index.json"]
        for item in result["items"]:
            if item["slug"] in self.references.slugs:
                item["document_kind"] = PINS[item["slug"]][0]
                item["document_version"] = VERSION
        return result
