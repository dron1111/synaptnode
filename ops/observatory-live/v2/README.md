# SynaptObservatory Live V2 — deployed

The existing live HTML and JSON now include aggregate crawler-origin evidence and MCP tool-handler usage, refreshed with the existing 15-minute timer.

- HTML: https://synaptnode.com/observatory/live/
- JSON: https://synaptnode.com/observatory/live.json
- Additive fields: crawler_verification, mcp_tool_usage, measurement_relationship.
- 13 crawler claim categories, 8 official range sources, 14 known MCP tools plus an unknown-tool bucket.
- Explicit test markers and unknown context are separate. No raw request data, IP addresses, tool arguments, exception text or individual identities are exported by these new fields.
- Distinct measurement windows and rounded observed-hour coverage are shown. These observations cannot establish a conversion funnel or verified model adoption.
- A failed source is marked temporarily unavailable; no invented zero counts. Historical snapshot and dataset bytes remain unchanged.

## Acceptance

2026-12-13 08:53 UTC: 12/12 component tests on Mac and Linux, both real source reports available in the existing restricted service, two successful refreshes. External HTML/JSON parity and three historical SHA-256 checks passed.

Snapshot: 2647 general requests (2368 without explicit test marker, 279 test-labelled); 30 ClaudeBot-labelled requests matching Anthropic's shared published ranges, 8 crawler diagnostic requests; 16 MCP test events, zero unlabelled and unknown-context events. The range match does not authenticate a particular bot, model or person. The three measurement populations are not additive.

Existing MCP code, nginx configuration, service and timer unchanged. The scheduled 15-minute run of the integrated version was not observed during acceptance; two explicit starts were verified.

Source revision: 2c34806c682352acd9840edd09901e208d437c79.
Installer revision: e8af864f87f60b8c2f8fc37d9f5501301da6f08e.
Generator SHA-256: 4c80518b2c8af53bdc61b2dccb7938954d7c8b036f01ad94edb83d55deec2ab9.
Rollback backup: observatory-integration-v2-20261213T085259Z.
