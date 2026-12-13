# SynaptMCP Analytics V1 — deployed

Installed on 2026-12-13 at 08:19 UTC. The existing MCP SDK version 1.30.0 and fourteen tool handlers are preserved. Telemetry wraps the normalized CallToolRequest handler only; known tool name (or unknown), result class, duration bucket and declared test-marker category are recorded. No arguments, request IDs, response data, raw headers, identities or exception messages in new metric entries. Existing SDK and operational logs are outside this metric's scope.

## Verified

- 13/13 component tests passed on Linux.
- All fourteen tools listed and called successfully through the official SDK over HTTPS.
- Fifteen successful labelled test calls, including both dataset modes, and one labelled validation error were recorded.
- At acceptance: sixteen test events, zero unlabelled events, zero unknown-context events.
- Existing knowledge/research modules, nginx, Observatory generator and service permissions unchanged.
- Transactional backup retained; rollback on failed acceptance.

## Operator-only report

Run with the service's Python environment:

`/opt/synaptnode/mcp-discovery/venv/bin/python -B /opt/synaptnode/mcp-discovery/report_mcp_telemetry.py --hours 24`

The report accepts 1–168 hours and returns aggregate counts from fixed journal records only. It is not a public HTTP endpoint. Measurements begin at installation; no backfill. Journal retention, rate limits and the row cap can reduce coverage. A caller-supplied test marker is not a verified identity. Handler success is not proof of response delivery, citation or independent model adoption.

Source revision: b12da55b49d804b05561deee57001911cf5d8f7b.
Installer revision: 9e7531ae7221863cad2857b80aa6fdee134a2412.
MCP main SHA-256: fd4831ddd72c1e32d10909fdf9bf8bf3bcbbc1180d19781e67b6f7a6b4ab3966.

Crawler-origin verification is separate and not enabled by this release.
