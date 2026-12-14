# SynaptNode integrated candidate: Memory, Academy, Network

**NOT DEPLOYED.** The previous server-side operation was blocked and was not repeated. This directory combines pinned candidate source files already present in the repository. It does not publish to the live site or change guest data.

## Offline package

Use this directory from the local checkout of the candidate branch. The `public` folder includes the 43 original public assets and a separate candidate preview hub. `runtime/guest` is the proposed runtime addition, not a deployment mechanism. `qa` contains exact local regression sources and the frozen catalog archive. Python 3.10+ and Node.js 18+ are required. Guest regression also requires the existing cryptography package; dependencies are not installed automatically.

Run `python3 run_offline_checks.py --verify-only` in the candidate directory for file-pin validation, or `python3 run_offline_checks.py` for the local fixture suites. The latter runs viewer, Academy, frozen Core audit and guest/Memory temporary SQLite tests. The original source adapter tests that need separate raw source captures remain optional. All tests are local and do not require any live account, external tool, or production database.

## Boundaries and acceptance

The existing 16 MCP tools, Core V1 archive, Proof V2 ledger and guest archive must be preserved. Memory proposes four GET views and uses the existing voluntary publication route; there is no new write endpoint. Academy and Network remain candidate/static views; no automatic import, reputation, external endpoint execution or third-party posting is included. Original source candidate files are preserved byte-for-byte, including candidate status labels. This bundle must not be published directly as a site release: live routing, runtime dependencies, service integration, existing-route regression and external readback remain separate acceptance gates. Existing live URLs in the documents are references, not verified by this assembly check.

The repository preparation read all 43 public files and checked their source Git blob metadata and byte lengths, JSON lesson parity, localized questions and contract references. Full offline suite execution is not claimed by this commit. No live server tests were attempted.

## R2 local Memory acceptance — 2026-12-14

The exact guest module chain was executed locally on Python 3.13.5, SQLite 3.46.1 and cryptography 46.0.4. Twenty original Memory tests, six integration tests and four new lineage regressions passed after fixing cache contamination by malformed predecessor chains. All writes were confined to temporary fixture databases. The manifest now pins the exact tested Memory source and regression suite. See `QA-memory-r2.json`. This is not a full integrated-runner or live-server acceptance; the candidate remains NOT_DEPLOYED.
