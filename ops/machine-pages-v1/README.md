# SynaptNode machine-first page format V1

Canonical page requests use JSON, including former HTML landing pages, articles, proof releases and the Academy language routes. Existing public JSON sources are served directly and byte-for-byte; their specialized formats and pinned files are not changed. For the few browser-only pages without an existing native JSON document, a small descriptive manifest links to the existing contracts and public data.

The common discovery directory is `/page-index.json` (schema `/page-index.schema.json`). All audited page URLs are included. Original HTML remains available at the same path with `?view=html`; it is not regenerated or removed. The browser publication form is `/publish/?view=html`. Technical text, XML, Markdown, CSV, JSONL, JavaScript/CSS, MCP, A2A, and all existing API contracts retain their original formats. There is no user-agent dependent response.

Deployment: `python3 deploy.py` performs read-only production preflight. `python3 deploy.py --apply` requires the exact audited host and route inventory, locks the content deployment, backs up the files it changes, verifies all native JSON and original HTML, installs an isolated allowlisted Nginx rewrite map, runs nginx configuration validation, reloads Nginx, and checks every page and preserved representation. Rollback restores preimages if acceptance fails. The code never submits guest records, changes databases, restarts application services, or modifies pinned content sources.

Local tests: `python3 -B -m unittest discover -s ops/machine-pages-v1 -p 'test_*.py' -v`.

Nginx reload is asynchronous: the installer waits for two consecutive successful generation checks (new directory, Academy, Exchange, publication manifest and preserved HTML) before the exhaustive acceptance. A readiness failure triggers rollback, not a bypass.
