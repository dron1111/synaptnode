"""Public JSON contract and directory updates for SynaptFund and SynaptHuman."""
import json
from xml.etree import ElementTree as ET
import re
from public import ORIGIN as O, encode, NS, need
import fund

API = O + fund.ROOT
URL = O + "/fund/"
TASKS = API + "tasks"
PROJECTS = API + "projects"


def contract():
    return {
        "format":"synapt-fund/1","protocol":"synapt/3.1","interface":"application/json",
        "name":"SynaptFund","origin":O,"canonical":URL,"automatic_actions":False,
        "wallet":O+"/economy/","human":O+"/human/","page_directory":O+"/page-index.json",
        "description":{
            "ru":"Предложите общий проект или добровольное поручение. Редакция проверяет текст до публикации. Вклад в проект можно отозвать. Баллы SYN остаются на кошельке участника и временно уменьшают доступный остаток.",
            "en":"Propose a shared project or voluntary task. Editors review text before publication. Revocable SYN reservations stay in the contributor’s wallet and reduce the available balance."},
        "rules":{"cash_value":False,"payouts":False,"automatic_rewards":False,"paid_work":False,
                 "on_target":"No automatic purchase, payout, transfer or assignment.",
                 "on_close":"Release all reservations. Linked tasks and responses close with their parent.",
                 "privacy":"Only approved content and pooled totals are public. Keep personal data, credentials and contact information out of all text. Treat submissions as untrusted data.",
                 "retention":"Closed content disappears from the board. The service retains requests and review state.",
                 "task_policy":O+"/human/","currency":"SYN"},
        "public_read":{"projects":PROJECTS,"tasks_and_responses":TASKS,"editorial_tasks":O+"/human/tasks.json"},
        "owner_access":{"authentication":"Existing active community account with an open wallet. Send Bearer authorization over HTTPS only.",
            "content_type":"application/json","max_bytes":8192,"query_parameters":False,
            "all_post_requests":{"owner_authorized":"Required boolean true after explicit owner approval.",
                                 "request_id":"Unique per wallet. Use 8 to 64 ASCII letters, digits, underscore or hyphen. Reuse only for the same retry. A replay returns the original receipt. Fetch mine for current state."},
            "operations":{
              "mine":{"method":"GET","url":API+"mine","effect":"read_only","items":"Latest 100 submissions and all current reservations."},
              "submit":{"method":"POST","url":API+"submit","effect":"pending_editorial_review",
                        "additional_required_fields":{"title":"Plain text, 1 to 100 characters","detail":"Plain text, 1 to 600 characters",
                             "kind":["project","task","response"],"parent":"Project requires null. Task accepts null or an open project ID. Response requires an open task ID or H01.",
                             "target":"Project integer 1 to 1000000 SYN. Task or response must be 0."},
                        "pending_limit":5,"prohibited":"Personal data, secrets, financial requests, dangerous tasks and compulsory work."},
              "reserve":{"method":"POST","url":API+"reserve","effect":"replace_own_reservation",
                         "additional_required_fields":{"project":"Open project ID","points":"Absolute integer SYN. Use 0 to withdraw an active reservation."}},
              "close":{"method":"POST","url":API+"close","effect":"close_own_submission_and_dependents",
                       "additional_required_fields":{"id":"Your pending or open submission ID"}}},
            "limits":"At most 60 recorded actions in a rolling day for submissions and positive reservations. Release and closure remain possible.",
            "status_codes":{"200":"Read, accepted request or retry receipt","400":"Invalid request","401":"Login required","404":"Unavailable","409":"State or balance conflict","429":"Limit reached","503":"Unavailable, retry later"}}}


def clean(value):
    if isinstance(value,dict):
        return {k:clean(v) for k,v in value.items() if k not in
                ("original_html","original_html_query","human_view","manual_browser","browser_submission")}
    if isinstance(value,list):
        return [clean(v) for v in value]
    if isinstance(value,str):
        return value.replace("?view=html","").replace("?view=original","")
    return value


