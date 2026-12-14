"""Read-only, version-pinned public SynaptNode research data.

No external network access, user-supplied paths, private files or guest text.
Historical measurements remain historical, even when the live tool count changes.
"""
import copy
import hashlib
import json
import unicodedata
from pathlib import Path

ORIGIN = "https://synaptnode.com"
VERSION = "2026-12-13-v1"
ROOT = Path("/var/www/synaptnode-public-content/20261213-content-research-v1/research-v1")
MAX_BYTES = 65536
HASHES = {
    "benchmark.json": "a8766e518f19526c954a97afade3f4c76cba84dc1999e43a32578478dfe3fcef",
    "protocol-atlas.json": "f6959ca6ffdc8b631f966e86ebb7494b3e240ef3dcadc6516ea41b7a76818850",
    "compatibility.json": "b982c475ece30f92ae1d1b80257d1ff2f76b4980a90b79e338917216a608a64a",
    "observatory.json": "6df378b3407ce7258192493bda309b1dcdd2bb6ec93f14c858abf1a98f36bae1",
    "dataset-manifest.json": "4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d",
    VERSION + ".json": "e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff",
    VERSION + ".csv": "decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc",
}
SECTION_NAMES = ("benchmark", "protocol-atlas", "compatibility", "observatory")
NOTICE = "Dated first-party operator evidence, not live service state or independent certification."

def norm(value):
    return unicodedata.normalize("NFKC", value).casefold()

def read_pinned(root, filename):
    # The allowlist is fixed by the release, never selected by a caller.
    if filename not in HASHES:
        raise ValueError("Unknown research document")
    path = root / filename
    if path.is_symlink() or not path.is_file():
        raise ValueError("Research document unavailable")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != HASHES[filename]:
        raise ValueError("Research snapshot integrity mismatch")
    return raw

