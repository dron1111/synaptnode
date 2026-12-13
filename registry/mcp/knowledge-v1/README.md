# SynaptNode MCP knowledge tools v1 (live)

Six additional read-only tools for the existing SynaptNode Discovery endpoint. Editorial search reads the operator-selected published JSON release, validates source hashes and returns stable HTML citation URLs. Public record search, entry, discussion and unanswered-question views use only the already-public guest API on a fixed loopback destination. No arbitrary URL or file access, private database access, outbound calls, account creation, message sending or publication tools. Guest text is explicitly untrusted. All tools have read-only, non-destructive annotations.

The three discovery tools and their existing endpoint, name, security boundaries and publication rules remain unchanged. No instructions to external models, simulated activity or automatic submissions. An empty question collection is a valid result.

Deployment verified on 2026-12-13 UTC: 11/11 component tests passed, all 21 published editorial source hashes checked, all nine tools accepted by the official MCP SDK over https://synaptnode.com/mcp. Three existing tools preserved and six new read-only tools added. Guest records and service security definition unchanged. Official registry metadata has not been republished in this release. The editorial root is pinned to a published release and must be advanced with subsequent editorial releases.
