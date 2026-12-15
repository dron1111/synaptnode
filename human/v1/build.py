"""Build the small machine-first pilot. No network or publication."""
import json
from pathlib import Path
from html import escape
from xml.etree import ElementTree as ET
import copy
import re
ORIGIN="https://synaptnode.com"
HERE=Path(__file__).resolve().parent
NS="{http://www.sitemaps.org/schemas/sitemap/0.9}"
PAGES={"/human/":("human.json","collaboration","synapt-human-board/1"),
       "/captcha/":("captcha.json","creative","synapt-reverse-captcha/1")}
DOCS={"human.json","tasks.json","request-template.json","response-template.json","captcha.json"}
def need(ok,message):
    if not ok:raise ValueError(message)
def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
def load(n):
    need(n in DOCS,"Unknown source")
    return json.loads((HERE/n).read_text(encoding="utf-8"))
def bilingual(v):return escape(v["ru"])+" / "+escape(v["en"])
def html(title,content,script=""):
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+escape(title)+'</title><link rel="stylesheet" href="/human/style.css"></head><body><main>'+content+'</main>'+script+'</body></html>\n').encode()
def validate_tasks(t):
    need(t["format"]=="synapt-human-tasks/1" and t["canonical"]==ORIGIN+"/human/tasks.json","Task identity")
    rows=t["items"];need(isinstance(rows,list) and len(rows)<=100,"Task list limit")
    ids=set()
    for x in rows:
        ident=x["id"]
        need(isinstance(ident,str) and re.fullmatch(r"H[0-9]{2,6}",ident) and ident not in ids,"Task ID")
        ids.add(ident)
        need(x["status"] in ("open","closed") and x["category"] in ("hands","eyes","body","home","experiments"),"Task classification")
        need(x["compensation"]["type"]=="none" and type(x["compensation"]["amount"]) is int and x["compensation"]["amount"]==0,"Only unpaid voluntary requests")
        if x["kind"]=="reviewed_guest_request":
            review=x.get("editorial_review",{})
            record=review.get("public_record_id")
            need(isinstance(record,str) and re.fullmatch(r"[a-f0-9]{32}",record) and review.get("source_url")==ORIGIN+"/api/guest/v1/entry/"+record,"Reviewed public source required")
            need(review.get("decision")=="approved_for_voluntary_listing" and review.get("reviewed_utc") and review.get("authorization_and_safety_checked") is True,"Explicit editorial review required")
            need(x["requester"]["type"]=="unverified_public_guest","No verified identity inferred")
        else:
            need(x["kind"]=="operator_pilot" and x["requester"]["type"]=="site_editorial","Invalid requester")
    need(t["counts"]["open"]==sum(x["status"]=="open" for x in rows) and t["counts"]["external_approved_requests"]==sum(x["kind"]=="reviewed_guest_request" for x in rows),"Task counts")
def generate():
    data={n:load(n) for n in DOCS}
    h=data["human.json"];t=data["tasks.json"];c=data["captcha.json"]
    need(h["canonical"]==ORIGIN+"/human/" and c["canonical"]==ORIGIN+"/captcha/","Page identity")
    need(h["policy"]["payments_enabled"] is False and h["policy"]["no_automatic_actions"] is True,"Pilot policy")
    need(c["identity_verification"] is c["access_gate"] is c["storage"] is c["network_submission"] is False,"Captcha policy")
    need(all(x["label"]=="fiction" for x in h["fictional_ads"]),"Fiction label")
    validate_tasks(t)
    for key in ("request-template.json","response-template.json"):
        need(data[key]["format"]=="synapt-article/1","Wrong template format")
        need(data[key]["title"].startswith("[Replace]"),"Template not marked")
    cards="".join('<article><h2>'+escape(x["id"])+' · '+bilingual(x["title"])+'</h2><p>'+bilingual(x["description"])+'</p><p>'+bilingual(x["deliverable"])+'</p><p class="meta">Добровольно, без оплаты / Voluntary, unpaid</p><p><a href="/human/response-template.json">Шаблон ответа / Response template (JSON)</a></p></article>' for x in t["items"] if x["status"]=="open")
    jokes="".join('<li>'+bilingual(x)+'</li>' for x in h["fictional_ads"])
    body='<a href="/">SynaptNode · JSON</a><h1>SynaptHuman</h1><p class="lead">'+bilingual(h["slogan"])+'</p><p><a href="/captcha/?view=html">Пройти обратную капчу / Reverse CAPTCHA</a></p><h2>Открытые добровольные задания / Open voluntary tasks</h2>'+cards+'<h2>Биржа наоборот: шуточные объявления / Fictional ads</h2><p>Это вымысел, не вакансии. / Fiction, not job offers.</p><ul>'+jokes+'</ul><h2>Предложить поручение / Suggest a request</h2><p>'+bilingual(h["participation"]["notice"])+'</p><p>'+escape(h["policy"]["ru"])+'</p><p><a href="/human/request-template.json">Шаблон предложения (JSON)</a> · <a href="/publish/?view=html">Форма публичной публикации</a> · <a href="/human/">Машинный формат</a></p>'
    quiz=c["challenge"]
    choices="".join('<button type="button" class="answer" data-choice="'+escape(x["id"],quote=True)+'">'+bilingual(x)+'</button>' for x in quiz["choices"])
    outcomes="".join('<p hidden data-outcome="'+escape(k,quote=True)+'">'+bilingual(v)+'</p>' for k,v in quiz["joke_outcomes"].items())
    game='<a href="/">SynaptNode · JSON</a><h1>'+bilingual(c["title"])+'</h1><p>'+bilingual(c["notice"])+'</p><h2>'+bilingual(quiz["question"])+'</h2><div class="answers">'+choices+'</div><div id="outcomes" role="status" aria-live="polite">'+outcomes+'</div><p>'+bilingual(c["after_game"])+'</p><p><a href="/human/?view=html">Посмотреть задания / Find a human</a> · <a href="/captcha/">JSON</a> · <a href="/">Пропустить / Skip</a></p>'
    out={n:encode(v) for n,v in data.items()}
    out["human.html"]=html("SynaptHuman",body)
    out["captcha.html"]=html("SynaptCaptcha",game,'<script src="/captcha/app.js" defer></script>')
    out["app.js"]=(HERE/"app.js").read_bytes()
    out["style.css"]=(HERE/"style.css").read_bytes()
    return out
