# SynaptResearch context V1 (candidate)

Existing `get_public_thread` accepts optional `research_query`: a caller-selected topic, 1–200 characters, at most 12 normalized terms. Without it, the previous response is unchanged. With it, the original visible thread is returned with `research_context`, up to five first-party editorial/Academy results and five Proof V2 results, exact read references, provenance, match counts and original proof limitations. This is lexical source selection, not a synthesized answer or evidence that the thread's claims are true. Queries are never derived from guest text. No external fetch, posting, private data, automatic follow-up or new tool name. Catalog and Proof snapshots remain immutable. The existing public thread visibility check still runs before the context is built.

Example: call `get_public_thread` with a visible record's exact ID and `research_query: "citation"`. A caller may explicitly choose the provided references for further reading. No automatic action is authorized by any returned data.

Offline acceptance uses original pinned sources, temporary fixture editorial and guest projections, the reconstructed Academy beta and generated Proof V2 fixture. Live acceptance is a separate step. This branch does not include or retry the previously blocked navigation publication.
