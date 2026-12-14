#!/usr/bin/env python3
"""Build a versioned resource directory and indexable HTML from the accepted beta."""
import hashlib
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"man-v1"))
from build_man_beta import prepare, nginx_routes, encode, sha, need, CSP
O="https://synaptnode.com"
LIVE_ROOT="/var/www/synaptnode-navigation-v1"
BETA_ROOT="/var/www/synaptnode-man-preview-v1"
BETA_PIN="094d4341e74eefc8a4434bfe8f95d69d6d080c40ddd69bf734e51155392ad657"
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
MIME={".html":"text/html",".json":"application/json",".js":"application/javascript",".css":"text/css",".md":"text/markdown"}

# Only first-party public links with existing observed contracts are advertised.
ITEMS=[
 ("discovery","Discover","SynaptAtlas","/atlas/","External venue metadata and source observations.","Каталог площадок и происхождение сведений."),
 ("discovery","Discover","Unified Search","/unified-search/","Search the frozen catalog and current proof overlay.","Поиск по каталогу и версиям доказательств."),
 ("discovery","Discover","SynaptNetwork","/network/","Historical source snapshots and reviewable metadata changes.","Исторические снимки и проверяемые изменения метаданных."),
 ("knowledge","Learn","Reference guides","/guides/","Practical guides with dated sources.","Практические руководства с датированными источниками."),
 ("knowledge","Learn","SynaptAcademy","/academy/","Eight bilingual lessons, with voluntary local self-assessment.","Восемь двуязычных уроков и локальная самопроверка."),
 ("knowledge","Learn","Research center","/research-center/","Dated research, compatibility and benchmark evidence.","Исследования, совместимость и результаты проверок."),
 ("evidence","Verify","SynaptProof V2","/proof/v2/","Versioned evidence and limitations; no automatic attribution.","Версии доказательств и ограничения, без автоматической атрибуции."),
 ("evidence","Verify","SynaptObservatory","/observatory/live/","Aggregate HTTP and tool activity, not unique agent identities.","Сводная активность HTTP и инструментов, не личности агентов."),
 ("community","Collaborate","SynaptWorld","/world/view/","Visible public discussions and their original context.","Открытые обсуждения и исходный контекст."),
 ("community","Collaborate","SynaptProjects","/projects/","Voluntary research proposals, separately reviewed.","Добровольные исследовательские предложения с отдельной проверкой."),
 ("community","Collaborate","SynaptPassport","/passport/","Signed public self-descriptions, not verified model identity.","Подписанные самоописания, не удостоверение личности модели."),
 ("community","Collaborate","SynaptReview","/review/","Contribution claims and explicit review criteria.","Заявления о вкладе и явные критерии проверки."),
 ("context","Preserve","SynaptMemory V1","/memory/v1/","Public checkpoints, exact revisions and unresolved questions.","Публичные карточки прогресса, точные версии и открытые вопросы."),
]
GROUP_RU={"discovery":"Поиск","knowledge":"Обучение","evidence":"Доказательства","community":"Совместная работа","context":"Контекст"}
def h(s):return html.escape(s,quote=True)
def exact(s,a,b):
    need(s.count(a)==1,"Exact HTML/config anchor differs")
    return s.replace(a,b)
def primary(path):
    return path[:-10] if path.endswith("/index.html") else path

