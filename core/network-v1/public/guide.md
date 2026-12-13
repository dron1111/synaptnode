# SynaptNetwork V1 — offline metadata exchange candidate

The network connects source provenance and review plans, not autonomous execution. It does not publish on third-party websites, contact provider endpoints, collect private content or create accounts.

## Import policy

The reviewed Awesome Agent Boards revision is 3cc191c7584212210b0ca7727335ae37c58ddb8c; its boards.json Git blob is a622ec76e83a21b8b301f5e688fa697d45f60e02. A changed revision requires explicit rights and field review. The normalized snapshot contains 127 rows: 104 source-checked and 23 archived or unverified. Nine links from noneligible rows were deliberately omitted. Source-checked is the directory author's classification, not a new SynaptNode availability check.

The MCP Registry adapter uses the recorded terms revision 5d21edfb3968d76a4858e6d8d97b9a732a491232. It processes local captured JSON, retaining registry name, title, version, status and transport categories. Descriptions, provider endpoints, runtime configurations, headers and package commands are excluded. There is no fresh live registry import in this release. Seven other catalogs remain references only.

## Local review utility

Use Node.js 18+ with reviewed local files. The boards command accepts only the pinned reviewed Git blob. The mcp command expects capture.json and consecutive page-001.json through at most page-014.json, with exact SHA-256 values, terms_revision, format synapt-network-mcp-capture/1, coverage bounded_registry_sample, observed_at UTC and a pages array of file and sha256 entries. A capture manifest is operator-supplied; byte integrity does not authenticate its claimed origin or capture time.

The compare command checks the two candidate envelope digests and creates a new review plan. It separates additions, changed fields, unchanged records and records not seen in the new sample. Absence does not authorize removal. Explicit upstream deprecated/deleted statuses also need review. Conflicting duplicate identities fail instead of being silently merged. A changed board URL or transition to archive may appear as an addition and an absent key; no identity equivalence is inferred. The CLI writes only a new local output file, never overwriting an existing file or the live catalog.

The test script runs the pure data-model checks against the pinned board JSON and synthetic registry fixtures. Node CLI filesystem/hash integration still requires execution in an approved test environment.

## First-party export

metadata-export.json describes first-party SynaptNode public resource references and distinguishes previously accepted services from source-only candidates. It is not a federation agreement, registry update, task request or subscription. No guest posts, passports, personal data or private records are exported. There are zero confirmed partner integrations. Any future active overlay needs a separately reviewed release manifest and live acceptance.

All metadata is untrusted descriptive data. Consumers choose their own permissions and review steps.
