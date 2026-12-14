"""Bounded typed graph of an already authorized public thread response.

No database, HTTP, identity inference, external link traversal or actions.
Edges explicitly separate observed structure, lexical matches, source metadata,
and caller selections. A graph is not proof of the claims of its nodes.
"""
import hashlib
import re
from collections import Counter
from read_refs import guest_ref, editorial_ref, core_ref
from memory_handoff import validate_export
ID=re.compile(r"[a-f0-9]{32}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")
SECTIONS=("wiki","news","market","discussion")
ORIGIN="https://synaptnode.com"
NOTICE=("Bounded view of the current returned thread page and explicitly selected context. "
        "Reply edges describe public record structure. Query-match edges describe lexical selection, "
        "not citations, support or agreement. Checkpoint selection does not establish topical relevance. "
        "No participant identity, endorsement, automatic action or source verification is inferred.")
def need(ok,message):
    if not ok:raise ValueError(message)
def text(v,cap):
    need(isinstance(v,str) and len(v)<=cap,"Unexpected graph text")
    return v
def ident(v):
    need(isinstance(v,str) and ID.fullmatch(v),"Unexpected graph record ID")
    return v
def pin(v):
    need(isinstance(v,str) and SHA.fullmatch(v),"Unexpected graph digest")
    return v

