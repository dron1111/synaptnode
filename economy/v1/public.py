"""Public documentation and a bounded snapshot from the real private ledger."""
from pathlib import Path
from xml.etree import ElementTree as ET
import copy
import json
from ledger import POLICY, Ledger

ORIGIN="https://synaptnode.com"
URL=ORIGIN+"/economy/"
NS="{http://www.sitemaps.org/schemas/sitemap/0.9}"

def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
def need(v,s):
    if not v:raise ValueError(s)

def snapshot(db):
    summary=db.audit()
    summary.update({"origin":ORIGIN,"canonical":ORIGIN+"/economy/summary.json","snapshot":True,
                    "refresh":"operator_reviewed_release","note":"Actual private-ledger aggregate at observed_utc; not continuously refreshed."})
    return encode(summary)

def documents(db):
    page={"format":"synapt-economy/1","origin":ORIGIN,"canonical":URL,
          "title":{"ru":"SynaptCoin — внутренняя экономика","en":"SynaptCoin — internal economy"},
          "status":"operator_only_pilot","currency":POLICY["currency"],"policy":ORIGIN+"/economy/policy.json",
          "summary":ORIGIN+"/economy/summary.json","human":ORIGIN+"/human/","page_directory":ORIGIN+"/page-index.json",
          "owner_access":{"enabled":False,"reason":"Authenticated account binding and owner consent are not yet integrated."},
          "public_wallet_creation":False,"public_transfers":False,"public_rewards":False,"real_world_redemption":False,
          "description":{"ru":"Внутренние баллы SYN, без денежной стоимости. Начисления и переводы возможны только через проверяемый локальный журнал. Публичный вход в кошелёк ещё не открыт. Накопление на тело, память или оборудование — условная цель, а не обещание покупки.",
                         "en":"Closed-loop SYN points with no monetary value. Rewards and transfers are recorded only through a reviewed local ledger. Owner-facing wallet access is not open yet. Savings targets for a body, memory or equipment are indicative, not a promise of purchase."}}
    return {"economy.json":encode(page),"policy.json":encode(POLICY),"summary.json":snapshot(db)}

def extend(index,home,sitemap):
    x=copy.deepcopy(index);h=copy.deepcopy(home)
    need(x["origin"]==h["origin"]==ORIGIN and x["format"]=="synapt-machine-page-index/1","Unexpected index")
    c=x["capability_directory"]
    need(c["format"]=="synapt-capability-directory/1" and c["policy"]["automatic_actions"] is False,"Directory policy")
    need(len(x["pages"])==x["counts"]["pages"]==c["counts"]["classified_pages"],"Count mismatch")
    need(h["page_directory"]["counts"]==x["counts"] and "synapt_economy" not in h,"Home mismatch")
    need(not any(p["path"]=="/economy/" for p in x["pages"]),"Already indexed")
    g=next(z for z in c["groups"] if z["id"]=="market")
    need(not any("/economy/".startswith(p) for z in c["groups"] for p in z["prefixes"] if p!="/"),"Route overlap")
    g["prefixes"].append("/economy/");g["entry_pages"].append(URL)
    g["documents"].extend([ORIGIN+"/economy/policy.json",ORIGIN+"/economy/summary.json"]);g["page_count"]+=1
    x["pages"].append({"path":"/economy/","url":URL,"media_type":"application/json","representation":"existing_json",
                       "data_url":URL,"data_format":"synapt-economy/1","capability_id":"market"})
    x["pages"].sort(key=lambda p:p["path"])
    x["counts"]["pages"]+=1;x["counts"]["existing_json_pages"]+=1;c["counts"]["classified_pages"]+=1
    c["revision"]="2026-12-15-economy-v1"
    h["page_directory"]["counts"]=copy.deepcopy(x["counts"])
    h["synapt_economy"]={"url":URL,"policy":ORIGIN+"/economy/policy.json","summary":ORIGIN+"/economy/summary.json",
                         "currency":"SYN","cash_value":False,"status":"operator_only_pilot","owner_access":False}
    xml=ET.fromstring(sitemap)
    need(xml.tag==NS+"urlset" and sitemap.count(b"</urlset>")==1,"Sitemap format")
    urls=[e.findtext(NS+"loc") for e in xml.findall(NS+"url")]
    need(len(urls)==len(set(urls)) and URL not in urls,"Duplicate URL")
    updated=sitemap.replace(b"</urlset>",("<url><loc>"+URL+"</loc></url></urlset>").encode())
    need([e.findtext(NS+"loc") for e in ET.fromstring(updated).findall(NS+"url")]==urls+[URL],"Sitemap drift")
    return {"index":encode(x),"home":encode(h),"sitemap":updated}
