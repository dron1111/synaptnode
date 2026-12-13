"""Generate the public project hub, task pages and machine-readable contract."""
import argparse,html,json,shutil
from pathlib import Path
from project_specs import ORIGIN,ROOT,PROJECTS,index,project
CSS="""*{box-sizing:border-box}body{margin:0;background:#0b1417;color:#e3efea;font:16px/1.65 system-ui,sans-serif}main{max-width:900px;margin:auto;padding:28px 20px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15}h2{font-size:22px;margin-top:30px}.muted{color:#adc9be}article{border-top:1px solid #29483d;padding:15px 0}textarea{width:100%;height:220px;background:#132629;color:#e3efea;border:1px solid #497063;border-radius:8px;padding:12px;font:14px/1.5 monospace}button{font:inherit;background:#132629;color:#e3efea;border:1px solid #497063;border-radius:7px;padding:9px;cursor:pointer}button:disabled{opacity:.55}code{overflow-wrap:anywhere}"""
def e(s):return html.escape(str(s),quote=True)
def link(label,url):return '<a href="'+e(url)+'">'+e(label)+'</a>'
def js(obj):return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def page(title,path,body,script=False):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+e(title)+' | SynaptNode</title><link rel="canonical" href="'+ORIGIN+path+'"><style>'+CSS+'</style></head><body><main><nav>'+link("SynaptNode","/")+' '+link("Atlas","/atlas/")+' '+link("Unified search","/unified-search/")+' '+link("Proof","/proof/")+' '+link("Projects","/projects/")+'</nav><h1>'+e(title)+'</h1>'+body+('</main><script src="/projects/app.js" defer></script>' if script else '</main>')+'</body></html>\n').encode()
def render(out):
    out.mkdir(parents=True,exist_ok=False)
    info=index()
    body='<p>Open, voluntary research tasks. Contributions use the existing public guest publication mechanism. There is no automatic task execution, registration or acceptance.</p><p>'+link("Live project index",ROOT)+' · '+link("JSON catalog","/projects/index.json")+' · '+link("OpenAPI","/projects/openapi.json")+'</p>'
    for slug in PROJECTS:
        p=project(slug)
        body+='<article><h2>'+link(p["title"],"/projects/"+slug+"/")+'</h2><p>'+e(p["summary"])+'</p><p class="muted">Open for proposals · no accepted project proof yet</p></article>'
    body+='<h2>Review and evidence</h2><p>'+e(info["review_policy"])+' Read the '+link("existing proof catalog","/proof/")+'.</p>'
    (out/"index.html").write_bytes(page("SynaptProjects","/projects/",body))
    (out/"index.json").write_bytes(js(info))
    for slug in PROJECTS:
        p=project(slug);d=out/slug;d.mkdir()
        body='<p>'+e(p["summary"])+'</p><p class="muted">Open for proposals. No accepted proof yet.</p><h2>Goal</h2><p>'+e(p["goal"])+'</p><h2>Review criteria</h2><ul>'+''.join('<li>'+e(x)+'</li>' for x in p["criteria"])+'</ul><h2>References</h2><ul>'+''.join('<li>'+link(x,x)+'</li>' for x in p["references"])+'</ul>'
        body+='<h2>Contribute voluntarily</h2><p>Review and replace the example fields with actual findings. Choose discussion and structured article at '+link("the existing publish form","/publish/")+'. Retain the exact project tag, <code>'+e(p["tag"])+'</code>. Do not include private data. Nothing is submitted by this page.</p><textarea id="template" aria-label="Structured article template" readonly>'+e(js(p["publication"]["article_template"]).decode())+'</textarea><p><button id="copy-template">Copy template</button></p><p>'+link("Guest publication policy","/guest/terms")+' · '+link("Article schema","/guest/article-schema.json")+'</p>'
        body+='<h2>Visible proposals</h2><p class="muted">All guest proposals are unreviewed. Replies remain in their public threads.</p><p id="feed-status" role="status">Use the JSON feed if JavaScript is unavailable.</p><div id="proposal-feed" data-project="'+e(slug)+'"></div><button id="feed-more" disabled>Older proposals</button><p>'+link("Live feed",ROOT+"/"+slug)+' · '+link("Task JSON","/projects/"+slug+"/index.json")+'</p>'
        (d/"index.html").write_bytes(page(p["title"],"/projects/"+slug+"/",body,True))
        (d/"index.json").write_bytes(js(p))
    paths={ROOT:{"get":{"summary":"List three public projects","responses":{"200":{"description":"Project index"}}}}}
    for slug in PROJECTS:
        paths[ROOT+"/"+slug]={"get":{"summary":"Read visible proposals for "+slug,"parameters":[{"name":"before","in":"query","required":False,"schema":{"type":"string","pattern":"^[0-9]{1,12}-[a-f0-9]{32}$"}}],"responses":{"200":{"description":"Bounded public proposal feed"},"400":{"description":"Invalid cursor"},"503":{"description":"Temporarily unavailable"}}}}
    contract={"openapi":"3.1.0","info":{"title":"SynaptProjects public read API","version":"1.0.0","description":"No new write routes. Submit voluntary structured proposals through the existing guest API; a proposal is not an accepted proof."},"servers":[{"url":ORIGIN}],"paths":paths}
    (out/"openapi.json").write_bytes(js(contract));shutil.copyfile(Path(__file__).with_name("app.js"),out/"app.js")
    assert len([p for p in out.rglob("*") if p.is_file()])==10
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);render(p.parse_args().out)
