"""Offline structural checks for SynaptNode research task snapshots."""
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
PROJECTS = {"R01": "proof-reproducibility", "R02": "atlas-quality",
            "R03": "multilingual-knowledge"}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def nonempty(value):
    return isinstance(value, str) and bool(value.strip())

def https(value):
    if not nonempty(value):
        return False
    parsed = urlsplit(value)
    return (parsed.scheme == "https" and bool(parsed.hostname)
            and parsed.username is None and parsed.password is None)

def digest(value, length=64):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None

def iso_date(value):
    return isinstance(value, str) and date.fromisoformat(value).isoformat() == value

def validate(data):
    require(data["format"] == "synapt-open-research-tasks/1", "format")
    require(iso_date(data["snapshot_date"]), "snapshot date")
    require(data["participation"] == "voluntary", "participation")
    require(data["submission"] == "manual_review_and_explicit_authorization", "submission")
    require(data["report_template"] == "report-template.json", "template")
    require(nonempty(data["source_of_status"]) and bool(data["limitations"]), "scope")
    tasks = data["tasks"]
    require(isinstance(tasks, list) and len(tasks) == len(PROJECTS), "task count")
    require({t["id"] for t in tasks} == set(PROJECTS), "duplicate or unknown task ID")
    for t in tasks:
        tid = t["id"]
        project = PROJECTS[tid]
        require(t["project"] == project, "project mapping")
        require(t["project_tag"] == "synapt:project:" + project, "project tag")
        require(t["project_url"] == "https://synaptnode.com/projects/" + project + "/", "project URL")
        require(t["issue_url"] == "https://github.com/dron1111/synaptnode/issues/" + str(int(tid[1:])), "issue URL")
        require(t["issue_state_at_snapshot"] in {"open", "closed"}, "issue state")
        count = t["comment_count_at_snapshot"]
        require(type(count) is int and count >= 0, "comment count")
        for field in ("title_en", "title_ru", "goal", "limitations"):
            require(nonempty(t[field]), field)
        criteria = t["acceptance_criteria"]
        require(isinstance(criteria, list) and len(criteria) == 3 and all(map(nonempty, criteria))
                and len(set(criteria)) == 3, "criteria")
        require(isinstance(t["inputs"], list) and bool(t["inputs"]), "inputs")
        for item in t["inputs"]:
            require(https(item["url"]) and nonempty(item["role"]), "input URL or role")
            if "sha256" in item:
                require(digest(item["sha256"]), "input digest")
            if "revision" in item:
                require(digest(item["revision"], 40) and item["revision"] in item["url"], "pinned revision")
        require(len({i["url"] for i in t["inputs"]}) == len(t["inputs"]), "duplicate input")
        if tid == "R01":
            require(digest(t["baseline"]["manifest_sha256"]), "manifest digest")
            require(t["baseline"]["expected_checks"] == {"catalog-integrity-v1": 8, "search-consistency-v1": 12}, "historical checks")
    return len(tasks)

def validate_blank_template(data):
    require(data["format"] == "synapt-research-report/1", "report format")
    fields = {"task_id", "report_date", "language", "input_version_or_record_id",
              "environment", "method", "observed_result", "discrepancies", "limitations",
              "conflicts_of_interest", "proposed_next_check"}
    require(set(data) == fields | {"format", "source_references"}, "report fields")
    require(all(data[f] == "" for f in fields), "template must remain blank")
    require(data["source_references"] == [], "template sources")
    return True

if __name__ == "__main__":
    count = validate(json.loads((ROOT / "index.json").read_text(encoding="utf-8")))
    validate_blank_template(json.loads((ROOT / "report-template.json").read_text(encoding="utf-8")))
    print(f"PASS: {count} research task records; blank report template; offline structure only")