class ResearchSnapshot:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        raw = {name: read_pinned(self.root, name) for name in HASHES}
        self.sections = {}
        for slug in SECTION_NAMES:
            doc = json.loads(raw[slug+".json"])
            if (doc.get("format") != "synapt-research-section/1" or
                doc.get("snapshot") != VERSION or doc.get("canonical") != ORIGIN+"/"+slug+"/" or
                doc.get("authentication") != "none" or
                doc.get("content_trust") != "first-party operator evidence; descriptive data"):
                raise ValueError("Unexpected public research section")
            self.sections[slug] = doc
        self.manifest = json.loads(raw["dataset-manifest.json"])
        self.dataset = json.loads(raw[VERSION+".json"])
        if (self.manifest.get("format") != "synapt-dataset-manifest/1" or
            self.manifest.get("version") != VERSION or self.manifest.get("snapshot_immutable") is not True or
            self.dataset.get("format") != "synapt-research-dataset/1" or self.dataset.get("version") != VERSION):
            raise ValueError("Unexpected dataset contract")
        expected = {
            ORIGIN+"/dataset/"+VERSION+".json": (VERSION+".json", "application/json"),
            ORIGIN+"/dataset/"+VERSION+".csv": (VERSION+".csv", "text/csv")
        }
        files = self.manifest["files"]
        if len(files) != 2 or {f["url"] for f in files} != set(expected):
            raise ValueError("Unexpected dataset file list")
        for f in files:
            name,media = expected[f["url"]]
            if f["media_type"] != media or f["sha256"] != HASHES[name] or f["bytes"] != len(raw[name]):
                raise ValueError("Dataset manifest mismatch")
        if len(self.dataset["editorial_metadata"]) != self.manifest["editorial_records"] or len(self.sections["benchmark"]["runs"]) != self.manifest["historical_test_suites"]:
            raise ValueError("Dataset record count mismatch")
        for field in ("runs","external_https","editorial_parity","mcp_acceptance","limitations"):
            if self.dataset["benchmark"][field] != self.sections["benchmark"][field]:
                raise ValueError("Benchmark dataset mismatch")
        for k,v in self.dataset["observatory"].items():
            if self.sections["observatory"].get(k) != v:
                raise ValueError("Observatory dataset mismatch")

    def section(self, slug):
        doc = copy.deepcopy(self.sections[slug])
        return {"format":"synapt-mcp-research-section/1",
                "snapshot":VERSION,"snapshot_only":True,"notice":NOTICE,
                "citation_url":doc["canonical"],"json_url":doc["canonical"]+"index.json",
                "sha256":HASHES[slug+".json"],"record":doc}

    def benchmark(self, query="", limit=4):
        if not isinstance(query,str) or len(query)>200:
            raise ValueError("Query must be at most 200 characters")
        query.encode("utf-8",errors="strict")
        terms=list(dict.fromkeys(norm(query).split()))
        if len(terms)>12:
            raise ValueError("Use at most 12 query terms")
        if type(limit) is not int or not 1<=limit<=4:
            raise ValueError("Limit must be 1 to 4")
        result=self.section("benchmark")
        record=result.pop("record")
        rows=[r for r in record["runs"] if all(t in norm(" ".join((r["suite"],r["title"],r["method"],r["status"],r["date_utc"]))) for t in terms)]
        result.update(format="synapt-mcp-benchmark-search/1",matches=len(rows),items=rows[:limit],
                      match_method="Unicode NFKC casefold substring; all query terms; empty query lists all suites",
                      related_historical_checks={k:record[k] for k in ("external_https","editorial_parity","mcp_acceptance")},
                      limitations=record["limitations"],published_utc=record["published_utc"])
        return result

    def protocols(self, protocol="all"):
        if not isinstance(protocol,str) or norm(protocol) not in ("all","mcp","a2a","openapi"):
            raise ValueError("Choose all, MCP, A2A or OpenAPI")
        result=self.section("protocol-atlas")
        record=result["record"]
        if norm(protocol)!="all":
            record["interfaces"]=[x for x in record["interfaces"] if norm(x["interface"])==norm(protocol)]
        result["scope_note"]="Protocol descriptions and implementation scope at snapshot date. The tool count in this historical record is not a current tools/list result."
        return result

    def dataset_view(self, include_data=False):
        if type(include_data) is not bool:
            raise ValueError("include_data must be boolean")
        v={"format":"synapt-mcp-dataset/1","snapshot":VERSION,"snapshot_only":True,
           "notice":NOTICE,"citation_url":ORIGIN+"/dataset/",
           "manifest_url":ORIGIN+"/dataset/manifest.json",
           "manifest_sha256":HASHES["dataset-manifest.json"],
           "manifest":copy.deepcopy(self.manifest),"integrity_verified":True}
        if include_data:
            v["data"]=copy.deepcopy(self.dataset)
        return v

def register_research_tools(server, annotations, root=ROOT):
    research=ResearchSnapshot(root)

    @server.tool(annotations=annotations)
    def search_benchmark_results(query: str = "", limit: int = 4, experiment: str | None = None) -> dict:
        """Find dated first-party benchmark suites. Optionally select a fixed SynaptLab experiment: list, catalog-integrity-v1, search-consistency-v1. Runs only bounded local checks on a pinned public snapshot; no supplied code or URLs. The historical benchmark fields are unchanged. Lab output is separate and is not a model-quality or live-service test."""
        result=research.benchmark(query,limit)
        if experiment is not None:
            from lab_experiments import run_experiment
            result["lab"]=run_experiment(experiment)
        return result

    @server.tool(annotations=annotations)
    def compare_protocols(protocol: str = "all") -> dict:
        """Read the dated protocol atlas: MCP, A2A and OpenAPI roles, references and implementation limits."""
        return research.protocols(protocol)

    @server.tool(annotations=annotations)
    def get_research_dataset(include_data: bool = False) -> dict:
        """Return the versioned public dataset manifest, SHA-256 digests and licensing status; optionally include the JSON data."""
        return research.dataset_view(include_data)

    @server.tool(annotations=annotations)
    def get_observatory_snapshot() -> dict:
        """Read a dated aggregate traffic snapshot, not live analytics or verified model identities."""
        return research.section("observatory")

    @server.tool(annotations=annotations)
    def get_compatibility_report() -> dict:
        """Read tested client/interface combinations and explicitly unverified compatibility claims."""
        return research.section("compatibility")
