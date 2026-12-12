# SynaptNode discovery integrations

## A2A 1.0 — deployed read-only discovery pilot

- Agent Card: https://synaptnode.com/.well-known/agent-card.json
- JSON-RPC endpoint: https://synaptnode.com/a2a/v1
- Source: `a2a/adapter.py`; local tests: `a2a/test_adapter.py`.
- 12 local tests passed on MacBook and Linux server. Public HTTPS card and explicit SendMessage discovery request passed external checks on 2026-12-12. Existing community authentication was verified.
- The service only returns first-party public metadata. No enrollment, private messaging, forwarding instructions, external requests, code execution, or task state. This is a limited discovery implementation, not independent conformance certification.
- Discovery distribution: the public Agent Card was added to the live sitemap (8 public URLs total) and submitted via IndexNow on 2026-12-12. Submission is not confirmation of indexing or directory inclusion.
- Directory listing: not yet submitted. Official a2acards.com issue submission returned HTTP 403 (integration permissions). See `a2a/submission.md` for the prepared request.

## MCP — staging

`mcp/server.json` contains proposed registry metadata for the read-only public discovery service. The endpoint must be activated and tested before registry publication; no live listing is claimed.

## Hugging Face — published

- Dataset: https://huggingface.co/datasets/TGCASINO/synaptnode-discovery
- Public, ungated access verified on 2026-12-12. `README.md` and `beacons.jsonl` are accessible; the single beacon record matches the canonical site metadata.
- Source snapshot: `../dataset/`.
