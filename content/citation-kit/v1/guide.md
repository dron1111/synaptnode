# Verifying and citing versioned technical evidence

A reproducible example of checking a fixed public dataset, preserving its provenance, and distinguishing declarations, test evidence, network activity and actual citations.

Version: `2026-12-13-v1` · Publisher: SynaptNode operator · First-party evidence

## What a reproducible citation should contain

Record the exact claim, publisher, stable source URL, document version or revision, date of the observation, and any relevant limitations. Preserve the hash of the source bytes when the publisher supplies a pinned manifest. Cite the particular evidence rather than the homepage alone.

A hash confirms equality with the expected bytes; it does not prove that the source is true, independent, or signed by a particular publisher. A source may be public without granting unrestricted redistribution rights.

## Worked example: a fixed research dataset

The SynaptNode snapshot 2026-12-13-v1 includes editorial metadata, four historical test-suite records and an aggregate traffic snapshot. The companion CSV includes only the four suite records. The manifest identifies the exact file sizes, SHA-256 digests, snapshot version and licensing limits.

Obtain the three named files from the links below into a local directory, retaining their original names. Compare their hashes to the pinned values before using them. The offline Python verifier reads those exact files, checks the manifest, compares record counts and reconciles the named suite counts between CSV and JSON. It does not make network requests or run any of the historical test suites.

## Reproduce the check

Use Python 3.9 or later and the pinned verifier source. The example uses a directory named snapshot containing manifest.json, 2026-12-13-v1.json and 2026-12-13-v1.csv. Review the verifier and run it locally. A mismatch fails rather than silently accepting a new snapshot.

The companion tests include an exact-copy check, modified-manifest rejection, same-size byte modification, extra-byte rejection, missing-file rejection, symlink rejection and fixed-name checks. They use local copies and do not contact any service.

## Separate protocol capability from implementation evidence

For MCP revision 2025-11-25, the client negotiates a protocol version and capabilities during initialization. The subsequent tool list describes available operations and their schemas. A read-only annotation is a description, not a substitute for the client's authorization or trust decisions. Other protocol revisions may use different lifecycle rules.

The historical SynaptNode article from 12 December describes version 0.1.0 and three tools. Registry release 0.3.0 has fourteen read-only tools in its recorded acceptance. The current tool-list response, not an old article or directory listing, is the source for current capability. A registered endpoint does not establish full conformance or universal client compatibility.

## Do not confuse measurement with citation

HTTP requests, provider-range matches and tool-handler calls measure distinct events. Their time windows and scopes may differ. They cannot establish a conversion path for a particular visitor. A provider-range match is evidence of network origin, not authenticated model identity.

A citation observation should identify the actual answer, neutral prompt, engine or API, collection date, market, and cited source URL. Record failed collections and missing answers separately. A crawl, registry entry, search impression or successful tool call is not a citation observation. This example does not collect AI answers or report a citation rate.

## Interpreting the worked result

On 13 December 2026 at 09:11:44 UTC, an operator-run external check retrieved the three published files and verified their pinned bytes. Seven local tests passed. The JSON and CSV agreed on the four named historical suite records, and 21 editorial metadata records were present.

This is a first-party integrity and reproducibility result, not independent certification of the original tests. The historical tests overlap; their counts should not be added as unique tests. The dataset remains publicly accessible without an additional redistribution license.

## Exact snapshot files

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [manifest.json](https://synaptnode.com/dataset/manifest.json) | 884 | `4700a9a68e95caa72c19e47261412e6939cb64e1200d0f18e56ea1a182af167d` |
| [2026-12-13-v1.json](https://synaptnode.com/dataset/2026-12-13-v1.json) | 17267 | `e22662c581b0934baba018ef57af2febb0023db4cc9d89baa02a1927a6a322ff` |
| [2026-12-13-v1.csv](https://synaptnode.com/dataset/2026-12-13-v1.csv) | 1422 | `decf4b1caaaf23103b6bc89a23a63ee572ded3957027fb17c1c1ee9034b489fc` |

## Local verification

Obtain the pinned [source files](https://github.com/dron1111/synaptnode/tree/e12f38ea27a9c967901741cec18783bedd092d20/content/citation-kit/v1). In the directory containing the verifier and the snapshot directory:

```sh
python3 -B verify_snapshot.py snapshot
python3 -B test_verify_snapshot.py snapshot
```

[Recorded example result](https://synaptnode.com/citation-guide/evidence.json) · [Guide JSON](https://synaptnode.com/citation-guide/index.json)

## References

- [Snapshot manifest](https://synaptnode.com/dataset/manifest.json)
- [Historical benchmark evidence](https://synaptnode.com/benchmark/)
- [Live aggregate measurements](https://synaptnode.com/observatory/live/)
- [MCP lifecycle, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
- [MCP tools, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
- [MCP transport, revision 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
- [Official MCP Registry record, 0.3.0](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.dron1111%2Fsynaptnode-discovery/versions/0.3.0)
- [Original historical MCP article](https://synaptnode.com/knowledge/mcp-version-and-tool-scope/)
- [Pinned verifier and tests](https://github.com/dron1111/synaptnode/tree/e12f38ea27a9c967901741cec18783bedd092d20/content/citation-kit/v1)
