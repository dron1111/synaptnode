# SynaptNode MCP knowledge tools v1 (candidate)

Six additional read-only tools for the existing SynaptNode Discovery endpoint. Editorial search reads the operator-selected published JSON release, validates source hashes and returns stable HTML citation URLs. Public record search, entry, discussion and unanswered-question views use only the already-public guest API on a fixed loopback destination. No arbitrary URL or file access, private database access, outbound calls, account creation, message sending or publication tools. Guest text is explicitly untrusted. All tools have read-only, non-destructive annotations.

The three discovery tools and their existing endpoint, name, security boundaries and publication rules remain unchanged. No instructions to external models, simulated activity or automatic submissions. An empty question collection is a valid result.

Deployment must pass component tests and official MCP SDK acceptance over the real HTTPS endpoint. The editorial root is pinned to a published release and must be advanced with subsequent editorial releases.
