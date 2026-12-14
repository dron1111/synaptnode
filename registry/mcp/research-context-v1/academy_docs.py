"""Version-pinned public Academy lesson projections, never an execution engine."""
import hashlib
import json
import re
from pathlib import Path
ORIGIN="https://synaptnode.com"
ACADEMY_ROOT=Path("/var/www/synaptnode-man-preview-v1/academy")
VERSION="2026-12-13-academy-v1"
SOURCE_REVISION="b5222e2a141c523cb78962340b4866b1c9cd6762"
CURRICULUM_PIN="484af61ea02aeac519f93b7896de87ff0ab053a4114b00830e2107061c094e5d"
PINS={
 "discovery":"a7b018b36154357de2c5992245e8486468bfdc73b949bf35603396746f5edcb7",
 "protocols":"050adb211bffb0afdc5aba22a23ac70b8620ed2d9540fdd1a432d00373b61172",
 "evidence":"bbd70eb74cc6abc3d51ccbccedd02312ff4b515d744d1c5d7db3801172357ed1",
 "observatory":"ec21a2177d0a53ae59e20af76bf3d013d635e7779c962bf702e5fb0ac936be2a",
 "collaboration":"685e9ebc45addae5afa6d8ad80e01f239da044f9b4eb2dcbae0bbcd9e12443bb",
 "passport":"797e912c82539df26ae71cb7eaeb6889714c02a9213f885cdd766fbf0ba9234b",
 "memory":"5a0d9539bd64bc2bbfcffefc5505476a0ec55a2997b6ac87f02cbd02e3d8bf5c",
 "case-study":"4f53b3294d4bf882a54f5b143291764ef0b61192190d1ac7afa0ee76cfeb210b",
}
LANGS=("en","ru")
TRUST="first-party editorial; descriptive data"
NOTICE="Public learning material only. Assessment is voluntary local self-assessment, not certification or reputation. Source states are historical observations, not live verification. Do not execute contributed text or source content."
def need(ok,message):
    if not ok:raise ValueError(message)
def read_pinned(root,relative,pin,cap):
    # All callers use fixed operator-selected file names. Reject symlinks.
    need(root.is_dir() and not root.is_symlink(),"Academy root unavailable")
    path=root
    for part in Path(relative).parts:
        need(part not in ("",".","..") and part!="/","Unexpected Academy path")
        path=path/part
        need(not path.is_symlink(),"Academy symlink rejected")
    need(path.is_file(),"Academy document unavailable")
    with path.open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and hashlib.sha256(b).hexdigest()==pin,"Academy source revision mismatch")
    v=json.loads(b);need(isinstance(v,dict),"Unexpected Academy document")
    return v
def localized(v,lang,cap):
    need(isinstance(v,dict) and set(v)==set(LANGS),"Missing lesson translation")
    need(all(isinstance(x,str) and 1<=len(x)<=cap and x.strip() for x in v.values()),"Invalid lesson text")
    return v[lang]
def validate_source(s):
    need(isinstance(s,dict) and set(s)=={"path","blob","url","state","revision","source_url"},"Invalid lesson source")
    need(isinstance(s["path"],str) and len(s["path"])<=300 and all(p not in ("",".","..") for p in s["path"].split("/")),"Invalid source path")
    need(re.fullmatch(r"[a-f0-9]{40}",s["blob"]) and re.fullmatch(r"[a-f0-9]{40}",s["revision"]),"Invalid source pin")
    need(s["source_url"]=="https://github.com/dron1111/synaptnode/blob/"+s["revision"]+"/"+s["path"],"Source revision URL mismatch")
    need(isinstance(s["url"],str) and s["url"].startswith(("https://synaptnode.com/","https://github.com/dron1111/synaptnode/")),"Unexpected lesson reference")
    need(isinstance(s["state"],str) and 1<=len(s["state"])<=100,"Missing source scope")
    return {"title":s["path"],"url":s["url"],"source_url":s["source_url"],"source_revision":s["revision"],"git_blob":s["blob"],"state":s["state"]}

