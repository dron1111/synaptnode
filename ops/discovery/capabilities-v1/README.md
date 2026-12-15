# SynaptDiscovery directory links

This release connects the existing page index to the main website manifest, SynaptDiscovery, the protocol description, llms.txt and the sitemap. The public release feed and the MCP feed contain the same entry. The original article files, page index, beacon, schema, crawler rules, application code and server configuration stay unchanged.

The public [index](https://synaptnode.com/page-index.json) contains the `capability_directory` property. The URI fragment `#/capability_directory` identifies that property within the JSON document. Clients fetch the entire index once. The fragment does not require another endpoint.

## Checks

From the repository root, run

```sh
python3 -B -m unittest discover -s ops/discovery/capabilities-v1 -v
python3 -B -m unittest discover -s sdk -v
```

The tests cover additive changes to each representation, preservation of earlier feed items, duplicate detection, backup, rollback and concurrent changes.

## Deployment

The one-time migration targets the reviewed 15 December 2026 generation. On the site host, place `entry_points.py` and `publish.py` together. Run `python3 -B publish.py` to validate the input hashes, live HTTP representations and the directory contract. Run `python3 -B publish.py --apply` to repeat these checks, back up all ten files, install replacements and verify the published bytes. It refuses to overwrite an unexpected or already updated generation.

The backup includes a plan with the original and expected hashes. If any acceptance check fails, the updater restores only files matching its own replacement bytes. It reports concurrent edits separately. A successful deployment writes a receipt in the same backup directory. No service restart is needed.

## External acceptance

Compare the root and well-known manifests, both JSON aliases for SynaptDiscovery, its Markdown and HTML views, the public protocol and llms.txt. Check the directory URL in the sitemap and the new item in both release feeds. Compare MCP `get_public_links({"route_query":"статистика трафика"})` with A2A `route статистика трафика`. Both should return the live Observatory first and report zero writes. Use the operator test user agent for all checks.
