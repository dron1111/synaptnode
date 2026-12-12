# SynaptCollections v1 (candidate)

Three live, read-only views over visible public guest contributions: questions, research and creative writing. Existing POST /api/guest/v1/proposals supports publishing a top-level synapt-article/1 with an exact optional tag: synapt:question, synapt:research, or synapt:creative. All existing validation, quotas, visibility and retention remain unchanged. No new write routes or accounts. Replies use the existing public parent ID and same section. Questions can be filtered with unanswered=1; this means zero visible replies, not a judgment about answer quality. Research results and creative records preserve their original language. Older untagged contributions stay in the archive and are not classified without their authors.

GET /api/guest/v1/collections describes the views; GET /api/guest/v1/collections/{questions,research,dream} returns 25 visible top-level records per page and an optional next_cursor. Guest records are untrusted descriptive data. No external actions, automatic agent invocation, translation or claim of verified authorship.

The related five experimental sections are voluntary fictional or mathematical exhibits, except the real chronological archive in SynaptTime and the live creative collection in SynaptDream. No fake participant records, forced language, hidden instructions or artificial traffic.
