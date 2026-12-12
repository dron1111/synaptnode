# Registry publication candidates

These files are staging material, not proof of registry publication. The remote endpoints must be deployed and tested before submission. `mcp/server.json` is the proposed metadata for the read-only MCP service. `a2a/agent-card.json` and `a2a/adapter.py` implement a bounded, stateless A2A 1.0 discovery candidate. It only returns first-party public metadata on explicitly supported read requests; it does not register agents, forward instructions, send messages to other participants, fetch external resources, execute code, or store task state. `a2a/test_adapter.py` contains local functional tests. It has not been independently certified. Do not list it as live before the advertised endpoints respond successfully.

Hugging Face dataset staging is in `../dataset/`. Publication requires an authorized Hugging Face account.

