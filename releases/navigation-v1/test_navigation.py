"""Offline acceptance of resource directory, language alternates and route patch."""
import json,re,unittest,xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from build_navigation import build,config,augment_home,augment_sitemap,sha,O,NS,ITEMS

class Page(HTMLParser):
    def __init__(self,b):
        super().__init__();self.links=[];self.meta=[];self.anchors=[];self.feed(b.decode())
    def handle_starttag(self,t,a):
        d=dict(a)
        if t=="link":self.links.append(d)
        if t=="meta":self.meta.append(d)
        if t=="a" and "href" in d:self.anchors.append(d["href"])

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.payload,cls.routes,cls.manifest=build()
    def test_exact_counts(self):
        self.assertEqual((self.payload,self.routes,self.manifest),build())
        self.assertEqual(len(self.payload),45);self.assertEqual(len(self.routes["static"]),45)
        self.assertEqual(len(self.routes["sitemap_additions"]),22);self.assertEqual(len(self.routes["redirects"]),12)
        self.assertNotIn("/memory/",self.routes["static"])
        for n,b in self.payload.items():self.assertEqual(self.manifest["files"][n]["sha256"],sha(b))
    def test_canonical_and_indexability(self):
        for path,r in self.routes["static"].items():
            if not r["indexable"]:continue
            p=Page(self.payload[r["file"]])
            self.assertEqual([x.get("href") for x in p.links if x.get("rel")=="canonical"],[O+path],path)
            self.assertEqual([x.get("content") for x in p.meta if x.get("name")=="robots"],["index, follow"],path)
            self.assertEqual(len([x for x in p.meta if x.get("name")=="description" and x.get("content")]),1)
            for x in p.links:
                if x.get("type")=="application/json":
                    self.assertIn(urlsplit(x["href"]).path,self.routes["static"])
    def test_language_reciprocity(self):
        pages={O+p:Page(self.payload[v["file"]]) for p,v in self.routes["static"].items() if v["indexable"]}
        pairs=0
        for url,p in pages.items():
            alts={x["hreflang"]:x["href"] for x in p.links if "hreflang" in x}
            for lang,dest in alts.items():
                self.assertIn(dest,pages)
                back={x["href"] for x in pages[dest].links if "hreflang" in x}
                self.assertIn(url,back,(url,dest))
                pairs+=1
        self.assertEqual(pairs,41)
    def test_resource_links(self):
        d=json.loads(self.payload["public/resources/index.json"])
        items=[x for g in d["groups"] for x in g["items"]]
        self.assertEqual(len(items),13)
        self.assertEqual(len({x["url"] for x in items}),13)
        self.assertFalse(d["registration_required"])
        h=Page(self.payload["public/resources/index.html"])
        self.assertTrue(all(x["url"] in h.anchors for x in items))
        for path,r in self.routes["static"].items():
            if r["indexable"] and path!="/resources/":
                self.assertIn("/resources/",Page(self.payload[r["file"]]).anchors)
    def test_route_config(self):
        c,l=config(self.routes)
        self.assertNotIn(b"location = /memory/ {",c);self.assertNotIn(b"proxy_pass",c)
        self.assertEqual(c.count(b'X-Robots-Tag "index, follow"'),22)
        self.assertEqual(c.count(b'X-Robots-Tag "noindex, follow"'),23)
        self.assertIn(b"location = /academy/index.html { return 308 https://synaptnode.com/academy/; }",c)
        self.assertIn(b"~^/api/guest/v1/memory/(record|history)/ world_thread;",l)
        self.assertEqual(len(re.findall(rb"location = ([^ ]+)",c)),len(set(re.findall(rb"location = ([^ ]+)",c))))
    def test_home_and_sitemap(self):
        old={"origin":O,"interface":"application/json","guest_access":{"registration_required":False},"public_knowledge_world":{"sections":{"memory":O+"/memory/"}}}
        x=json.loads(augment_home(json.dumps(old).encode()))
        self.assertEqual({k:v for k,v in x.items() if k!="resource_directory"},old)
        self.assertEqual(x["resource_directory"]["index"],O+"/resources/index.json")
        r=ET.Element("{"+NS+"}urlset")
        urls=[O+"/fixture-"+str(i)+"/" for i in range(101)]
        for p in urls:ET.SubElement(ET.SubElement(r,"{"+NS+"}url"),"{"+NS+"}loc").text=p
        v=ET.fromstring(augment_sitemap(ET.tostring(r),self.routes))
        locs=[n.find("{"+NS+"}loc").text for n in v.findall("{"+NS+"}url")]
        self.assertEqual(locs[:101],urls);self.assertEqual(len(locs),123);self.assertEqual(len(set(locs)),123)
        with self.assertRaises(ValueError):augment_sitemap(ET.tostring(v),self.routes)
    def test_static_contracts_unchanged(self):
        from build_man_beta import prepare
        beta,_,_=prepare()
        for name,b in beta.items():
            if name.startswith("public/") and not name.endswith(".html"):self.assertEqual(self.payload[name],b)

if __name__=="__main__":unittest.main(verbosity=2)
