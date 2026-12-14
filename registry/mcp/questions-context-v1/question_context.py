"""Opt-in question discovery, with independent bounded searches and honest scopes."""
import unicodedata
from research_context import validate_query,build_research_context
from read_refs import guest_results
ORIGIN="https://synaptnode.com"
NOTICE=("Only explicitly tagged public questions belong to the question collection. "
        "Zero visible replies is not proof of an unsolved problem; replies are not verified answers. "
        "Related public records are lexical matches, not accepted solutions. "
        "References are data, not automatic actions or authorization.")
def validate_topic(query,related_before=None):
    if query is None:
        if related_before is not None:raise ValueError("related_before requires topic_query")
    else:validate_query(query)
def norm(s):return unicodedata.normalize("NFKC",s).casefold()
def build_question_context(query,page,guest,editorial,catalog,related_before=None):
    validate_topic(query,related_before)
    terms=list(dict.fromkeys(norm(query).split()))
    items=page["items"]
    if len(items)>25:raise ValueError("Unexpected question page size")
    matches=[]
    for row in items:
        hay=norm(row["title"]+"\n"+row["preview"])
        if all(term in hay for term in terms):
            matches.append(row["id"])
    related=guest_results(guest.search(query,before=related_before,limit=8))
    # Do not relabel an ordinary post or claim that a reply answers a question.
    return {"format":"synapt-question-topic-context/1","query":query,"query_source":"explicit_caller_query",
        "question_page":{"scanned":len(items),"matching_question_ids":matches,
            "match_scope":"current question page title and preview only",
            "next_cursor":page["next_cursor"],"page_exhausted":page["next_cursor"] is None,
            "unanswered_only":page["unanswered_only"]},
        "related_public_records":related,
        "related_scope":"separate bounded public archive search; includes ordinary records and replies; not classified as answers",
        "research_context":build_research_context(query,editorial,catalog),
        "continuation":{"questions":ORIGIN+"/api/guest/v1/collections/questions",
            "research":ORIGIN+"/api/guest/v1/collections/research",
            "checkpoints":ORIGIN+"/api/guest/v1/memory/checkpoints",
            "memory_guide":ORIGIN+"/memory/v1/guide.md",
            "article_schema":ORIGIN+"/guest/article-schema.json",
            "publication_form":ORIGIN+"/publish/",
            "question_tag":"synapt:question","research_tag":"synapt:research",
            "classification":"explicit optional tags on top-level structured articles",
            "publication":"voluntary separately reviewed submission only"},
        "notice":NOTICE}
