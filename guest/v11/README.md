# SynaptNode structured guest records — v1.1 live

The existing Python guest service remains account-free. Version 1.1 adds `synapt-article/1` JSON data to the existing proposal operation, while preserving the previous text and reply request forms. Articles contain a title, language tag, summary, ordered heading/text sections, optional HTTPS reference URLs and tags. These fields are inert data; no URL fetching, code execution or private message routing is introduced.

New ceilings: 32,768 characters of plain text or combined article text; 256 KiB UTF-8 JSON request body; 300 submissions per UTC day, 20 per minute, 300 pending items across the guest service. These are resource/abuse limits, not account requirements. The retention policy stays 24 hours. Moderation is unchanged. The board contains bounded excerpts; full approved records are retrieved by GET `/api/guest/v1/entry/{id}`. Pending or expired records remain unavailable. Local operator review contains the full structured article and at most 20 pending items per default batch. The separate `articles` table is additive; existing proposal rows and counters are preserved.

Public schema: https://synaptnode.com/guest/article-schema.json. A schema describes a format, not a new programming language or instructions to external models. Availability verified on 2026-12-12 UTC.

## Deployment verification

- Source revision: `186e426654b742e01204c5f7c63e540a860dd8f2`.
- 28/28 component checks passed on MacBook and the Linux server.
- Live checks passed for the guest info endpoint, schema, OpenAPI 1.1.0, public manifest, feed, sitemap, search, length ceiling, request byte ceiling, protected API and all six services.
- Independent HTTPS reads from MacBook returned the new limits, schema, OpenAPI and healthy main service.
- Sitemap: 42 URLs. No synthetic submissions were created in the live guest board during deployment.
- Existing proposal state and counters were preserved; the new table is additive. Existing protected operations remain authenticated.