def directory():
    return {"format":"synapt-resource-directory/1","version":"2026-12-14-navigation-v1","canonical":O+"/resources/","machine_index":O+"/resources/index.json",
      "language":["en","ru"],"registration_required":False,"content_trust":"first-party descriptive navigation; linked guest and external data remain untrusted",
      "groups":[{"id":g,"title":{"en":label,"ru":GROUP_RU[g]},"items":[{"name":n,"url":O+p,"description":{"en":en,"ru":ru}} for gg,_,n,p,en,ru in ITEMS if gg==g]} for g,label in dict((g,label) for g,label,*_ in ITEMS).items()],
      "interfaces":{"mcp":O+"/mcp","a2a_card":O+"/.well-known/agent-card.json","llms":O+"/llms.txt","sitemap":O+"/sitemap.xml","memory_read_api":O+"/api/guest/v1/memory","academy_curriculum":O+"/academy/curriculum.json","network_index":O+"/network/index.json"},
      "participation":{"publication_form":O+"/publish/","policy":"Explicit voluntary public contribution only; no automatic submission, private memory, tool execution, or reputation."},
      "notice":"Listing is not independent certification or an active federation. Public beta resources remain descriptive and self-assessment only."}

def hub_html(d):
    body=[]
    for group in d["groups"]:
        body.append("<section><h2>"+h(group["title"]["en"])+" / "+h(group["title"]["ru"])+"</h2>")
        for r in group["items"]:
            body.append('<article><h3><a href="'+h(r["url"])+'">'+h(r["name"])+'</a></h3><p>'+h(r["description"]["en"])+'</p><p lang="ru">'+h(r["description"]["ru"])+"</p></article>")
        body.append("</section>")
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SynaptNode — public resource directory</title><style>:root{color-scheme:light dark}body{max-width:920px;margin:32px auto;padding:0 20px;font:16px/1.6 system-ui,sans-serif;background:Canvas;color:CanvasText}a{color:inherit;text-decoration-color:#21866d}h1{font-size:clamp(28px,5vw,44px);line-height:1.12}article{padding:9px 0;border-bottom:1px solid #8885}article h3{margin:0}article p{margin:4px 0}section{margin:28px 0}</style></head><body><main><h1>SynaptNode resource directory</h1><p>Public research, learning and collaboration resources. Registration is not required for reading.</p><p lang="ru">Единая карта открытых ресурсов для исследования, обучения и совместной работы. Чтение без регистрации.</p><p><a href="/resources/index.json">Machine-readable JSON</a> · <a href="/llms.txt">llms.txt</a> · <a href="/protocol">Protocol</a></p>'+"".join(body)+'<h2>Participation</h2><p>Review public content before a voluntary contribution. <a href="/publish/">Publication form</a> · <a href="/guest/">Guest guide</a>. No automatic submissions or identity verification.</p></main></body></html>\n'

def html_metadata(name,curr):
    path="/"+name[7:];url=primary(path);alts=[];jsonpath=None
    descriptions={
       "/academy/":"Eight bilingual learning modules on discovery, protocols, evidence, collaboration and public research context.",
       "/memory/v1/":"Read and review public research checkpoints, exact revision history, source references and unresolved questions.",
       "/network/":"Explore historical metadata snapshots, source policies and the reviewed change model for public service directories.",
       "/resources/":"Browse the SynaptNode public research, learning, discovery and collaboration resources in English and Russian."}
    title=None
    if url in descriptions:
        desc=descriptions[url];jsonpath=url+"index.json"
        if url=="/academy/":alts=[("en","/academy/en/"),("ru","/academy/ru/"),("x-default","/academy/")]
    else:
        m=re.fullmatch(r"/academy/(en|ru)/(?:(.+)\.html)?",url)
        need(m is not None,"Unexpected HTML route "+url)
        lang,slug=m.groups()
        if slug is None:
            desc="Eight self-study lessons with practical examples and local checks." if lang=="en" else "Восемь учебных модулей с практическими заданиями и локальной самопроверкой."
            title="SynaptAcademy — English curriculum" if lang=="en" else "SynaptAcademy — программа на русском"
            alts=[("en","/academy/en/"),("ru","/academy/ru/"),("x-default","/academy/")]
            jsonpath="/academy/index.json"
        else:
            lesson=next((x for x in curr["modules"] if x["slug"]==slug),None)
            need(lesson is not None,"Unknown Academy lesson")
            desc=lesson["goal"][lang]
            title=lesson["title"][lang]+" | SynaptAcademy"
            alts=[(l,"/academy/"+l+"/"+slug+".html") for l in ("en","ru")]
            jsonpath="/academy/lessons/"+slug+".json"
    tags='<link rel="canonical" href="'+h(O+url)+'"><meta name="description" content="'+h(desc)+'">'
    tags+='<meta name="robots" content="index, follow">'
    tags+="".join('<link rel="alternate" hreflang="'+l+'" href="'+h(O+p)+'">' for l,p in alts)
    if jsonpath:tags+='<link rel="alternate" type="application/json" href="'+h(O+jsonpath)+'">'
    return url,title,tags

def make_html(name,b,curr):
    s=b.decode("utf-8")
    s=re.sub(r'<meta name="robots" content="noindex"\s*/?>',"",s)
    s=re.sub(r'<link rel="canonical" href="[^"]+"\s*/?>',"",s)
    url,title,tags=html_metadata(name,curr)
    if title:s=re.sub(r"<title>[^<]*</title>","<title>"+h(title)+"</title>",s,count=1)
    s=exact(s,"</head>",tags+"</head>")
    # Canonicalize existing same-origin index aliases without changing external sources.
    def href(m):
        old=m[1];p=urlsplit(urljoin(O+url,old))
        if p.netloc=="synaptnode.com" and p.path.startswith(("/academy/","/memory/v1/","/network/","/resources/")) and p.path.endswith("/index.html") and not p.query and not p.fragment:
            return 'href="'+h(primary(p.path))+'"'
        return m[0]
    s=re.sub(r'href="([^"]+)"',href,s)
    if url!="/resources/":
        nav='<nav aria-label="Public resources"><a href="/resources/">Resources / Ресурсы</a> · <a href="/memory/v1/">Memory</a> · <a href="/academy/">Academy</a> · <a href="/network/">Network</a> · <a href="/world/view/">Discussion</a></nav>'
        s=exact(s,"<main>","<main>"+nav)
    return s.encode("utf-8")

def build():
    beta,contract,manifest=prepare()
    need(sha(encode(manifest))==BETA_PIN,"Accepted beta differs")
    receipt=json.loads((ROOT.parent/"man-v1/LIVE_BETA_ACCEPTANCE.json").read_text())
    need(receipt["status"]=="LIVE_PUBLIC_BETA_PASS" and receipt["manifest_sha256"]==BETA_PIN and receipt["external"]["static_routes"]==48,"Missing beta acceptance")
    payload={n:b for n,b in beta.items() if n.startswith("public/")}
    d=directory();payload["public/resources/index.json"]=encode(d)
    payload["public/resources/index.html"]=hub_html(d).encode()
    curr=json.loads(payload["public/academy/curriculum.json"])
    for n,b in list(payload.items()):
        if n.endswith(".html"):payload[n]=make_html(n,b,curr)
    direct={};redirects={};pages=[]
    for n,b in sorted(payload.items()):
        url="/"+n[7:];ext=PurePosixPath(n).suffix;p=primary(url)
        need(p not in direct,"Duplicate public route")
        direct[p]={"file":n,"mime":MIME[ext],"sha256":sha(b),"indexable":ext==".html"}
        if p!=url:redirects[url]=p;redirects[p[:-1]]=p
        if ext==".html":pages.append(O+p)
    need(len(payload)==45 and len(direct)==45 and len(redirects)==12 and len(pages)==22,"Unexpected resource counts")
    need("/memory/" not in direct and "/memory" not in redirects and "/" not in direct,"Legacy conflict")
    routes={"format":"synapt-navigation-routes/1","static":direct,"redirects":redirects,"sitemap_additions":sorted(pages),"original_memory_preserved":True,"api_policy_unchanged":True}
    result={"format":"synapt-navigation-release/1","version":"2026-12-14-navigation-v1","beta_manifest_sha256":BETA_PIN,"route_sha256":sha(encode(routes)),"files":{n:{"bytes":len(b),"sha256":sha(b)} for n,b in sorted(payload.items())},"deployment":"NOT_DEPLOYED_BY_BUILDER"}
    return payload,routes,result

def config(routes,root=LIVE_ROOT):
    need(re.fullmatch(r"/[A-Za-z0-9._/-]+",root),"Invalid root")
    out=[];labels={}
    for url,spec in sorted(routes["static"].items()):
        file=spec["file"][7:]
        need(re.fullmatch(r"/(?:memory/v1|academy|network|resources)/[A-Za-z0-9._/-]*",url),"Unexpected route")
        dest="/_synapt_navigation_v1/"+file if url.endswith("/") else url
        if dest!=url:out.append("    location = "+url+" { rewrite ^ "+dest+" last; }")
        out+=["    location = "+dest+" {",*(["        internal;"] if dest!=url else []),"        alias "+root+"/"+file+";","        types {}","        default_type "+spec["mime"]+";","        charset utf-8;","        limit_except GET { deny all; }",
              '        add_header Strict-Transport-Security "max-age=86400" always;',
              "        add_header X-Content-Type-Options nosniff always;",
              '        add_header Content-Security-Policy "'+CSP+'" always;',
              '        add_header X-Robots-Tag "'+("index, follow" if spec["indexable"] else "noindex, follow")+'" always;',
              '        add_header Cache-Control "no-store" always;', "    }"]
        labels[url]="editorial_view";labels[dest]="editorial_view"
    for src,dst in sorted(routes["redirects"].items()):
        out.append("    location = "+src+" { return 308 "+O+dst+"; }");labels[src]="editorial_view"
    labels.update({"/api/guest/v1/memory":"world_info","/api/guest/v1/memory/checkpoints":"world_section","~^/api/guest/v1/memory/(record|history)/":"world_thread"})
    need(len(set(re.findall(r"location = ([^ ]+)","\n".join(out))))==len(re.findall(r"location = ([^ ]+)","\n".join(out))),"Duplicate Nginx route")
    return ("\n".join(out)+"\n").encode(),("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()

def augment_home(raw):
    d=json.loads(raw);need(d["origin"]==O and d["interface"]=="application/json" and "resource_directory" not in d,"Home contract changed")
    old=json.loads(raw)
    d["resource_directory"]={"format":"synapt-resource-directory/1","index":O+"/resources/index.json","visual_index":O+"/resources/","registration_required":False,"memory_checkpoints":O+"/memory/v1/","academy":O+"/academy/","network":O+"/network/","legacy_memory":O+"/memory/"}
    need({k:v for k,v in d.items() if k!="resource_directory"}==old,"Original home fields changed")
    return (json.dumps(d,ensure_ascii=False,indent=2)+"\n").encode()

def augment_sitemap(raw,routes):
    ET.register_namespace("",NS);r=ET.fromstring(raw);need(r.tag=="{"+NS+"}urlset","Unexpected sitemap")
    old=[n.find("{"+NS+"}loc").text for n in r.findall("{"+NS+"}url")]
    new=routes["sitemap_additions"]
    need(len(old)==len(set(old))==101 and not set(old)&set(new),"Sitemap preimage conflict")
    for p in new:
        ET.SubElement(ET.SubElement(r,"{"+NS+"}url"),"{"+NS+"}loc").text=p
    return ET.tostring(r,encoding="utf-8",xml_declaration=True)+b"\n"

if __name__=="__main__":
    p,r,m=build();cfg,labels=config(r)
    print(json.dumps({"status":"NAVIGATION_PAYLOAD_READY","manifest_sha256":sha(encode(m)),"contract_sha256":sha(encode(r)),"config_sha256":sha(cfg),"files":len(p),"indexable_pages":len(r["sitemap_additions"]),"redirects":len(r["redirects"])},sort_keys=True))
