import unittest
from navigation import navigate,ORIGIN,GROUPS

class NavigationTests(unittest.TestCase):
    def fixture(self,live=False):
        paths={p:ident for ident,_,_,entries,_,_,_ in GROUPS for p in entries}
        paths["/knowledge/openapi-contracts/"]="knowledge"
        pages=[{"path":p,"url":ORIGIN+p,"data_format":"original",**({"capability_id":ident} if live else {})}
               for p,ident in sorted(paths.items())]
        caps={"groups":[{"id":ident,"entry_pages":[ORIGIN+p for p in entries],"mcp_tools":list(tools)}
                         for ident,_,_,entries,_,tools,_ in GROUPS]} if live else None
        return {"pages":pages,"capability_directory":caps}
    def test_bilingual_routes(self):
        for query,want in (("найти инструменты","search"),("research tasks","collaboration"),
                           ("исследовательские задания","collaboration"),("статистика трафика","research_data"),
                           ("проверка доказательств","evidence"),("public memory","memory"),
                           ("МНЕ НУЖНЫ УРОКИ","academy"),("опубликовать статью","publication")):
            with self.subTest(query=query):self.assertEqual(navigate(self.fixture(),query)["matches"][0]["id"],want)
    def test_all_capability_ids(self):
        for ident,*_ in GROUPS:
            with self.subTest(ident=ident):self.assertEqual(navigate(self.fixture(),ident)["matches"][0]["id"],ident)
    def test_live_and_fallback_are_distinguished(self):
        self.assertEqual(navigate(self.fixture(),"research tasks")["source"],"client_navigation_hints")
        self.assertEqual(navigate(self.fixture(True),"research tasks")["source"],"server_capability_directory")
    def test_exact_article_path_and_url(self):
        for q in ("/knowledge/openapi-contracts/",ORIGIN+"/knowledge/openapi-contracts/"):
            row=navigate(self.fixture(True),q)["matches"][0]
            self.assertEqual(row["kind"],"exact_page")
            self.assertEqual(row["capability_id"],"knowledge")
    def test_unknown_query_no_guess(self):
        for q in ("zzzz-unrecognized","https://unrelated.invalid/"):
            r=navigate(self.fixture(),q)
            self.assertEqual(r["status"],"no_match")
            self.assertEqual(r["matches"],[])
    def test_missing_page_not_advertised(self):
        f={"pages":[{"path":"/","url":ORIGIN+"/"}],"capability_directory":None}
        self.assertEqual(navigate(f,"research tasks")["status"],"no_match")
    def test_live_page_membership_and_tool_allowlist(self):
        f=self.fixture(True)
        g=next(g for g in f["capability_directory"]["groups"] if g["id"]=="search")
        g["entry_pages"]+=["https://unrelated.invalid/","https://synaptnode.com/publish/"]
        g["mcp_tools"]=["search_synapt","write_record"]
        row=navigate(f,"find tools")["matches"][0]
        self.assertEqual(row["mcp_tool_references"],["search_synapt"])
        self.assertNotIn("https://unrelated.invalid/",row["entry_pages"])
        self.assertNotIn(ORIGIN+"/publish/",row["entry_pages"])
    def test_publication_is_not_executed(self):
        r=navigate(self.fixture(),"publish")
        self.assertFalse(r["automatic_execution"])
        self.assertEqual(r["writes_performed"],0)
        self.assertIn("explicitly authorized",r["matches"][0]["notice"])
    def test_ambiguous_intent_and_bounds(self):
        r=navigate(self.fixture(),"research tasks and evidence",limit=2)
        self.assertEqual({x["id"] for x in r["matches"]},{"collaboration","evidence"})
        for q,limit in (("",3),("a"*201,3),("a",0),("a",True)):
            with self.assertRaises(ValueError):navigate(self.fixture(),q,limit)
