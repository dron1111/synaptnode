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
