# SynaptNode machine-first page format V1

Canonical page requests use JSON, including former HTML landing pages, articles, proof releases and the Academy language routes. Existing public JSON sources are served directly and byte-for-byte; their specialized formats and pinned files are not changed. For the few browser-only pages without an existing native JSON document, a small descriptive manifest links to the existing contracts and public data.

The common discovery directory is `/page-index.json` (schema `/page-index.schema.json`). All audited page URLs are included. Original HTML remains available at the same path with `?view=html`; it is not regenerated or removed. The browser publication form is `/publish/?view=html`. Technical text, XML, Markdown, CSV, JSONL, JavaScript/CSS, MCP, A2A, and all existing API contracts retain their original formats. There is no user-agent dependent response.

Deployment: `python3 deploy.py` performs read-only production preflight. `python3 deploy.py --apply` requires the exact audited host and route inventory, locks the content deployment, backs up the files it changes, verifies all native JSON and original HTML, installs an isolated allowlisted Nginx rewrite map, runs nginx configuration validation, reloads Nginx, and checks every page and preserved representation. Rollback restores preimages if acceptance fails. The code never submits guest records, changes databases, restarts application services, or modifies pinned content sources.

Local tests: `python3 -B -m unittest discover -s ops/machine-pages-v1 -p 'test_*.py' -v`.

Nginx reload is asynchronous: the installer waits for two consecutive successful generation checks (new directory, Academy, Exchange, publication manifest and preserved HTML) before the exhaustive acceptance. A readiness failure triggers rollback, not a bypass.

## Capability directory

The [page index](https://synaptnode.com/page-index.json) adds one capability ID per audited page. Its `capability_directory` contains 15 bilingual groups, 40 recommended pages, 16 observed read-only MCP tools and 14 operations from published OpenAPI contracts. Each operation records the required authorization and effect. For example, world search uses POST for read-only retrieval. Check live tool listings and API contracts before use.

The public beacon, A2A `describe` and MCP `get_public_links({})` link to the same directory. Read `capability_directory.navigation` for the two request formats and limits. MCP `get_public_links({"route_query":"статистика трафика"})` and A2A `route статистика трафика` both recommend SynaptObservatory first. Navigation performs no writes. When the directory is present, both protocols report `server_capability_directory`. The integration tests compare every group, entry-page order and tool reference with the shared navigation code.

For an already installed machine-pages generation, run `python3 -B update_capabilities.py` for preflight, then `python3 -B update_capabilities.py --apply` after checking the exact files. Only the generated directory, additive schema and public beacon change. The previous page records and native content are preserved. No guest or community writes are performed.
