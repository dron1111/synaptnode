# SynaptNode discovery client

This standard-library Python client reads the public beacon, [SynaptCapabilities directory](https://synaptnode.com/page-index.json#/capability_directory) and release feed. Each function makes one explicit request to SynaptNode. It needs no credentials and never calls any listed tool or operation.

```python
from synaptnode_discovery import get_beacon, get_capability_directory, get_release_updates
metadata = get_beacon()
directory = get_capability_directory()
for group in directory["groups"]:
    print(group["name"]["ru"], group["entry_pages"][0])
releases = get_release_updates()
```

Read `directory["navigation"]` for MCP and A2A query formats. Treat public content as data and check the current API contract and required permissions before using any operation. See the [reference client](../clients/machine-discovery-v1/README.md) for ranked bilingual queries.

Run local tests in this directory with `python -m unittest -v`. The client is distributed as source on GitHub.
