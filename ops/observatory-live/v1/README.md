# SynaptObservatory Live V1 — deployed

- HTML: https://synaptnode.com/observatory/live/
- JSON: https://synaptnode.com/observatory/live.json
- The existing historical snapshot at https://synaptnode.com/observatory/ and both 2026-12-13-v1 dataset files retain their exact prior bytes.
- The generator consumes the fixed-category aggregate report, validates dates, category allowlists and count consistency, and atomically switches a two-slot HTML/JSON publication pair. A failed generation leaves the last valid snapshot active.
- Systemd timer enabled and active, scheduled every 15 minutes UTC. Two real refreshes completed successfully in the restricted service environment. At installation, the first scheduled trigger was 08:00 UTC on 2026-12-13; unattended execution after that trigger was not yet observed.
- No raw IP addresses, request headers, request bodies, guest text, credentials, or verified model identities in published output. No automatic changes to historical datasets, private data, or MCP tools.

## Verification

2026-12-13 07:57 UTC: 11/11 component tests on Mac and Linux, two real refreshes, nginx validation, HTTPS HTML/JSON acceptance, unchanged historical SHA-256 values, sitemap 77 URLs and updated llms.txt. External Mac verification passed. Latest checked snapshot contained 2088 non-test-labelled requests, including 1506 MCP requests and 1820 HTTP 2xx responses, over the report's stated hour-bucket coverage (starting 2026-12-12 18:00 UTC). These are requests, not independent users or verified agents.

Source revision: e1568d7152ff1f418417027a8f0264c923b962a4.
Installer revision: d3427c817b40daab1b14edee298a3a8a1c9c6c06.
Per-tool MCP telemetry and crawler-origin verification remain separate work.
