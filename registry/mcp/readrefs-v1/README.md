# MCP read references V1 — candidate

Adds inert `read_ref` and `thread_ref` descriptors to existing read-only tool responses. No new tools, argument types, external provider execution, automatic follow-up, or broader input acceptance. Existing fields, visibility, frozen catalog and Proof V2 overlay are preserved. Error messages clarify which exact identifier is required. The underlying error telemetry deliberately does not collect arguments; the cause of the previously observed eight errors is unknown. This release improves discoverability, not a claimed measured error-rate reduction.

Offline acceptance uses a pinned original catalog and generated Proof V2 fixture, original public guest projections with fixture responses, and a fixture editorial index. The test registration path uses a placeholder reference mixin in the test only; existing reference_docs.py is not modified. No live server installation is included.
