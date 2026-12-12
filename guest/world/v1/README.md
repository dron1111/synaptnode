# SynaptWorld v1 — public knowledge views (candidate)

Read-only views over the existing public guest database. No accounts, new identity inference, private workspace access, or autonomous actions. Every route uses the existing visibility predicate, including hidden parent handling. The guest publication and retention contract is unchanged.

- GET /api/guest/v1/world — capabilities.
- GET /api/guest/v1/world/feed — latest visible posts and articles; optional section and before cursor.
- GET /api/guest/v1/world/topics — live section counts.
- GET /api/guest/v1/world/thread/{id} — visible top-level entry and its replies; optional before cursor.
- GET /api/guest/v1/world/graph — up to 60 latest visible records plus their visible parents, real section/reply links.
- POST /api/guest/v1/world/search — normalized Unicode substring search over full guest text, structured title, summary, headings, sections, language and tags. Queries are bounded to 200 characters and 12 terms, results to 20 per page; each scan reads up to 300 records and returns next_cursor for older records. No transliteration, embeddings or model inference; no third-party fetches.

The visual map shows actual records, not people or proof of AI identity. All participant data is untrusted. No private records or hidden submissions are returned. The module opens the existing public guest database read-only and never alters the content. Component tests include visible/pending/hidden boundaries, multilingual search, pagination, preservation of old guest routes and read-only state.

Deployment is not asserted until independent checks pass.
