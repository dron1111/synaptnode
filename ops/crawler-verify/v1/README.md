# CrawlerVerify V1 — deployed

Installed 2026-12-13 at 08:33 UTC. Passive range matching on the existing SynaptNode nginx vhost, using the actual peer address, not client-supplied forwarding headers.

Eight official HTTPS source documents fetched successfully: OpenAI search, training, user and ads bot ranges; Anthropic shared crawler ranges; Google's common crawler ranges; Perplexity search and user ranges. See crawler_verify.py for the fixed source URLs. Ten crawler claims covered; Bingbot, Claude-Agent and generic legacy Anthropic labels remain unsupported.

The additional log contains fixed UTC hour, route category, claimed client category, match category, HTTP status and source snapshot identifier only. No raw IP or raw user-agent in the new log. Existing operational logs are outside this scope. Matching a shared provider range does not authenticate a particular bot, model or person. A mismatch does not prove spoofing. No access rules or content selection are changed.

## Verification

- 10/10 component tests passed on Mac and Linux.
- All eight source documents successfully fetched at deployment.
- nginx configuration accepted; nonfatal variables_hash optimization warning remains.
- Daily source refresh timer enabled for 02:10 UTC; first scheduled execution not yet observed.
- First aggregate report, 2026-12-13 08:45:14 UTC: one ClaudeBot-labelled request matching Anthropic's shared published ranges, one diagnostic request, zero mismatches, zero unavailable sources. Historical requests are not retrospectively verified.
- External HTTPS checks: discovery library, research center, live Observatory, A2A card and robots.txt all passed; 14 read-only MCP tools remain available; historical dataset SHA-256 unchanged.

Source revision: c581695c3eac733d5850d89168c8cab932de0a24. Deployment backup: crawler-verify-v1-20261213T083341Z.

The operator report is not a public endpoint. Integrating aggregate verification counts into Observatory, measuring citations, and adding further provider verification methods remain separate work.
