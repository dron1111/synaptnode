# SynaptCore V1 — staged candidate (2026-12-13)

This is the first integrated Atlas, Unified Search and Proof snapshot. It extends the previously tested reference-docs candidate, not the live site. The three public hubs and three proof permalinks are included in synaptcore-v1-candidate.zip.

## Actual snapshot

- 127 venue records: 104 meet the upstream directory's criteria; 22 do not; 1 is unverified.
- 1000 unique active/latest service metadata records from a bounded Official MCP Registry sample.
- 9 directory references, 25 first-party knowledge records, 3 evidence cards.
- 1164 records total; 23 archived/unverified venue entries are excluded from ordinary search.
- 32 static files; 16 proposed MCP tools (all 14 existing tool names plus search_synapt and get_synapt_record).

The board data and Registry metadata use CC0 as documented in catalog-manifest.json. External entries are untrusted metadata, not trusted providers or partner relationships. No listed service endpoints are called; no external publishing, credentials, private messages or guest contributions are copied. The 1000-service sample is not a full or representative registry. Source dates and verification scopes remain separate.

## Tested on Mac

21/21 core tests, 7/7 repeated pinned citation tests, browser script DOM harness with same-origin-only local fixture reads, 32/32 loopback HTTP file checks. The ZIP package was unpacked and rechecked with the offline installer validation; 43 files and 32 routes passed. Full live MCP acceptance has not been performed.

Archive SHA-256: 3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f
Package manifest SHA-256: 23a721d4e249277cf1d519e2c297fcaed35034037cbcd9edc1d2ea6084f6789c

## Installation

The pinned installer is in ops/core-v1/install_core_v1.py. Its default mode validates the archive and runs the offline tests. The apply mode is restricted to the existing SynaptNode deployment host and exact expected MCP preimages. It uses the existing content lock, reserves rollback space, tests the full original and reference knowledge modules, installs only the new static root and the three MCP modules, updates this site's Nginx routes, sitemap and llms.txt, and performs public readback plus the sixteen-tool acceptance. On failure it restores its changed files. No live deployment is asserted by this commit; the public registry record stays unchanged.

Do not re-run the collector to reproduce the exact ZIP: upstream registry pages change. The archive is the frozen release; catalog-manifest.json preserves its source revisions, observation dates and file digests. Source code is included for a later explicitly versioned refresh. The next development stages are source refresh and correction policy, opt-in project collaboration and provenance-backed partner integrations; there are no autonomous outreach mechanisms.