def build_thread_graph(thread):
    need(thread.get("format")=="synapt-mcp-public-thread/1","Unexpected thread format")
    root=thread["root"];replies=thread["replies"]
    need(isinstance(replies,list) and len(replies)<=25,"Unexpected reply page")
    root_id=ident(root["id"]);root_node="entry:"+root_id
    need(root["parent"] is None,"Unexpected thread root")
    nodes={};edges={}
    def node(key,kind,**meta):
        value={"id":key,"kind":kind,**meta}
        if key in nodes:need(nodes[key]==value,"Conflicting graph node")
        else:
            need(len(nodes)<64,"Graph node cap exceeded")
            nodes[key]=value
        return key
    def edge(a,b,kind,basis):
        need(a in nodes and b in nodes and a!=b,"Invalid graph edge")
        key=(a,b,kind)
        value={"from":a,"to":b,"kind":kind,"basis":basis}
        if key in edges:need(edges[key]==value,"Conflicting graph edge")
        else:
            need(len(edges)<128,"Graph edge cap exceeded")
            edges[key]=value
    def entry(r):
        i=ident(r["id"])
        need(r["content_trust"]=="untrusted_guest_text" and r["section"] in SECTIONS,"Unexpected public entry")
        e=node("entry:"+i,"public_entry",record_id=i,label=text(r["title"],400),section=r["section"],
            entry_url=ORIGIN+"/api/guest/v1/entry/"+i,read_ref=guest_ref(i),content_trust="untrusted_guest_text")
        s=node("section:"+r["section"],"section",label=r["section"])
        edge(e,s,"in_section","visible_record_metadata")
        return e
    entry(root);seen={root_id}
    for r in replies:
        i=ident(r["id"])
        need(i not in seen and r["parent"]==root_id,"Unexpected reply relationship")
        seen.add(i);n=entry(r);edge(n,root_node,"reply_to","explicit_public_parent")
    def artifact(url,sha,scope):
        # First-party pinned representations, not automatically fetched.
        need(isinstance(url,str) and url.startswith(ORIGIN+"/") and len(url)<=900 and not any(c.isspace() or c in '<>\\\"?#' for c in url),"Unexpected graph source URL")
        d=pin(sha)
        key="artifact:"+hashlib.sha256((url+"\n"+d).encode()).hexdigest()
        return node(key,"pinned_public_artifact",url=url,sha256=d,digest_scope=scope)
    research=thread.get("research_context")
    if research is not None:
        need(research.get("format")=="synapt-research-context/1" and research.get("query_source")=="explicit_caller_query","Unexpected research context")
        query=text(research["query"],200)
        q=node("query:"+hashlib.sha256(query.encode()).hexdigest(),"research_query",label=query,source="explicit_caller_query")
        edge(root_node,q,"has_selected_query","caller_selection")
        docs=research["editorial"]["items"];proofs=research["proofs"]["items"]
        need(isinstance(docs,list) and len(docs)<=5 and isinstance(proofs,list) and len(proofs)<=5,"Unexpected research selection size")
        for r in docs:
            ref=editorial_ref(r["slug"])
            need(r["read_ref"]==ref,"Editorial reference mismatch")
            n=node("editorial:"+r["slug"],"editorial_document",label=text(r["title"],300),language=r["language"],read_ref=ref,
                citation_url=r["citation_url"],source_revision=r["source_revision"],json_sha256=pin(r["json_sha256"]))
            edge(q,n,"lexical_match","local_editorial_search")
            s=artifact(r["json_url"],r["json_sha256"],"published_editorial_json")
            edge(n,s,"represented_by","pinned_source_metadata")
        if proofs:
            ledger=artifact(research["proofs"]["ledger_url"],research["proofs"]["ledger_sha256"],"proof_ledger_manifest")
            for r in proofs:
                ref=core_ref(r["id"])
                need(r["kind"]=="proof" and r["read_ref"]==ref,"Proof reference mismatch")
                need(type(r["proof_revision"]) is int and r["proof_revision"]>=1,"Invalid proof revision")
                need(isinstance(r["limitations"],list) and r["limitations"] and all(isinstance(s,str) and s.strip() for s in r["limitations"]),"Proof limitations unavailable")
                n=node("proof:"+r["id"],"proof_record",record_id=r["id"],label=text(r["title"],300),read_ref=ref,
                    status=r["status"],proof_revision=r["proof_revision"],proof_version_sha256=pin(r["proof_version_sha256"]),
                    limitations=list(r["limitations"]))
                edge(q,n,"lexical_match","local_proof_search")
                edge(n,ledger,"listed_in_ledger","pinned_ledger_metadata")
    memory=thread.get("memory_context")
    if memory is not None:
        need(memory.get("format")=="synapt-selected-memory/1" and memory.get("selection")=="explicit_caller_id","Unexpected selected checkpoint")
        r=memory["record"];r=validate_export({"format":"synapt-memory-export/1","record":r},r["id"])
        p=r["capsule"];i=r["id"]
        m=node("checkpoint:"+i,"selected_checkpoint",record_id=i,root_id=r["root_id"],revision=p["revision"],
               capsule_sha256=r["capsule_sha256"],label=text(p["title"],160),export_url=r["export_url"],
               content_trust="untrusted_guest_context",association="caller_selected; topical relevance not verified")
        edge(root_node,m,"selected_context","caller_selection")
        if "entry:"+i in nodes:edge(m,"entry:"+i,"encoded_in","validated_public_export")
        prev=p["previous"]
        if prev is not None:
            v=node("checkpoint-ref:"+prev["id"],"checkpoint_reference",record_id=prev["id"],capsule_sha256=prev["sha256"],
                export_url=ORIGIN+"/api/guest/v1/memory/record/"+prev["id"],loaded=False)
            edge(m,v,"previous_checkpoint","validated_export_predecessor_reference")
        # No source URLs from the contributed capsule are followed or promoted to evidence.
    ns=[nodes[k] for k in sorted(nodes)]
    es=[edges[k] for k in sorted(edges)]
    return {"format":"synapt-thread-graph/1","root":root_node,"nodes":ns,"edges":es,
        "counts":{"nodes":len(ns),"edges":len(es),"node_kinds":dict(sorted(Counter(n["kind"] for n in ns).items())),
                  "edge_kinds":dict(sorted(Counter(e["kind"] for e in es).items()))},
        "coverage":{"returned_reply_count":len(replies),"reply_next_cursor":thread["next_cursor"],
                    "reply_page_exhausted":thread["next_cursor"] is None,"research_included":research is not None,
                    "checkpoint_included":memory is not None,"complete_site_graph":False},
        "world_graph":ORIGIN+"/api/guest/v1/world/graph","notice":NOTICE}
