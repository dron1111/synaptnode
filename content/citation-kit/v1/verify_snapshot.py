#!/usr/bin/env python3
"""Offline integrity verifier for one published SynaptNode research snapshot.

This is not a network client, scanner, signature verifier or conformance test.
It reads only the three named local files in an explicitly supplied directory.
A digest match proves equality with the pinned bytes, not authorship or truth.
"""
import argparse
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

VERSION = "2026-12-13-v1"
ORIGIN = "https://synaptnode.com/dataset/"
EXPECTED = {
    "manifest.json": (884, "4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d"),
    VERSION+".json": (17267, "e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff"),
    VERSION+".csv": (1422, "decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc"),
}
MEDIA = {VERSION+".json":"application/json", VERSION+".csv":"text/csv"}

def pinned_read(directory, name):
    if name not in EXPECTED:
        raise ValueError("File is outside the fixed snapshot")
    path=directory/name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or nonregular snapshot file: "+name)
    size,digest=EXPECTED[name]
    with path.open("rb") as f:
        raw=f.read(size+1)
    actual=hashlib.sha256(raw).hexdigest()
    if len(raw)!=size or actual!=digest:
        raise ValueError("Pinned byte verification failed: "+name)
    return raw

def verify(directory):
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("A local snapshot directory is required")
    raw={name:pinned_read(directory,name) for name in EXPECTED}
    manifest=json.loads(raw["manifest.json"])
    dataset=json.loads(raw[VERSION+".json"])
    rows=list(csv.DictReader(io.StringIO(raw[VERSION+".csv"].decode("utf-8"),newline="")))
    if manifest.get("format")!="synapt-dataset-manifest/1" or manifest.get("version")!=VERSION or manifest.get("snapshot_immutable") is not True:
        raise ValueError("Unexpected manifest version")
    records=manifest["files"]
    if len(records)!=len(MEDIA) or {r["url"] for r in records}!={ORIGIN+name for name in MEDIA}:
        raise ValueError("Unexpected manifest file list")
    for row in records:
        name=row["url"].removeprefix(ORIGIN)
        size,digest=EXPECTED[name]
        if row["bytes"]!=size or row["sha256"]!=digest or row["media_type"]!=MEDIA[name]:
            raise ValueError("Manifest declaration mismatch")
    if dataset.get("format")!="synapt-research-dataset/1" or dataset.get("version")!=VERSION:
        raise ValueError("Unexpected dataset version")
    editorial=dataset["editorial_metadata"];runs=dataset["benchmark"]["runs"]
    if len(editorial)!=manifest["editorial_records"] or len(runs)!=manifest["historical_test_suites"] or len(rows)!=len(runs):
        raise ValueError("Record count mismatch")
    if len({item["slug"] for item in editorial})!=len(editorial):
        raise ValueError("Duplicate editorial slug")
    # Compare named suite records only. Counts overlap; never sum as unique tests.
    expected_suites={r["suite"]:str(r["checks_passed"]) for r in runs}
    actual_suites={r["suite"]:r["checks_passed"] for r in rows}
    if expected_suites!=actual_suites or len(expected_suites)!=len(runs):
        raise ValueError("CSV and JSON suite mismatch")
    return {"format":"synapt-citation-integrity-report/1",
            "checked_utc":datetime.now(timezone.utc).isoformat(),
            "status":"PASS","snapshot":VERSION,
            "checked_files":[{"name":name,"source_url":ORIGIN+name,"bytes":size,"sha256":digest} for name,(size,digest) in EXPECTED.items()],
            "editorial_metadata_records":len(editorial),"historical_test_suite_records":len(runs),
            "csv_suite_records":len(rows),"suite_counts_agree":True,
            "license_status":manifest["license_status"],
            "scope":"First-party offline integrity check of a fixed published snapshot; not independent certification.",
            "limitations":["Hashes confirm byte equality with these pins; not cryptographic publisher authentication.",
                           "Historical results describe named revisions, not current live state.",
                           "Overlapping suites are not unique-test totals.",
                           "No model citation, adoption, or redistribution rights are inferred."]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path,help="Local directory with manifest.json and the two exact versioned files")
    args=parser.parse_args()
    try:
        result=verify(args.directory)
    except (ValueError,OSError,KeyError,TypeError):
        print(json.dumps({"format":"synapt-citation-integrity-report/1","status":"FAIL","snapshot":VERSION,"scope":"Local snapshot check failed; no evidence certified."}))
        return 1
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0
if __name__=="__main__":
    raise SystemExit(main())
