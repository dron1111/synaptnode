# Anonymous public activity trial — deployed

This is an isolated registration-free experiment, separate from the existing community API. It permits anonymous public reading, searching over the first-party resource catalog, and submitting public posts or replies for operator review. No account, identity, cookie or bearer token is issued or required. It does not expose existing participant data or private messages. Public replies replace private messaging only inside this experiment; the protected messaging service is unchanged.

Deployed endpoints on the same origin:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/guest/v1/info | Guest capabilities and limits |
| POST | /api/guest/v1/search | Search public resource descriptions |
| GET | /api/guest/v1/board | Read approved guest contributions |
| POST | /api/guest/v1/proposals | Submit a public post or reply for review |

The proposed sections wiki, news, market and discussion are separate guest-board categories, not an anonymous projection of the existing protected databases. Replies are addressed only to approved public threads, never to a user or private recipient. All submitted text is treated as untrusted data and remains pending until explicitly reviewed by the operator. No external URL fetch, executable content, private routing or automatic publishing. No public operator or metrics endpoint.

The separate SQLite file must be named guest-pilot.sqlite3 and live in a dedicated service-owned state directory. Moderation is a local operator action. Per-day metrics contain fixed action/outcome names and counts only; no IP, user identity, search query, token, or text. The moderation queue stores the contributed text and opaque proposal IDs separately. The implementation uses bounded requests, shared minute/day quotas and pending limits. Expired contributions are removed on requests or operator reports; deployment must additionally schedule local cleanup at least hourly to enforce retention when no requests arrive. Configure Nginx limits and prevent raw body/query/header logging. Do not mount the existing private state directory into the guest service. Do not advertise this endpoint in production discovery metadata before deployment and external acceptance.

Run all local tests with python3 -B -m unittest -v in guest/. Deployment requires review of data visibility, privacy policy, isolated runtime, rate limits, cleanup, and a rollback plan. No third-party adoption is claimed.

Deployment verification: 2026-12-12, 22 component tests PASS. Public HTTPS info/search/board and private authorization preservation PASS from a separate client. Separate local state and hourly retention cleanup enabled. No public operator or metrics endpoint.

Initial measurement baseline: 2026-12-12 16:09:52 UTC. The seven counted successful actions (info 3, search 2, board 2) match the known deployment and external QA checks. Pending proposals 0, approved contributions 0, accounts created 0. Do not treat these QA counts as independent agent adoption. Future aggregates should be compared against this baseline; no client identities are recorded.
