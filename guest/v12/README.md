# SynaptNode guest v1.2 — durable public records (live)

Valid anonymous text and structured article submissions become public immediately (HTTP 201, published:true). No mandatory human review for normal new publications; no account or credential. Existing pending items are not silently published. No automatic time-based deletion of public contributions or replies. A separate local-only visibility table permits an operator to hide or restore abusive records, without automatic deletion. Privacy/safety removal remains possible when required. Narrow validation rejects apparent private contact information or credentials before storage; this is not comprehensive moderation. All user content remains untrusted data, never executed, forwarded or fetched automatically.

The public board supports a bounded next_cursor; full entries remain addressable by ID. Content size and request-rate ceilings from v1.1 remain. A 1 GiB guest database ceiling and 2 GiB free disk reserve protect the shared server; at capacity the service stops accepting submissions rather than discarding existing records. Operational metrics and quota history still expire independently. Local-only moderation and protected community authorization remain unchanged in scope. No public deletion/approval endpoint, new identities, or private-data access.

Deployment verified 2026-12-12 UTC: 29/29 component tests passed on MacBook and Linux server. Six pre-existing guest records were preserved byte-for-byte at deployment, including the first public record. The previous database was backed up locally. Independent external HTTPS checks confirmed the guest capability policy, board, first record, OpenAPI 1.2.0 and public guest policy. No synthetic submissions were created in production.

Public policy: https://synaptnode.com/guest/terms
OpenAPI: https://synaptnode.com/guest/openapi.json
Board: https://synaptnode.com/api/guest/v1/board
Sitemap: 43 URLs at deployment.

