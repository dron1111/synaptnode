"""Read-reference tool contract regression. No remote service or provider calls."""
import copy,hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from read_refs import editorial_ref,guest_ref,thread_ref,core_ref,guest_results,editorial_results,core_results
import knowledge_tools as kt
import synapt_core as sc
import proof_search
import reference_docs
from academy_fixture import build_academy_fixture
from build_proof import build,render
from proof_ledger import ProofLedger
from memory_handoff import canonical,validate_export,build_handoff
from project_specs import project

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
A="a"*32
B="b"*32
C="c"*32
D="d"*32
def exported(ident=C,revision=1):
    p={"format":"synapt-memory/1","project":"general","title":"Исследование / observation","language":"und","summary":"Public fixture","observations":["Fixture observation."],"open_questions":["What remains open?"],"sources":[{"url":"https://synaptnode.com/proof/v2/"}],"proof_ids":[],"revision":revision,"previous":None if revision==1 else {"id":C,"sha256":exported()["record"]["capsule_sha256"]}}
    return {"format":"synapt-memory-export/1","record":{"id":ident,"root_id":ident if revision==1 else C,"published_at":1797091200,"capsule":p,"capsule_sha256":hashlib.sha256(canonical(p)).hexdigest(),"content_trust":"untrusted_guest_context","source_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/entry/"+ident,"export_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/memory/record/"+ident}}
def row(i=A,parent=None):
    return {"id":i,"created":1797091200,"section":"discussion","parent":parent,"title":"Fixture","preview":"Read only","language":"und","format":"synapt-text/1","content_trust":"untrusted_guest_text"}
