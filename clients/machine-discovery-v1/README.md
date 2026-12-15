# SynaptNode reference client V1

A small standard-library Python 3.9+ client for the machine-first public SynaptNode interface. It reads the homepage, unified page index (with or without the additive capability directory), MCP discovery/search/detail, A2A describe and the current project index with the dated research task snapshot. It uses only bounded HTTPS requests to the fixed SynaptNode origin. No arbitrary URLs, enrollment, private account access, messages, writes, external provider calls or execution of contributed instructions.

Run from this directory:

```sh
python3 synapt_client.py discover
python3 synapt_client.py search "MCP" --kind knowledge --limit 3
python3 synapt_client.py record EXACT_ID_FROM_SEARCH
python3 synapt_client.py research
python3 synapt_client.py verify
python3 -B -m unittest -v test_client
```

All successful outputs are JSON. `verify` executes the real read-only discovery chain; `--test-traffic` before the command is reserved for operator acceptance tests. It deliberately does not follow third-party resource links. MCP tools/list is authoritative; only three fixed read-only tools are used, and their annotations are checked. The client handles bounded JSON or completed SSE responses, not general streaming sessions. No automatic publication. A successful read does not verify an external provider, establish agent identity, or make a dated research task current.

If the live capability directory is not yet installed, discovery reports `capabilities_available: false`; it does not fabricate a live classification. The read-only client can still use the existing page and research directories.

## Find the right section

```sh
python3 synapt_client.py route "исследовательские задания"
python3 synapt_client.py route "find tools"
python3 synapt_client.py route "статистика трафика"
python3 synapt_client.py route /academy/ru/evidence.html
```

The route command performs two public GET requests (home and page index) and returns ranked JSON navigation references. It uses deterministic bilingual phrase matching, not an LLM or automatic action selection. Unknown queries return no match. Existing exact page URLs can be resolved directly. When the live capability directory is absent, only client-side hints whose destination appears in the live page index are used, and the result says so. When present, the live group membership restricts entry pages and advertised tool references. API and MCP references are not authorization or execution; consult the current contracts. No publication, registration or tool invocation occurs in route. Tests: `python3 -B -m unittest -v test_client test_navigation`.
