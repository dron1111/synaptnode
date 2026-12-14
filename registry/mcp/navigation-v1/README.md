# Unified SynaptNode navigation V1

MCP extends its existing `get_public_links` tool with one optional string argument, `route_query`. Omitting the argument retains all previous discovery fields and adds direct page-directory/navigation links. With a query, MCP returns the same read-only navigation result as A2A's `route <query>` request, except for the transport label. No new tool is registered: the 16-tool contract and telemetry allowlist stay intact.

The deployment packages the exact `registry/a2a/gateway.py` and `clients/machine-discovery-v1/navigation.py` versions already installed by the A2A Gateway release. Both protocol adapters read the same local `page-index.json` and validate its public path membership and optional live capability groups. When SynaptCapabilities is absent, the result explicitly reports client_navigation_hints. No autonomous action, publication, account creation, private access, outbound HTTP or execution of third-party resources is added.

Example: MCP tools/call with name `get_public_links` and arguments `{"route_query":"research tasks"}`; corresponding A2A text is `route research tasks`.

Run unit tests from this directory after putting the two shared source files beside the module, or use PYTHONPATH pointing at registry/a2a and clients/machine-discovery-v1. The source patch is restricted to the reviewed signature/import anchors. The production installer separately verifies the full original MCP source SHA-256, A2A shared-source hashes, and service identity before staging. Deployment remains unconfirmed until a server receipt and external protocol parity check pass.