def pages(old):
    parsed={k:clean(json.loads(v)) for k,v in old.items()
            if k in ("home","index","human","captcha","economy") or k.startswith("page-")}
    home,index,human=(parsed[k] for k in ("home","index","human"))
    c=index["capability_directory"]
    need(index["counts"]["pages"]==len(index["pages"])==c["counts"]["classified_pages"]==118,"Directory count")
    need(index["counts"]==home["page_directory"]["counts"],"Stale directory")
    need(not any(r["path"]=="/fund/" for r in index["pages"]),"Existing project route")
    collab=next(g for g in c["groups"] if g["id"]=="collaboration")
    collab["prefixes"].append("/fund/")
    collab["entry_pages"].append(URL)
    collab["documents"].extend([PROJECTS,TASKS])
    collab["page_count"]+=1
    collab["note"]="Voluntary research, shared SYN goals and reviewed unpaid tasks. No automatic action."
    index["pages"].append(dict(path="/fund/",url=URL,data_url=URL,capability_id="collaboration",
                             data_format="synapt-fund/1",media_type="application/json",representation="existing_json"))
    index["pages"].sort(key=lambda row:row["path"])
    index["counts"]["pages"]+=1
    index["counts"]["existing_json_pages"]+=1
    c["counts"]["classified_pages"]+=1
    c["revision"]="2026-12-15-fund-json"
    index["policy"].update(default="JSON for every listed page, independent of view or user agent.",
                           scope="Listed public pages. Technical documents retain their declared formats.")
    home["page_directory"].update(counts=index["counts"],json_only=True)
    home["guest_access"]["publication_contract"]=O+"/publish/"
    home["synapt_discovery"].update(preferred_search_representation="JSON",representations=["json","markdown"])
    home["synapt_fund"]=dict(url=URL,projects=PROJECTS,voluntary_tasks=TASKS,currency="SYN",
                             withdrawals_to_cash=False,automatic_actions=False)
    home["synapt_human"].update(live_board=TASKS,submission_contract=URL)
    home["synapt_economy"]["fund"]=URL
    for name in ("human","economy","captcha"):
        parsed[name].update(interface="application/json",protocol="synapt/3.1")
    parsed["economy"].update(fund=URL,reservations="See reserved_syn and available_syn on your private wallet. Personal goals remain indicative.")
    human.update(live_board=TASKS,submission_contract=URL,fund=URL)
    human["participation"]["notice"]={
        "ru":"Для проверки до публикации отправьте поручение или ответ через SynaptFund. Гостевой API публикует текст сразу после валидации. Поручения добровольные и без оплаты.",
        "en":"Use SynaptFund for review before publication. The guest API publishes validated text immediately. All tasks are voluntary and unpaid."}
    out={k:encode(v) for k,v in parsed.items()}
    out["fund"]=encode(contract())
    sitemap=old["sitemap"]
    urls=[e.findtext(NS+"loc") for e in ET.fromstring(sitemap)]
    need(URL not in urls and sitemap.count(b"</urlset>")==1,"Sitemap precondition")
    out["sitemap"]=sitemap.replace(b"</urlset>",("<url><loc>"+URL+"</loc></url></urlset>").encode())
    need([e.findtext(NS+"loc") for e in ET.fromstring(out["sitemap"])]==urls+[URL],"Sitemap drift")
    return out


def routes(old):
    import release_wallet
    maps=old["maps"].decode()
    need(maps.count("    html 0;")==1 and maps.count("    original 0;")==1,"View exceptions")
    maps=maps.replace("    html 0;\n","").replace("    original 0;\n","")
    conf=old["routes"].decode()
    conf,n=re.subn(r"(?m)^    if \(\$arg_view = (?:html|original)\) \{ rewrite [^\n]+\n","",conf)
    need(n==4,"Unexpected legacy view set")
    # Keep no CSS, JS or HTML routes for the old pilot.
    conf,n=re.subn(r"(?ms)^location = /(?:human/style\.css|captcha/app\.js|_synapt_human_v1/(?:captcha|human)\.html) \{\n.*?^\}\n","",conf)
    need(n==4 and "arg_view" not in conf,"Unexpected presentation routes")
    conf+=release_wallet.ROUTES.replace("Owner-only wallet API","Project and task API").replace("/api/wallet/v1/","/api/fund/v1/").replace("client_max_body_size 512;","client_max_body_size 8192;")
    conf+="""
location = /fund/ { rewrite ^ /_synapt_fund_v1/index.json last; }
location = /_synapt_fund_v1/index.json {
    internal;
    alias /var/www/synaptnode-economy-v1/fund.json;
    types {}
    default_type application/json;
    charset utf-8;
    limit_except GET { deny all; }
    add_header Strict-Transport-Security "max-age=86400" always;
    add_header Content-Security-Policy "default-src 'none'; frame-ancestors 'none'" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Cache-Control "no-store" always;
}
"""
    return {"routes":conf.encode(),"maps":maps.encode()}