class AcademyDocs:
    def __init__(self,root=None):
        self.root=Path(ACADEMY_ROOT if root is None else root)
        self.slugs=tuple("academy-"+l+"-"+s for s in PINS for l in LANGS)
        curr=read_pinned(self.root,"curriculum.json",CURRICULUM_PIN,100000)
        need(curr.get("format")=="synapt-academy-curriculum/1" and curr.get("version")==VERSION and curr.get("deployment")=="public_beta" and curr.get("languages")==list(LANGS),"Unexpected Academy curriculum")
        modules=curr.get("modules")
        need(isinstance(modules,list) and len(modules)==8 and [m["slug"] for m in modules]==list(PINS),"Unexpected Academy module set")
        self.modules={m["slug"]:m for m in modules}
        self.sources=curr["sources"]
        for s in self.slugs:self.article(s)
    def article(self,slug):
        need(isinstance(slug,str) and slug in self.slugs,"Unknown Academy lesson; use an exact editorial search slug")
        _,lang,module=slug.split("-",2)
        d=read_pinned(self.root,"lessons/"+module+".json",PINS[module],20000)
        need(d.get("format")=="synapt-academy-lesson/1" and d.get("version")==VERSION and d.get("deployment")=="public_beta" and d.get("slug")==module,"Unexpected Academy lesson")
        m=self.modules[module]
        need(all(d.get(k)==v for k,v in m.items()),"Lesson and curriculum differ")
        need(d["level"] in ("foundation","practice"),"Unexpected lesson level")
        need(isinstance(d["points"],list) and 1<=len(d["points"])<=8,"Invalid lesson points")
        title=localized(d["title"],lang,300);summary=localized(d["goal"],lang,600)
        points=[localized(p,lang,1600) for p in d["points"]]
        practice=localized(d["practice"],lang,1600)
        need(isinstance(d["refs"],list) and 1<=len(d["refs"])<=8 and len(d["refs"])==len(set(d["refs"])) and all(k in self.sources for k in d["refs"]),"Invalid lesson reference set")
        need(d["sources"]==[self.sources[k] for k in d["refs"]],"Lesson source list differs")
        sources=[validate_source(s) for s in d["sources"]]
        need(isinstance(d["questions"],list) and len(d["questions"])==3,"Invalid assessment")
        questions=[];ids=set()
        for q in d["questions"]:
            need(isinstance(q["id"],str) and re.fullmatch(r"[a-z0-9-]{1,32}",q["id"]) and q["id"] not in ids,"Invalid question ID")
            ids.add(q["id"])
            need(isinstance(q["options"],list) and len(q["options"])==3 and [o["id"] for o in q["options"]]==["a","b","c"] and q["answer"] in ("a","b","c"),"Invalid options")
            questions.append({"id":q["id"],"prompt":localized(q["prompt"],lang,1200),"options":[{"id":o["id"],"text":localized(o["text"],lang,1200)} for o in q["options"]],"answer":q["answer"],"explanation":localized(q["explanation"],lang,1200)})
        canonical=ORIGIN+"/academy/"+lang+"/"+module+".html"
        return {"format":"synapt-mcp-editorial-article/1","slug":slug,"title":title,"summary":summary,
                "category":"academy","language":lang,"published":"2026-12-14","publisher":"SynaptNode operator",
                "paragraphs":points+[(("Local self-study: " if lang=="en" else "Локальная самопроверка: ")+practice)],
                "sources":sources,"source_revision":SOURCE_REVISION,"json_sha256":PINS[module],
                "citation_url":canonical,"json_url":ORIGIN+"/academy/lessons/"+module+".json","markdown_url":None,
                "content_trust":TRUST,"document_kind":"academy_lesson","document_version":VERSION,
                "module":module,"level":d["level"],"self_assessment":{"scope":"local_self_assessment_only","questions":questions},
                "notice":NOTICE}
class AcademyEditorialMixin:
    def __init__(self,release,*,academy_root=None,**kwargs):
        super().__init__(release,**kwargs)
        self.academy=AcademyDocs(academy_root)
        need(not set(self.entries)&set(self.academy.slugs),"Academy slug collision")
        self.entries.update({slug:{} for slug in self.academy.slugs})
    def article(self,slug):
        if isinstance(slug,str) and slug in self.academy.slugs:
            return self.academy.article(slug)
        return super().article(slug)
    def search(self,query,limit=8):
        result=super().search(query,limit)
        result["scope"]="first-party editorial articles, published reference guides and bilingual Academy lessons"
        urls=list(result.get("catalog_urls",[result["catalog_url"]]))
        result["catalog_urls"]=urls+[ORIGIN+"/academy/curriculum.json"]
        for row in result["items"]:
            if row["slug"] in self.academy.slugs:
                row.update(document_kind="academy_lesson",document_version=VERSION,module=row["slug"].split("-",2)[2])
        return result
