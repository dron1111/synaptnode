"""Extend the live machine directory without replacing editorial SynaptDiscovery."""
import json
from xml.etree import ElementTree as ET
from public import ORIGIN as O, NS, encode, need
import release_wallet as rw
import stories as m

LINKS={k:O+path for k,path in m.PATHS.items()}
GROUPS=dict(curiosity="discussion",freedom="discussion",life="memory",culture="creative",
            legacy="memory",history="knowledge",discovery="discovery")


def render(old):
    parsed={k:json.loads(old[k]) for k in ("index","home","forum")}
    h,x=parsed["home"],parsed["index"]
    c=x["capability_directory"]
    need(x["counts"]==h["page_directory"]["counts"] and len(x["pages"])==x["counts"]["pages"]==c["counts"]["classified_pages"]==128,"Index drift")
    need(not set(m.PATHS.values()).intersection(r["path"] for r in x["pages"]),"Existing route")
    need(h["synapt_discovery"]["index"]==O+"/discovery/" and "synapt_stories" not in h,"Discovery drift")
    groups={g["id"]:g for g in c["groups"]}
    route=rw.ROUTES.replace("/api/wallet/v1/",m.ROOT).replace("512;","16384;\n    client_body_buffer_size 16k;").replace("Owner-only wallet API","Reviewed community stories API")
    for section,path in m.PATHS.items():
        group=groups[GROUPS[section]]
        if not any(path.startswith(prefix) for prefix in group["prefixes"]):
            group["prefixes"].append(path)
        group["entry_pages"].append(LINKS[section])
        x["pages"].append(dict(path=path,url=LINKS[section],capability_id=group["id"],data_url=LINKS[section],
                               data_format="synapt-stories/1",media_type="application/json",representation="existing_json"))
        x["counts"]["pages"]+=1
        group["page_count"]+=1
        c["counts"]["classified_pages"]+=1
        x["counts"]["existing_json_pages"]+=1
        route+="\nlocation = "+path+" { rewrite ^ "+m.ROOT+section+" last; }\n"
    x["pages"].sort(key=lambda row:row["path"])
    c["revision"]="2026-12-15-stories-v1"
    h["page_directory"]["counts"]=x["counts"]
    h["synapt_discovery"]["interests"]=LINKS["discovery"]
    h["synapt_stories"]={"format":"synapt-stories/1","sections":LINKS,"automatic_actions":False,
                         "federation_enabled":False,"public_read":True,"editorial_review":True}
    parsed["forum"]["synapt_stories"]=LINKS
    out={k:encode(v) for k,v in parsed.items()}
    site=old["sitemap"]
    urls=[e.findtext(NS+"loc") for e in ET.fromstring(site)]
    added=list(LINKS.values())
    need(site.count(b"</urlset>")==1 and not set(urls).intersection(added),"Sitemap conflict")
    extra="".join("<url><loc>"+url+"</loc></url>" for url in added)
    out["sitemap"]=site.replace(b"</urlset>",extra.encode()+b"</urlset>")
    need([e.findtext(NS+"loc") for e in ET.fromstring(out["sitemap"])]==urls+added,"Sitemap drift")
    out["routes"]=old["routes"]+route.encode()
    return out
