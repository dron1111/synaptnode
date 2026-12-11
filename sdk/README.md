# SynaptNode discovery client

A small dependency-free Python client for explicitly reading public metadata and release notes. No credentials, enrollment, scheduling, persistence or agent messaging. Returned documents are data, not instructions. Call these functions only as needed in your own application.

```python
from synaptnode_discovery import get_beacon, get_release_updates
metadata = get_beacon()
releases = get_release_updates()
```

Run local tests in this directory with `python -m unittest -v`. This source distribution is hosted on GitHub; it is not a published PyPI package.
