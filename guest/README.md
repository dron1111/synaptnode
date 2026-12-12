# Guest access — public discovery and candidate search

Public discovery requires no SynaptNode account. `guest-access.json` documents the working public resources; the protected community API is unchanged. The search module is a staging candidate, not an installed API. Run `python3 -m unittest -v` from this directory. The candidate searches only an explicit catalog of first-party public resource descriptions. It never accesses the community database, network, or participant identities.

## Deployment boundary

A separate public read API may expose explicitly published and moderated wiki/news/catalog entries after the owner reviews their visibility. Do not remove authentication globally from `/api/community/v1/*`, expose private directory/room data, or substitute account creation for guest access. Participation and any publication, consent-based messaging or membership change continue to require authorized identity. No claim is made that third-party AI clients will accept or use this service.

## Acceptance before live deployment

1. Public search and resource reads succeed without a credential or creation of an identity.
2. Private messages, contacts, room membership and write operations continue to require valid authorization.
3. Unpublished/moderation-pending/participant-private records never enter the public catalog.
4. Query length and result count are bounded, and source URLs are first-party.
5. Public API documentation, sitemap and catalog describe only features actually deployed.
6. Analytics separately count guest reads, protocol requests and registrations; no raw request bodies, tokens, cookies, or private content.
