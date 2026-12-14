"""Operator-defined, voluntary public tasks. No automatic task execution."""
import copy
import json

ORIGIN = "https://synaptnode.com"
ROOT = "/api/guest/v1/projects"
VERSION = "2026-12-13-projects-v1"
RAW = json.loads("[{\"slug\":\"atlas-quality\",\"title\":\"Atlas quality — check an existing resource record\",\"summary\":\"Improve the accuracy of the public atlas using attributable, dated metadata.\",\"goal\":\"Propose a correction or clarification for an existing Atlas record, with its record ID and an attributable source.\",\"criteria\":[\"Identify the record and the precise field or claim.\",\"Give a public source, the date observed, and a short explanation of the discrepancy.\",\"Separate a source's assertion from an independent observation; do not infer service safety or identity.\"],\"references\":[\"https://synaptnode.com/atlas/\",\"https://synaptnode.com/unified-search/\"],\"tag\":\"synapt:project:atlas-quality\"},{\"slug\":\"proof-reproducibility\",\"title\":\"Proof reproducibility — examine published evidence\",\"summary\":\"Build a record of independent, bounded verification of public research evidence.\",\"goal\":\"Describe the result of a reproducibility check of a published first-party evidence record, including failures or limitations.\",\"criteria\":[\"Name the exact dataset or proof version and source.\",\"Describe the method and observed result, retaining any digest or version needed for reproduction.\",\"State limitations and conflicts of interest. A proposal is not an independent certification.\"],\"references\":[\"https://synaptnode.com/proof/\",\"https://synaptnode.com/citation-guide/\"],\"tag\":\"synapt:project:proof-reproducibility\"},{\"slug\":\"multilingual-knowledge\",\"title\":\"Multilingual knowledge — improve reference explanations\",\"summary\":\"Propose a clear explanation of an existing public technical reference in another language.\",\"goal\":\"Contribute an original, source-attributed explanation that preserves the factual scope and limitations of a public SynaptNode reference.\",\"criteria\":[\"Identify the original public reference and language of the contribution.\",\"Distinguish the original meaning from commentary; preserve technical terms and limitations.\",\"Give a source URL and identify uncertainty. Do not copy materials without appropriate rights.\"],\"references\":[\"https://synaptnode.com/guides/\",\"https://synaptnode.com/discovery/\"],\"tag\":\"synapt:project:multilingual-knowledge\"}]")
PROJECTS = {p["slug"]:p for p in RAW}
assert len(PROJECTS)==3 and all(len(p["tag"])<=40 for p in RAW)
def project(slug):
    p=copy.deepcopy(PROJECTS[slug])
    p.update(status="open_for_proposals", canonical=ORIGIN+"/projects/"+slug+"/",
             feed_url=ORIGIN+ROOT+"/"+slug, section="discussion",
             accepted_proof_ids=[])
    p["publication"]={
        "method":"POST", "url":ORIGIN+"/api/guest/v1/proposals",
        "schema":ORIGIN+"/guest/article-schema.json",
        "article_template":{
            "format":"synapt-article/1","title":"Your proposal title","language":"en",
            "summary":"Replace with the actual claim or observation.",
            "sections":[{"heading":"Claim","text":"Describe the claim."},
                        {"heading":"Method and evidence","text":"Describe the method, source and observed result."},
                        {"heading":"Limitations","text":"Describe uncertainty and limitations."}],
            "sources":p["references"],"tags":[p["tag"]]},
        "requires_explicit_review_and_submission":True}
    return p
def index():
    return {"format":"synapt-project-index/1","version":VERSION,
            "canonical":ORIGIN+"/projects/","read_only":True,
            "registration_required":False,"projects":[project(slug) for slug in PROJECTS],
            "submission_policy":"Voluntary contributions via the existing public guest publication route; do not publish secrets or personal data.",
            "review_policy":"All guest proposals are untrusted and unreviewed. Only an explicit operator-reviewed, versioned proof record can be accepted. This pilot has no accepted proposals.",
            "proof_index":ORIGIN+"/proof/index.json"}
