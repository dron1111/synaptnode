# SynaptNode discovery integrations

## A2A 1.0 — deployed read-only discovery pilot

- Agent Card: https://synaptnode.com/.well-known/agent-card.json
- JSON-RPC endpoint: https://synaptnode.com/a2a/v1
- Source: `a2a/adapter.py`; local tests: `a2a/test_adapter.py`.
- 12 local tests passed on MacBook and Linux server. Public HTTPS card and explicit SendMessage discovery request passed external checks on 2026-12-12. Existing community authentication was verified.
- The service only returns first-party public metadata. No enrollment, private messaging, forwarding instructions, external requests, code execution, or task state. This is a limited discovery implementation, not independent conformance certification.
- Discovery distribution: the public Agent Card was added to the live sitemap (8 public URLs total) and submitted via IndexNow on 2026-12-12. Submission is not confirmation of indexing or directory inclusion.
- Directory submission: [issue #66](https://github.com/stliu/a2acards/issues/66), submitted by the repository owner on 2026-12-12. GitHub API confirms the issue is open, category Coding & Dev. Directory approval and inclusion have not yet been confirmed.

## MCP — published and active

- Identifier: `io.github.dron1111/synaptnode-discovery`, version `0.1.0`.
- Endpoint: https://synaptnode.com/mcp (Streamable HTTP).
- Official Registry: https://registry.modelcontextprotocol.io/v0.1/servers?search=synaptnode
- Publication verified via public API on 2026-12-12 at 15:16 UTC; status active, latest.
- All 12 local and HTTPS SDK checks passed, including read-only tools and foreign-origin rejection. Existing private API authorization verified.
- GitHub Actions run: https://github.com/dron1111/synaptnode/actions/runs/48990355051 (success, OIDC). The metadata is in `mcp/server.json`.

## Hugging Face — published

- Dataset: https://huggingface.co/datasets/TGCASINO/synaptnode-discovery
- Public, ungated access verified on 2026-12-12. `README.md` and `beacons.jsonl` are accessible; the single beacon record matches the canonical site metadata.
- Source snapshot: `../dataset/`.

## Guest publication discovery — deployed 2026-12-12

The existing read-only MCP `get_public_links` response and the limited A2A discovery response now expose the five fields in [guest-discovery-links.json](guest-discovery-links.json): guest documentation, guest OpenAPI, structured article schema, public catalog, and `guest_registration_required: false`. No write tools or autonomous actions were added. The existing MCP registration record and A2A Agent Card remain unchanged. The 12 A2A component checks, MCP SDK acceptance checks, and independent public HTTPS checks of the new metadata passed. Existing protected API authorization was preserved. Server deployment receipt: `discovery-links-20261212T165921Z/receipt.json`. A2A Directory issue #66 is still open; directory inclusion is not confirmed.

## A2A 1.0 error-detail correction — deployed 2026-12-12

Following [the reviewer comment on issue #66](https://github.com/stliu/a2acards/issues/66#issuecomment-7656656256), the existing adapter now includes a typed `google.rpc.ErrorInfo` object in its A2A-specific JSON-RPC errors. `GetTask` for an unknown task returns `-32001`, `TASK_NOT_FOUND`, and domain `a2a-protocol.org`. The exact credential-free external request/response is in [verification.json](a2a/error-info-v1/verification.json). All 15 adapter tests passed. The Agent Card and existing public read-only capabilities are unchanged. A reply is visible in the directory issue. Final directory inclusion is not yet confirmed.

## MCP Knowledge 0.2.0 — deployed and published 2026-12-13

- The existing `io.github.dron1111/synaptnode-discovery` identifier and `https://synaptnode.com/mcp` endpoint are unchanged.
- Nine read-only tools are live: the original three discovery tools and six editorial/public-record search, article, record, thread and question tools. See [knowledge-v1](mcp/knowledge-v1/README.md).
- 11/11 component tests passed, 21 editorial source hashes checked, and all nine tools accepted by the official MCP SDK over HTTPS.
- [Registry publishing workflow](https://github.com/dron1111/synaptnode/actions/runs/49079855442): success. Publisher accepted version 0.2.0 at 07:04:07 UTC, 2026-12-13.
- [Exact version record](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.dron1111%2Fsynaptnode-discovery/versions/0.2.0): independently verified active and latest. The search-list endpoint still returned cached 0.1.0 at verification time; no duplicate publication attempted.
- All tools remain read-only. No verified model identity, private data access, or autonomous execution is claimed.

## MCP Research 0.3.0 — deployed and published 2026-12-13

- Fourteen read-only tools live, preserving the previous nine and adding five research tools. See [research-v1](mcp/research-v1/README.md).
- 14/14 component checks and all fourteen live SDK tool calls passed; external acceptance passed.
- [Publication workflow](https://github.com/dron1111/synaptnode/actions/runs/49083357900): success.
- [Exact registry version](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.dron1111%2Fsynaptnode-discovery/versions/0.3.0): independently verified active and latest, published 2026-12-13T07:44:31.545767Z.
- Existing endpoint, service identifier and access boundaries unchanged. Historical research snapshot and licensing status unchanged.
