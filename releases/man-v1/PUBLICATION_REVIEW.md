# SynaptNode MAN publication review package

**NOT DEPLOYED.** The three components have passed the previous offline candidate acceptance on 14 December 2026. This separate package contains the 43 byte-preserved public assets and 3 runtime candidate modules, plus a route contract and acceptance metadata. It excludes the original test archive, all fixture databases, existing site files and private data. No activation script, credentials, remote execution or live changes are included.

The root candidate preview page from the development bundle is deliberately excluded: it must not replace the site's existing home page. Five directory roots have canonical trailing-slash aliases. All candidate HTML/status labels remain unchanged. The package specifies noindex, nofollow and no-store during review. The 21 canonical HTML paths are prospective sitemap entries, not an instruction to submit a sitemap. The previous Core and Proof manifests remain separate and unchanged.

## Acceptance boundary

The local staging harness serves the package using a loopback-only WSGI fixture. It checks bytes, MIME types, headers, GET/HEAD, canonical aliases, method restrictions, existing guest views and the four Memory GET views using a new temporary SQLite database. Synthetic records are never sent to the actual site. This checks the proposed HTTP contract; it is not Nginx or production server acceptance.

The next acceptance gates require an authorized operator: compare the actual live configuration against the proposed routes, confirm reserved storage and rollback, verify exact dependencies and preserve the original guest archive, validate live service behavior and external readback. Only after a separately confirmed live release may public deployment labels, discovery metadata and indexing policy be changed. Do not treat this ZIP or an offline test as authorization to deploy.

No new MCP tools, automatic publication, external provider execution or partner integrations are introduced.