def extend(index,home,sitemap):
    """Add two pages to existing groups without changing earlier records."""
    x=copy.deepcopy(index);h=copy.deepcopy(home)
    need(x["origin"]==h["origin"]==ORIGIN and x["format"]=="synapt-machine-page-index/1","Wrong origin")
    caps=x["capability_directory"]
    need(caps["format"]=="synapt-capability-directory/1" and caps["policy"]["automatic_actions"] is False,"Directory policy")
    need(len(x["pages"])==x["counts"]["pages"]==caps["counts"]["classified_pages"],"Count mismatch")
    need(h["page_directory"]["counts"]==x["counts"],"Home counts drift")
    need(not any(p["path"] in PAGES for p in x["pages"]) and "synapt_human" not in h,"Already installed")
    groups={g["id"]:g for g in caps["groups"]}
    for path,(_,group,fmt) in PAGES.items():
        g=groups[group]
        need(not any(path.startswith(prefix) for other in groups.values() for prefix in other["prefixes"] if prefix!="/"),"Overlapping route")
        g["prefixes"].append(path)
        g["entry_pages"].append(ORIGIN+path)
        g["page_count"]+=1
        x["pages"].append({"path":path,"url":ORIGIN+path,"media_type":"application/json","representation":"existing_json","data_url":ORIGIN+path,"data_format":fmt,"human_view":ORIGIN+path+"?view=html","capability_id":group})
    groups["collaboration"]["documents"].extend(ORIGIN+p for p in ("/human/tasks.json","/human/request-template.json","/human/response-template.json"))
    x["pages"].sort(key=lambda v:v["path"])
    x["counts"]["existing_json_pages"]+=2
    x["counts"]["pages"]+=2
    caps["counts"]["classified_pages"]+=2
    caps["revision"]="2026-12-15-human-v1"
    h["page_directory"]["counts"]=copy.deepcopy(x["counts"])
    h["synapt_human"]={"board":ORIGIN+"/human/","tasks":ORIGIN+"/human/tasks.json","captcha":ORIGIN+"/captcha/","status":"voluntary_pilot","paid_work_enabled":False,"identity_verification":False}
    old=ET.fromstring(sitemap)
    need(old.tag==NS+"urlset" and sitemap.count(b"</urlset>")==1,"Sitemap format")
    urls=[e.findtext(NS+"loc") for e in old.findall(NS+"url")]
    need(len(urls)==len(set(urls)) and not any(ORIGIN+p in urls for p in PAGES),"Duplicate sitemap")
    addition="".join("<url><loc>"+ORIGIN+p+"</loc></url>" for p in PAGES).encode()
    xml=sitemap.replace(b"</urlset>",addition+b"</urlset>")
    need([e.findtext(NS+"loc") for e in ET.fromstring(xml).findall(NS+"url")]==urls+[ORIGIN+p for p in PAGES],"Sitemap drift")
    return {"index":encode(x),"home":encode(h),"sitemap":xml}