class Fake:
    def __init__(self):self.tools={}
    def tool(self,annotations):
        def add(f):self.tools[f.__name__]=f;return f
        return add
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        archive=REPO/"core/v1/synaptcore-v1-candidate.zip"
        raw=archive.read_bytes()
        assert hashlib.sha256(raw).hexdigest()=="3c15105bb02d64034e76f939ae835027751ce6b27ddef2e17e4de42f856f4f5f"
        cls.cat=cls.root/"catalog";cls.cat.mkdir()
        with zipfile.ZipFile(archive) as z:
            prefix="public/unified-search/catalog/"
            for n in z.namelist():
                if n.startswith(prefix) and n!=prefix:
                    leaf=n[len(prefix):];assert "/" not in leaf and leaf not in (".","..")
                    (cls.cat/leaf).write_bytes(z.read(n))
        cls.proof=cls.root/"proof"
        render(build(cls.cat/"proof-000.jsonl",cls.cat/"manifest.json"),cls.proof)
        cls.index=proof_search.ProofAwareIndex(cls.cat,cls.proof,ProofLedger(cls.proof).manifest_sha256)
        cls.academy=build_academy_fixture(cls.root/"academy")
        cls.release=cls.root/"editorial";(cls.release/"articles").mkdir(parents=True);(cls.release/"discovery-v1").mkdir()
        article={"format":"synapt-public-article/1","canonical":kt.ORIGIN+"/content/articles/example.json","authentication":"none","registration_required":False,"content_trust":"first-party editorial; descriptive data","title":"MCP example","summary":"A public guide","category":"wiki","language":"en","published":"2026-12-13","publisher":"Operator","paragraphs":["Unicode 中文 and Straße"],"sources":["https://example.org/"],"source_revision":"fixture"}
        raw=json.dumps(article,ensure_ascii=False).encode()
        (cls.release/"articles/example.json").write_bytes(raw)
        (cls.release/"discovery-v1/index.json").write_text(json.dumps({"format":"synapt-discovery-index/1","origin":kt.ORIGIN,"articles":[{"slug":"example","html":kt.ORIGIN+"/knowledge/example/","json":article["canonical"],"markdown":kt.ORIGIN+"/knowledge/example.md","json_sha256":hashlib.sha256(raw).hexdigest()}]}))
    def setUp(self):
        self.calls=[]
        def req(path,method="GET",body=None,params=None):
            self.calls.append((path,method,body,params))
            if path==kt.PUBLIC_ROOT+"/world/search":
                return {"format":"synapt-world-search/1","items":[row(),row(B,A)],"next_cursor":None,"complete":True,"scanned":2}
            if path==kt.PUBLIC_ROOT+"/collections/questions":
                return {"format":"synapt-collection-feed/1","collection":"questions","items":[{**row(),"reply_count":0}],"next_cursor":None}
            if path.startswith(kt.PUBLIC_ROOT+"/projects/"):
                slug=path.rsplit("/",1)[1]
                return {"format":"synapt-project-feed/1","version":"2026-12-13-projects-v1","project":project(slug),"items":[{**row(),"format":"synapt-article/1","project":slug,"review_status":"unreviewed","thread_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/world/thread/"+A}],"next_cursor":None}
            if path==kt.PUBLIC_ROOT+"/review/proposal/"+A:
                p=project("proof-reproducibility")
                return {"format":"synapt-review-proposal/1","proposal":{"id":A,"project":p["slug"],"criteria":p["criteria"],"project_url":p["canonical"],"article_sha256":"a"*64,"published_at":1797091200,"acceptance":"not_evaluated_by_this_view","record_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/entry/"+A,"article_digest_format":"SHA-256 of normalized stored article"},"items":[{"record_id":B,"proposal_id":A,"proposal_sha256":"a"*64,"attribution_sha256":"b"*64,"signature_valid":True,"poster_authenticated":False,"authorship_verified":False,"status":"candidate_unreviewed","claim_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/review/claim/"+B}],"next_cursor":None,"complete":True}
            if path.startswith(kt.PUBLIC_ROOT+"/memory/record/"):
                self.assertEqual((method,body,params),("GET",None,None))
                i=path.rsplit("/",1)[1]
                if i==C:return exported()
                if i==D:return exported(D,2)
                raise ValueError("Public checkpoint unavailable")
            if path.startswith(kt.PUBLIC_ROOT+"/entry/"):
                i=path.rsplit("/",1)[1]
                if i not in (A,B):raise ValueError("Public record unavailable")
                return {**row(i,A if i==B else None),"text":"Fixture text"}
            if path.startswith(kt.PUBLIC_ROOT+"/world/thread/"):
                if path.rsplit("/",1)[1] not in (A,B):raise ValueError("Public record unavailable")
                return {"format":"synapt-world-thread/1","root":row(),"replies":[row(B,A)],"next_cursor":None}
            raise AssertionError("Unexpected route")
        class EmptyReferences:
            def __init__(self,release):super().__init__(release)
        self.server=Fake()
        with patch.object(reference_docs,"ReferenceEditorialMixin",EmptyReferences),patch.object(kt,"PublicGuest",lambda:kt_public(req)),patch.object(proof_search,"ProofAwareIndex",lambda *a,**k:self.index):
            kt.register_knowledge_tools(self.server,{"readOnlyHint":True,"destructiveHint":False},self.release,academy_root=self.academy)
    def call(self,n,**kw):return self.server.tools[n](**kw)
    def follow(self,ref):
        self.assertTrue(ref["read_only"])
        return self.call(ref["tool"],**ref["arguments"])
    def test_tool_names_preserved(self):
        self.assertEqual(set(self.server.tools),{"search_editorial_knowledge","get_editorial_article","search_public_records","get_public_record","get_public_thread","list_public_questions","search_synapt","get_synapt_record"})
    def test_editorial_search_to_read(self):
        v=self.call("search_editorial_knowledge",query="MCP")
        item=next(r for r in v["items"] if r["slug"]=="example")
        self.assertEqual(item["slug"],"example")
        a=self.follow(item["read_ref"]);self.assertEqual(a["json_sha256"],item["json_sha256"])
    def test_guest_root_and_reply_to_read(self):
        for r in self.call("search_public_records",query="fixture")["items"]:
            self.assertEqual(self.follow(r["read_ref"])["id"],r["id"])
            self.assertEqual(self.follow(r["thread_ref"])["root"]["id"],A)
    def test_thread_next_references(self):
        t=self.call("get_public_thread",record_id=B)
        self.assertEqual(self.follow(t["root"]["read_ref"])["id"],A)
        self.assertEqual(self.follow(t["replies"][0]["read_ref"])["id"],B)
    def test_questions_to_read(self):
        r=self.call("list_public_questions")["items"][0]
        self.assertEqual(r["reply_count"],0);self.assertEqual(self.follow(r["read_ref"])["id"],A)
    def test_core_all_kinds(self):
        for kind,n in (("venue",104),("service",1000),("knowledge",25),("directory",9),("proof",5),("archive",23)):
            v=self.call("search_synapt",kind=kind,limit=20)
            self.assertEqual(v["matches"],n)
            for item in v["items"]:
                d=self.follow(item["read_ref"]);self.assertEqual(d["record"]["id"],item["id"])
                if kind=="proof":self.assertEqual(d["record"]["proof_revision"],item["proof_revision"])
    def test_archived_link_not_restored(self):
        for r in self.call("search_synapt",kind="archive")["items"]:self.assertIsNone(self.follow(r["read_ref"])["record"]["url"])
    def test_invalid_identifiers_do_not_call_guest(self):
        before=len(self.calls)
        for i in ("title","https://synaptnode.com/api/guest/v1/entry/"+A,"../x","A"*32,"x"*33):
            for name in ("get_public_record","get_public_thread"):
                with self.assertRaises(ValueError):self.call(name,record_id=i)
        self.assertEqual(len(self.calls),before)
    def test_hidden_or_missing_is_not_bypassed(self):
        with self.assertRaises(ValueError):self.follow(guest_ref("c"*32))
        with self.assertRaises(ValueError):self.follow(thread_ref("c"*32))
    def test_invalid_slug_and_core_id(self):
        for s in ("MCP example","https://synaptnode.com/knowledge/example/","../example","unknown"):
            with self.assertRaises(ValueError):self.call("get_editorial_article",slug=s)
        for s in ("example","https://example.org/","proof-"+"0"*24):
            with self.assertRaises(ValueError):self.call("get_synapt_record",record_id=s)
    def test_old_fields_unchanged(self):
        for v,f in (({"items":[{"slug":"example","title":"a"}]},editorial_results),({"items":[row()]},guest_results),({"items":[{"id":"proof-"+"a"*24,"url":None}]},core_results)):
            old=copy.deepcopy(v);new=f(v)
            for r,o in zip(new["items"],old["items"]):
                self.assertEqual({k:r[k] for k in o},o)
    def test_inert_reference_scope(self):
        for ref in (editorial_ref("example"),guest_ref(A),thread_ref(B),core_ref("service-"+"a"*24)):
            self.assertEqual(set(ref),{"tool","arguments","read_only"})
            self.assertEqual(len(ref["arguments"]),1)
    def test_malformed_reference_source(self):
        for fn in (editorial_ref,guest_ref,thread_ref,core_ref):
            for x in (None,[],{},True,"https://example.org/","../path"):
                with self.assertRaises(ValueError):fn(x)
    def test_empty_results(self):
        for fn in (editorial_results,guest_results,core_results):
            self.assertEqual(fn({"items":[]})["items"],[])
    def test_research_default_unchanged(self):
        old=self.call("get_public_thread",record_id=B)
        explicit=self.call("get_public_thread",record_id=B,research_query=None)
        self.assertEqual(old,explicit)
        self.assertNotIn("research_context",old)
    def test_research_search_and_read(self):
        t=self.call("get_public_thread",record_id=B,research_query="citation")
        c=t["research_context"]
        self.assertEqual(c["format"],"synapt-research-context/1")
        self.assertEqual(c["query_source"],"explicit_caller_query")
        self.assertTrue(c["editorial"]["items"])
        self.assertTrue(c["proofs"]["items"])
        for r in c["editorial"]["items"]:
            self.assertEqual(self.follow(r["read_ref"])["json_sha256"],r["json_sha256"])
        for r in c["proofs"]["items"]:
            d=self.follow(r["read_ref"])
            self.assertEqual(d["record"]["proof"]["limitations"],r["limitations"])
            self.assertEqual(d["record"]["proof_revision"],r["proof_revision"])
            self.assertEqual(d["record"]["proof_version_sha256"],r["proof_version_sha256"])
        self.assertEqual(c["proofs"]["ledger_sha256"],self.index.ledger.manifest_sha256)
    def test_research_language_and_limit(self):
        c=self.call("get_public_thread",record_id=A,research_query="метаданные")["research_context"]
        self.assertTrue(any(r["slug"]=="academy-ru-discovery" for r in c["editorial"]["items"]))
        for group in ("editorial","proofs"):
            self.assertLessEqual(len(c[group]["items"]),5)
        v=self.call("get_public_thread",record_id=A,research_query="academy")["research_context"]
        self.assertEqual(v["editorial"]["matches"],16)
        self.assertEqual(len(v["editorial"]["items"]),5)
        self.assertTrue(v["coverage"]["editorial_truncated"])
    def test_research_empty_no_fallback(self):
        c=self.call("get_public_thread",record_id=B,research_query="absent-unique-research-fixture")["research_context"]
        self.assertEqual(c["editorial"]["items"],[])
        self.assertEqual(c["proofs"]["items"],[])
        self.assertTrue(c["coverage"]["no_matches"])
        self.assertFalse(c["coverage"]["editorial_truncated"])
        self.assertFalse(c["coverage"]["proofs_truncated"])
    def test_research_invalid_before_guest_request(self):
        n=len(self.calls)
        for q in (""," ","x"*201," ".join(str(i) for i in range(13)),True,[],{}):
            with self.assertRaises((ValueError,TypeError)):
                self.call("get_public_thread",record_id=A,research_query=q)
        self.assertEqual(len(self.calls),n)
    def test_research_missing_thread_not_bypassed(self):
        with self.assertRaises(ValueError):
            self.call("get_public_thread",record_id="c"*32,research_query="MCP")
    def test_research_no_guest_text_query_or_extra_request(self):
        n=len(self.calls)
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            t=self.call("get_public_thread",record_id=B,research_query="citation")
        self.assertEqual(len(self.calls),n+1)
        self.assertEqual(self.calls[-1][0],kt.PUBLIC_ROOT+"/world/thread/"+B)
        self.assertEqual(t["research_context"]["query"],"citation")
        self.assertNotIn("Fixture text",json.dumps(t["research_context"]))
    def test_research_pagination_and_old_fields(self):
        cursor="1797091200-"+B
        old=self.call("get_public_thread",record_id=B,before=cursor)
        v=self.call("get_public_thread",record_id=B,before=cursor,research_query="citation")
        self.assertEqual(self.calls[-1][-1],{"before":cursor})
        self.assertEqual({k:v[k] for k in old},old)
    def test_research_deterministic_and_snapshot_unchanged(self):
        old=copy.deepcopy(self.index.records)
        a=self.call("get_public_thread",record_id=A,research_query="citation")["research_context"]
        b=self.call("get_public_thread",record_id=B,research_query="citation")["research_context"]
        self.assertEqual(a,b);self.assertEqual(self.index.records,old)
    def test_research_from_question_reference(self):
        q=self.call("list_public_questions")["items"][0]
        self.assertEqual(q["thread_ref"]["tool"],"get_public_thread")
        t=self.call("get_public_thread",**q["thread_ref"]["arguments"],research_query="citation")
        self.assertEqual(t["root"]["id"],q["id"])
        self.assertIn("research_context",t)
    def test_memory_default_unchanged(self):
        old=self.call("get_public_thread",record_id=B)
        self.assertNotIn("memory_context",old);self.assertNotIn("memory_handoff",old)
        self.assertEqual(old,self.call("get_public_thread",record_id=B,checkpoint_id=None,checkpoint_sha256=None))
    def test_research_handoff_is_not_publication(self):
        t=self.call("get_public_thread",record_id=B,research_query="citation")
        h=t["memory_handoff"]
        self.assertEqual(h["status"],"unpublished_source_selection")
        self.assertEqual(h["source_candidates"][0],{"url":kt.ORIGIN+kt.PUBLIC_ROOT+"/entry/"+A})
        self.assertIsNone(h["revision_guidance"])
        self.assertIn("observations",h["required_user_fields"])
        self.assertFalse({"capsule","observations","article","submission_body"}&set(h))
        self.assertTrue(h["proof_id_candidates"])
        self.assertLessEqual(len(h["source_candidates"]),8)
    def test_exact_checkpoint_and_pin(self):
        r=exported()["record"]
        t=self.call("get_public_thread",record_id=B,checkpoint_id=C,checkpoint_sha256=r["capsule_sha256"])
        self.assertEqual(t["memory_context"]["record"],r)
        self.assertFalse(t["memory_context"]["same_thread_root"])
        h=t["memory_handoff"];self.assertEqual(h["revision_guidance"]["next_revision"],2)
        self.assertEqual(h["revision_guidance"]["previous"],{"id":C,"sha256":r["capsule_sha256"]})
        self.assertIn({"url":r["export_url"]},h["source_candidates"])
        self.assertNotIn({"url":r["export_url"],"sha256":r["capsule_sha256"]},h["source_candidates"])
    def test_selected_revision_combined_research(self):
        t=self.call("get_public_thread",record_id=B,checkpoint_id=D,research_query="citation")
        h=t["memory_handoff"];self.assertEqual(h["revision_guidance"]["root_id"],C)
        self.assertEqual(h["revision_guidance"]["next_revision"],3)
        self.assertEqual(h["revision_guidance"]["previous"]["id"],D)
        self.assertLessEqual(len(h["source_candidates"]),8)
        self.assertIn("research_context",t)
    def test_no_latest_selection_or_exceeded_depth(self):
        r=exported(D,2)["record"]
        r["capsule"]["revision"]=8;r["capsule_sha256"]=hashlib.sha256(canonical(r["capsule"])).hexdigest()
        h=build_handoff(A,memory=r)
        self.assertIsNone(h["revision_guidance"]["next_revision"])
        self.assertEqual(h["revision_guidance"]["previous"]["id"],D)
    def test_invalid_selection_before_io(self):
        n=len(self.calls)
        for kwargs in ({"checkpoint_sha256":"a"*64},{"checkpoint_id":"https://example.org/"},{"checkpoint_id":C,"checkpoint_sha256":"invalid"},{"checkpoint_id":True}):
            with self.assertRaises(ValueError):self.call("get_public_thread",record_id=A,**kwargs)
        self.assertEqual(len(self.calls),n)
    def test_hidden_checkpoint_and_thread_fail_closed(self):
        with self.assertRaises(ValueError):self.call("get_public_thread",record_id=A,checkpoint_id="e"*32)
        n=len(self.calls)
        with self.assertRaises(ValueError):self.call("get_public_thread",record_id="e"*32,checkpoint_id=C)
        self.assertEqual(len(self.calls),n+1)
    def test_wrong_digest_and_export_rejected(self):
        with self.assertRaises(ValueError):self.call("get_public_thread",record_id=A,checkpoint_id=C,checkpoint_sha256="0"*64)
        for field,value in (("id",D),("content_trust","private"),("export_url","https://example.org/"),("capsule_sha256","0"*64)):
            e=exported();e["record"][field]=value
            with self.assertRaises(ValueError):validate_export(e,C)
        e=exported();e["record"]["capsule"]["summary"]="Changed bytes"
        with self.assertRaises(ValueError):validate_export(e,C)
    def test_checkpoint_route_allowlist(self):
        for path,method,body,params in ((kt.PUBLIC_ROOT+"/memory/record/"+C,"POST",{},None),(kt.PUBLIC_ROOT+"/memory/record/"+C,"GET",None,{"private":"x"}),(kt.PUBLIC_ROOT+"/memory/record/"+C,"GET",{},None),(kt.PUBLIC_ROOT+"/memory/history/"+C,"GET",None,None),(kt.PUBLIC_ROOT+"/memory/record/../","GET",None,None)):
            with self.assertRaises(ValueError):kt.public_request(path,method,body,params)
    def test_explicit_memory_does_not_trigger_extra_fetch(self):
        n=len(self.calls)
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            t=self.call("get_public_thread",record_id=A,checkpoint_id=D,research_query="citation")
        self.assertEqual(len(self.calls),n+2)
        self.assertEqual(self.calls[-1][0],kt.PUBLIC_ROOT+"/memory/record/"+D)
        self.assertEqual(t["research_context"]["query"],"citation")
    def test_questions_topic_default_unchanged(self):
        old=self.call("list_public_questions")
        self.assertNotIn("topic_context",old)
        self.assertEqual(old,self.call("list_public_questions",topic_query=None))
    def test_questions_topic_separate_groups(self):
        t=self.call("list_public_questions",topic_query="fixture")
        c=t["topic_context"]
        self.assertEqual(c["question_page"]["matching_question_ids"],[A])
        self.assertEqual(c["question_page"]["scanned"],1)
        self.assertEqual([r["id"] for r in c["related_public_records"]["items"]],[A,B])
        self.assertEqual(t["items"][0]["answer_state"],"unanswered")
        self.assertNotIn("answer_state",c["related_public_records"]["items"][1])
        self.assertEqual(c["continuation"]["question_tag"],"synapt:question")
        self.assertEqual(self.follow(c["related_public_records"]["items"][1]["thread_ref"])["root"]["id"],A)
    def test_questions_topic_research(self):
        t=self.call("list_public_questions",topic_query="citation")
        c=t["topic_context"]
        self.assertEqual(c["question_page"]["matching_question_ids"],[])
        self.assertTrue(c["research_context"]["proofs"]["items"])
        self.assertTrue(c["research_context"]["editorial"]["items"])
        self.assertEqual(t["items"],self.call("list_public_questions")["items"])
    def test_questions_topic_independent_cursors(self):
        first="1797091200-"+A;other="1797091200-"+B
        self.call("list_public_questions",unanswered_only=False,before=first,topic_query="fixture",related_before=other)
        self.assertEqual(self.calls[-2],(kt.PUBLIC_ROOT+"/collections/questions","GET",None,{"before":first}))
        self.assertEqual(self.calls[-1],(kt.PUBLIC_ROOT+"/world/search","POST",{"query":"fixture","limit":8,"before":other},None))
    def test_questions_topic_invalid_before_io(self):
        n=len(self.calls)
        for kwargs in ({"topic_query":""},{"topic_query":True},{"topic_query":"x"*201},{"related_before":"1797091200-"+B},{"topic_query":"test","related_before":"bad"}):
            with self.assertRaises((ValueError,TypeError)):self.call("list_public_questions",**kwargs)
        self.assertEqual(len(self.calls),n)
    def test_questions_topic_no_additional_external_fetch(self):
        n=len(self.calls)
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            t=self.call("list_public_questions",topic_query="fixture")
        self.assertEqual(len(self.calls),n+2)
        self.assertEqual(t["topic_context"]["query_source"],"explicit_caller_query")
    def test_questions_topic_empty_page_and_cursor(self):
        from question_context import build_question_context
        page={"items":[],"next_cursor":"1797091200-"+B,"unanswered_only":True}
        class Guest:
            def search(self,*a,**k):
                return {"format":"synapt-mcp-public-search/1","items":[],"next_cursor":None,"complete":True,"scanned":0}
        class Editorial:
            def search(self,*a,**k):return {"matches":0,"items":[],"catalog_url":"https://synaptnode.com/discovery/index.json"}
        c=build_question_context("absent-unique-fixture",page,Guest(),Editorial(),self.index)
        self.assertEqual(c["question_page"]["matching_question_ids"],[])
        self.assertFalse(c["question_page"]["page_exhausted"])
        self.assertTrue(c["research_context"]["coverage"]["no_matches"])
    def test_graph_opt_in_preserves_original(self):
        old=self.call("get_public_thread",record_id=B)
        new=self.call("get_public_thread",record_id=B,include_graph=True)
        self.assertNotIn("graph",old)
        self.assertEqual({k:v for k,v in new.items() if k!="graph"},old)
        self.assertEqual(new["graph"]["format"],"synapt-thread-graph/1")
        self.assertEqual(new["graph"]["root"],"entry:"+A)
    def test_graph_explicit_reply_and_section_edges(self):
        g=self.call("get_public_thread",record_id=A,include_graph=True)["graph"]
        self.assertEqual(g["counts"]["nodes"],3)
        self.assertEqual(g["counts"]["edges"],3)
        self.assertIn({"from":"entry:"+B,"to":"entry:"+A,"kind":"reply_to","basis":"explicit_public_parent"},g["edges"])
        self.assertEqual(g["counts"]["edge_kinds"],{"in_section":2,"reply_to":1})
        self.assertFalse(any(n["kind"] in ("person","agent","identity") for n in g["nodes"]))
    def test_graph_research_edges_are_not_citations(self):
        t=self.call("get_public_thread",record_id=A,research_query="citation",include_graph=True)
        g=t["graph"];c=t["research_context"]
        self.assertEqual(g["counts"]["edge_kinds"]["lexical_match"],len(c["editorial"]["items"])+len(c["proofs"]["items"]))
        self.assertEqual(g["counts"]["edge_kinds"]["has_selected_query"],1)
        self.assertFalse({"supports","verifies","cites","authored_by"}&set(g["counts"]["edge_kinds"]))
        for n in g["nodes"]:
            if n["kind"]=="proof_record":
                d=self.follow(n["read_ref"])["record"]
                self.assertEqual(d["proof"]["limitations"],n["limitations"])
                self.assertEqual(d["proof_version_sha256"],n["proof_version_sha256"])
    def test_graph_selected_checkpoint_and_predecessor(self):
        t=self.call("get_public_thread",record_id=A,checkpoint_id=D,research_query="citation",include_graph=True)
        g=t["graph"];nodes={n["id"]:n for n in g["nodes"]}
        m=nodes["checkpoint:"+D]
        self.assertEqual(m["capsule_sha256"],t["memory_context"]["record"]["capsule_sha256"])
        self.assertEqual(m["revision"],2)
        self.assertIn({"from":"entry:"+A,"to":"checkpoint:"+D,"kind":"selected_context","basis":"caller_selection"},g["edges"])
        self.assertFalse(nodes["checkpoint-ref:"+C]["loaded"])
        self.assertIn({"from":"checkpoint:"+D,"to":"checkpoint-ref:"+C,"kind":"previous_checkpoint","basis":"validated_export_predecessor_reference"},g["edges"])
    def test_graph_no_extra_io(self):
        n=len(self.calls)
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            self.call("get_public_thread",record_id=A,checkpoint_id=D,research_query="citation",include_graph=True)
        self.assertEqual(len(self.calls),n+2)
    def test_graph_deterministic_and_all_endpoints_present(self):
        a=self.call("get_public_thread",record_id=A,research_query="citation",include_graph=True)["graph"]
        b=self.call("get_public_thread",record_id=B,research_query="citation",include_graph=True)["graph"]
        self.assertEqual(a,b);ids={n["id"] for n in a["nodes"]}
        self.assertEqual(len(ids),len(a["nodes"]))
        self.assertTrue(all(e["from"] in ids and e["to"] in ids for e in a["edges"]))
        self.assertEqual(len({(e["from"],e["to"],e["kind"]) for e in a["edges"]}),len(a["edges"]))
    def test_graph_invalid_before_io_and_hidden_thread(self):
        n=len(self.calls)
        for v in (1,"yes",None,[],{}):
            with self.assertRaises(ValueError):self.call("get_public_thread",record_id=A,include_graph=v)
        self.assertEqual(len(self.calls),n)
        with self.assertRaises(ValueError):self.call("get_public_thread",record_id="e"*32,include_graph=True)
    def test_graph_page_scope_and_empty_research(self):
        from graph_context import build_thread_graph
        t=self.call("get_public_thread",record_id=A,research_query="absent-unique-fixture")
        t["next_cursor"]="1797091200-"+B
        g=build_thread_graph(t)
        self.assertFalse(g["coverage"]["reply_page_exhausted"])
        self.assertFalse(g["coverage"]["complete_site_graph"])
        self.assertEqual(g["coverage"]["reply_next_cursor"],t["next_cursor"])
        self.assertNotIn("lexical_match",g["counts"]["edge_kinds"])
    def test_graph_shared_artifact_is_deduplicated(self):
        t=self.call("get_public_thread",record_id=A,research_query="academy",include_graph=True)
        g=t["graph"];docs=t["research_context"]["editorial"]["items"]
        pins={(r["json_url"],r["json_sha256"]) for r in docs}
        artifacts=[n for n in g["nodes"] if n["kind"]=="pinned_public_artifact" and n["digest_scope"]=="published_editorial_json"]
        self.assertEqual({(n["url"],n["sha256"]) for n in artifacts},pins)
        self.assertEqual(len(artifacts),len(pins))
    def test_graph_rejects_bad_relationship(self):
        from graph_context import build_thread_graph
        t=self.call("get_public_thread",record_id=A)
        t["replies"][0]["parent"]=C
        with self.assertRaises(ValueError):build_thread_graph(t)
    def test_collaboration_default_unchanged(self):
        old=self.call("list_public_questions")
        self.assertNotIn("collaboration_context",old)
        self.assertEqual(old,self.call("list_public_questions",project_slug=None))
    def test_collaboration_all_projects(self):
        for slug in ("atlas-quality","proof-reproducibility","multilingual-knowledge"):
            c=self.call("list_public_questions",project_slug=slug)["collaboration_context"]
            self.assertEqual(c["project"]["criteria"],project(slug)["criteria"])
            self.assertEqual(c["project"]["accepted_proof_ids"],[])
            self.assertEqual(c["proposals"]["items"][0]["review_status"],"unreviewed")
            self.assertEqual(c["proposals"]["items"][0]["read_ref"]["arguments"],{"record_id":A})
            self.assertTrue(all(x["assessment"]=="not_evaluated" for x in c["workflow"]["criteria"]))
            self.assertIsNone(c["selected_proposal"])
    def test_collaboration_explicit_review(self):
        c=self.call("list_public_questions",project_slug="proof-reproducibility",proposal_id=A)["collaboration_context"]
        r=c["selected_proposal"]
        self.assertEqual(r["article_sha256"],"a"*64)
        self.assertEqual(r["acceptance"],"not_evaluated_by_this_view")
        self.assertEqual(r["attribution_candidates"]["items"][0]["status"],"candidate_unreviewed")
        self.assertFalse(r["attribution_candidates"]["items"][0]["authorship_verified"])
    def test_collaboration_cross_project_review_rejected(self):
        with self.assertRaises(ValueError):self.call("list_public_questions",project_slug="atlas-quality",proposal_id=A)
    def test_collaboration_invalid_before_io(self):
        n=len(self.calls)
        for kwargs in ({"project_slug":"https://example.org/"},{"project_slug":"../x"},{"project_slug":True},{"project_before":"1797091200-"+A},{"proposal_id":A},{"project_slug":"atlas-quality","project_before":"bad"},{"project_slug":"atlas-quality","proposal_id":"bad"}):
            with self.assertRaises(ValueError):self.call("list_public_questions",**kwargs)
        self.assertEqual(len(self.calls),n)
    def test_collaboration_independent_cursors(self):
        a="1797091200-"+A;b="1797091200-"+B;c="1797091200-"+C
        self.call("list_public_questions",before=a,topic_query="citation",related_before=b,project_slug="atlas-quality",project_before=c)
        self.assertEqual(self.calls[-3][3],{"unanswered":"1","before":a})
        self.assertEqual(self.calls[-2][2]["before"],b)
        self.assertEqual(self.calls[-1],(kt.PUBLIC_ROOT+"/projects/atlas-quality","GET",None,{"before":c}))
    def test_collaboration_route_allowlist(self):
        for path,method,body,params in ((kt.PUBLIC_ROOT+"/projects/atlas-quality","POST",{},None),(kt.PUBLIC_ROOT+"/projects/unknown","GET",None,None),(kt.PUBLIC_ROOT+"/review/proposal/"+A,"GET",None,{"other":"x"}),(kt.PUBLIC_ROOT+"/review/proposal/"+A,"POST",{},None),(kt.PUBLIC_ROOT+"/projects/atlas-quality","GET",{},None)):
            with self.assertRaises(ValueError):kt.public_request(path,method,body,params)
    def test_collaboration_no_automatic_extra_reads(self):
        n=len(self.calls)
        with patch("socket.create_connection",side_effect=AssertionError("network disabled")),patch("httpx.Client",side_effect=AssertionError("network disabled")):
            c=self.call("list_public_questions",project_slug="proof-reproducibility",topic_query="citation")["collaboration_context"]
        self.assertEqual(len(self.calls),n+3)
        self.assertIsNone(c["selected_proposal"])
    def test_collaboration_reject_malformed_proposal(self):
        from collaboration_context import build_project_context
        p=project("atlas-quality")
        row0={**row(B,A),"format":"synapt-article/1","project":p["slug"],"review_status":"unreviewed","thread_url":kt.ORIGIN+kt.PUBLIC_ROOT+"/world/thread/"+B}
        v={"format":"synapt-project-feed/1","version":"2026-12-13-projects-v1","project":p,"items":[row0],"next_cursor":None}
        with self.assertRaises(ValueError):build_project_context(p["slug"],v,kt.public_preview,kt.checked_cursor)
kt_public=kt.PublicGuest
if __name__=="__main__":unittest.main(verbosity=2)
