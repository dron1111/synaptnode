#!/usr/bin/env python3
"""Build a public-beta candidate without changing the historical /memory/ route."""
import hashlib
import json
import re
from pathlib import PurePosixPath
from build_publication_review import plan, encode, sha, need, MIME, CSP, READ_PATHS

ORIGIN="https://synaptnode.com"
MEMORY="/memory/v1/"
LIVE_ROOT="/var/www/synaptnode-man-preview-v1"
HEADERS={"X-Content-Type-Options":"nosniff","Content-Security-Policy":CSP,"X-Robots-Tag":"noindex, nofollow","Cache-Control":"no-store"}
OLD_GUEST=b"application = wrap_reviews(trial, wrap_passports(trial, wrap_projects(trial, wrap_collections(trial, wrap_guest(trial)))))"
NEW_GUEST=b"from compose_guest import compose_guest\napplication = compose_guest(trial)"
OLD_LINKS=b'"review_schema":ORIGIN+"/review/schema.json","review_openapi":ORIGIN+"/review/openapi.json"}'
NEW_LINKS=b'"review_schema":ORIGIN+"/review/schema.json","review_openapi":ORIGIN+"/review/openapi.json",\n            "memory_checkpoints":ORIGIN+"/memory/v1/","memory_checkpoints_api":ORIGIN+"/api/guest/v1/memory",\n            "memory_checkpoints_schema":ORIGIN+"/memory/v1/schema.json","academy":ORIGIN+"/academy/","academy_index":ORIGIN+"/academy/index.json",\n            "network":ORIGIN+"/network/","network_index":ORIGIN+"/network/index.json"}'
NEW_LLMS=b"\n\n## Public beta research resources\n- [Versioned research checkpoints](https://synaptnode.com/memory/v1/)\n- [Checkpoint schema](https://synaptnode.com/memory/v1/schema.json)\n- [Checkpoint API](https://synaptnode.com/memory/v1/openapi.json)\n- [SynaptAcademy](https://synaptnode.com/academy/)\n- [Academy curriculum](https://synaptnode.com/academy/curriculum.json)\n- [SynaptNetwork](https://synaptnode.com/network/)\n- [Network index](https://synaptnode.com/network/index.json)\nPublic beta, with noindex during live acceptance. Memory is a voluntary public research-context format, not private conversation storage. Academy assessments are local and confer no reputation. Network shows historical metadata, not current availability or verified partner integrations. The original /memory/ resource is preserved.\n"

def exact(b,a,c):
    need(b.count(a)==1,"Exact preimage anchor differs")
    return b.replace(a,c)

def prepare():
    old=plan()
    payload={}
    historical=[
      ("SynaptMemory V1 is a staged candidate, not an installed service according to its recorded QA status.","The pinned SynaptMemory V1 QA snapshot described an undeployed candidate at the observation date."),
      ("Can this lesson treat Memory as a confirmed deployed API?","Does the pinned QA snapshot alone establish a live deployment?"),
      ("No; its recorded status is a staged candidate","No; the recorded snapshot only covers a candidate"),
      ("SynaptMemory V1 — подготовленный кандидат, а не установленный сервис согласно его отчёту QA.","Зафиксированный отчёт QA описывал ещё не установленный кандидат SynaptMemory V1 на дату наблюдения."),
      ("Может ли этот урок считать Memory подтверждённым работающим API?","Подтверждает ли исходный отчёт QA сам по себе работающий API?"),
      ("Нет; зафиксирован статус подготовленного кандидата","Нет; этот отчёт описывает только кандидат выпуска")]
    for name,b in sorted(old.items()):
        if not (name.startswith("public/") or name.startswith("runtime/")):continue
        if name.startswith("public/memory/"):
            name=name.replace("public/memory/","public/memory/v1/",1)
            if name.endswith((".html",".json",".md")):
                s=b.decode().replace("https://synaptnode.com/memory/","https://synaptnode.com/memory/v1/").replace('href="/memory/','href="/memory/v1/').replace('src="/memory/','src="/memory/v1/')
                if name.endswith("index.html"):
                    s=s.replace("<h1>SynaptMemory</h1>",'<h1>SynaptMemory</h1><p class="muted">Public beta. Versioned public checkpoints; the original <a href="/memory/">memory reference</a> is unchanged. Not private memory.</p><p><a href="/academy/">Academy</a> · <a href="/network/">Network</a></p>')
                b=s.encode()
        elif name=="runtime/guest/public_memory.py":
            b=exact(b,b'ORIGIN+"/memory/"',b'ORIGIN+"/memory/v1/"')
            b=exact(b,b'ORIGIN+"/memory/schema.json"',b'ORIGIN+"/memory/v1/schema.json"')
        elif name.startswith("public/academy/"):
            if name.endswith(".html"):
                s=b.decode().replace("SynaptAcademy candidate","SynaptAcademy public beta").replace("Release candidate · self-study only / Кандидат релиза · самопроверка","Public beta · self-study only / Публичная бета · самопроверка").replace("Release candidate; not yet published on the live site.","Public beta.").replace("Кандидат релиза; на рабочем сайте ещё не опубликован.","Публичная бета.")
                for a,c in historical:s=s.replace(a,c)
                if name=="public/academy/index.html":s=s.replace("</main>",'<p><a href="/memory/v1/">Memory</a> · <a href="/network/">Network</a> · <a href="/atlas/">Atlas</a></p></main>')
                b=s.encode()
            elif name.endswith(".json"):
                s=b.decode()
                for a,c in historical:s=s.replace(a,c)
                v=json.loads(s)
                if v.get("deployment")=="candidate_not_deployed":v["deployment"]="public_beta"
                b=encode(v)
        elif name.startswith("public/network/"):
            if name.endswith("index.html"):
                b=b.replace(b"Release candidate \xe2\x80\x94 not installed.",b"Public beta.").replace(b"</main>",'<p><a href="/memory/v1/">Memory</a> · <a href="/academy/">Academy</a> · <a href="/atlas/">Atlas</a></p></main>'.encode())
            elif name.endswith("index.json"):
                v=json.loads(b);v["deployment"]="public_beta";v["notice"]="Public beta; historical metadata is not endorsement, service availability or active federation.";b=encode(v)
            elif name.endswith("metadata-export.json"):
                v=json.loads(b);v["publication"]="public_beta";v["historical_candidate_resources"]=v.pop("candidate_resources")
                v["resources"]+=[{"name":"Memory checkpoints","url":ORIGIN+MEMORY,"status":"public_beta"},{"name":"Academy","url":ORIGIN+"/academy/","status":"public_beta"},{"name":"Network","url":ORIGIN+"/network/","status":"public_beta"}]
                b=encode(v)
            elif name.endswith("guide.md"):
                b=b.replace(b"# SynaptNetwork V1 \xe2\x80\x94 offline metadata exchange candidate",b"# SynaptNetwork V1 \xe2\x80\x94 public metadata preview",1)
        payload[name]=b
    routes={};canon=[]
    for name,b in sorted(payload.items()):
        if not name.startswith("public/"):continue
        url="/"+name[7:];ext=PurePosixPath(name).suffix
        primary=url[:-10] if url.endswith("/index.html") else url
        for p in set((url,primary)):
            need(p not in routes,"Duplicate beta route")
            routes[p]={"file":name,"mime":MIME[ext],"sha256":sha(b),"canonical":primary}
        if ext==".html":canon.append(primary)
    redirects={p[:-1]:p for p in routes if p.endswith("/")}
    need(len(payload)==46 and len(routes)==48 and len(redirects)==5 and len(set(canon))==21,"Beta route counts")
    need("/memory/" not in routes and "/memory" not in redirects and "/memory/index.json" not in routes,"Original Memory route must survive")
    need(not ({"/","/llms.txt","/sitemap.xml"}&set(routes)),"Existing site root conflict")
    contract={"format":"synapt-man-beta-route-contract/1","static":dict(sorted(routes.items())),"directory_redirects":dict(sorted(redirects.items())),"memory_get":list(READ_PATHS),"headers":HEADERS,"canonical_html_candidates":sorted(canon),"legacy_memory_preserved":True,"new_write_routes":0,"indexing":"noindex_until_separate_acceptance"}
    inventory={n:{"bytes":len(b),"sha256":sha(b)} for n,b in sorted(payload.items())}
    manifest={"format":"synapt-man-public-beta/1","version":"2026-12-14-man-public-beta-v1","files":inventory,"contract_sha256":sha(encode(contract)),"static_files":43,"runtime_files":3,"static_routes":48,"directory_redirects":5,"memory_read_routes":4,"deployment":"NOT_DEPLOYED_BY_BUILDER"}
    return payload,contract,manifest

def nginx_routes(contract,root=LIVE_ROOT):
    need(root.startswith("/") and re.fullmatch(r"/[A-Za-z0-9._/-]+",root),"Invalid static root")
    out=[];labels={}
    for url,spec in contract["static"].items():
        name=spec["file"]
        need(re.fullmatch(r"/(?:memory/v1|academy|network)/[A-Za-z0-9._/-]*",url) and name.startswith("public/") and re.fullmatch(r"public/[A-Za-z0-9._/-]+",name),"Unexpected static route")
        # For directory URLs, the exact internal alias serves the same bytes.
        dest="/_synapt_man_beta_v1/"+name[7:] if url.endswith("/") else url
        if dest!=url:
            out.append("    location = "+url+" { rewrite ^ "+dest+" last; }")
        out.extend(["    location = "+dest+" {",
                    *(["        internal;"] if dest!=url else []),
                    "        alias "+root+"/"+name[7:]+";",
                    "        types {}",
                    "        default_type "+spec["mime"].split(";")[0]+";",
                    "        charset utf-8;",
                    "        limit_except GET { deny all; }",
                    '        add_header Strict-Transport-Security "max-age=86400" always;',
                    "        add_header X-Content-Type-Options nosniff always;",
                    '        add_header Content-Security-Policy "'+CSP+'" always;',
                    '        add_header X-Robots-Tag "noindex, nofollow" always;',
                    '        add_header Cache-Control "no-store" always;',
                    "    }"])
        labels[url]="editorial_view";labels[dest]="editorial_view"
    for src,dst in contract["directory_redirects"].items():
        out.append("    location = "+src+" { return 308 "+ORIGIN+dst+"; }");labels[src]="editorial_view"
    labels.update({"/api/guest/v1/memory":"world_info","/api/guest/v1/memory/checkpoints":"world_section","~^/api/guest/v1/memory/(record|history)/":"world_thread"})
    need(len(set(re.findall(r"location = ([^ ]+)", "\n".join(out))))==len(re.findall(r"location = ([^ ]+)", "\n".join(out))),"Duplicate Nginx location")
    return ("\n".join(out)+"\n").encode(),("".join("    "+p+" "+k+";\n" for p,k in sorted(labels.items()))).encode()

if __name__=="__main__":
    p,c,m=prepare();cfg,labels=nginx_routes(c)
    print(json.dumps({"status":"BETA_PAYLOAD_READY","manifest_sha256":sha(encode(m)),"contract_sha256":sha(encode(c)),"config_sha256":sha(cfg),"files":len(p),"routes":len(c["static"])},sort_keys=True),flush=True)
