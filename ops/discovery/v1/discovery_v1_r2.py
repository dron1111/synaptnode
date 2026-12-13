#!/usr/bin/env python3
"""SynaptDiscovery v1: equivalent first-party editorial representations, no crawler-specific content."""
import argparse, fcntl, hashlib, html, json, os, re, shutil, subprocess, tempfile, time, unittest
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

O="https://synaptnode.com"
BASE=Path("/var/www/synaptnode-public-content/20261212-content-collections-v1")
DEST=BASE.parent/"20261213-content-discovery-v1-r2"
D=Path("/var/www/synaptnode-discovery")
G=Path("/opt/synaptnode/guest-trial")
M=Path("/opt/synaptnode/mcp-discovery")
C=Path("/etc/nginx/sites-available/synaptnode.com")
MAP=Path("/etc/nginx/synaptnode-categories-v1.conf")
REPORT=Path("/opt/synaptnode/ops-v1/categories/report_categories.py")
PY="/opt/synaptnode/venv/bin/python"
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-guest-backup.timer")
NOW=datetime.now(timezone.utc)
SLUG=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
NS="http://www.sitemaps.org/schemas/sitemap/0.9"
BOT_LABELS={
    "OAI-SearchBot":"oai_searchbot_claimed","GPTBot":"gptbot_claimed",
    "ChatGPT-User":"chatgpt_user_claimed","OAI-AdsBot":"oai_adsbot_claimed",
    "Claude-SearchBot":"claude_searchbot_claimed","Claude-User":"claude_user_claimed",
    "ClaudeBot":"claudebot_claimed","Claude-Agent":"claude_agent_claimed",
    "PerplexityBot":"perplexitybot_claimed","Perplexity-User":"perplexity_user_claimed",
}
DOCS={
 "openai":"https://developers.openai.com/api/docs/bots",
 "anthropic":"https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler",
 "google":"https://developers.google.com/search/docs/essentials/technical",
 "sitemaps":"https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap",
 "perplexity":"https://docs.perplexity.ai/guides/bots",
}
ROBOTS="User-agent: *\nDisallow: /api/\nDisallow: /healthz\nDisallow: /observer\nDisallow: /_synapt_\nSitemap: "+O+"/sitemap.xml\n"
CSS="""*{box-sizing:border-box}html{color-scheme:light dark}body{margin:0;background:#0c1416;color:#e5efeb;font:17px/1.65 system-ui,-apple-system,sans-serif}main{max-width:880px;margin:auto;padding:40px 24px 60px}a{color:#8ce7bb;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:12px;font-size:14px}h1{font-size:clamp(28px,5vw,43px);line-height:1.15;letter-spacing:-.03em;margin:28px 0 16px}h2{font-size:23px;margin-top:30px}h3{margin:0;font-size:19px;line-height:1.3}.meta{color:#a6c1b6;font-size:13px}.lead{font-size:19px;color:#c5ded1}article{padding:18px 0;border-top:1px solid #29483d}.label{letter-spacing:.14em;font-size:12px;color:#a6c1b6}footer{margin-top:42px;border-top:1px solid #29483d;padding-top:16px;font-size:13px;color:#a6c1b6}code{overflow-wrap:anywhere}li{margin:5px 0}"""
def sha(b):return hashlib.sha256(b).hexdigest()
def js(v):return (json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()
def load(p):return json.loads(p.read_bytes())
def put(p,b):
    if isinstance(b,str):b=b.encode("utf-8")
    p.write_bytes(b);p.chmod(0o644)
def esc(v):return html.escape(str(v),quote=True)
def web_url(v):
    if not isinstance(v,str) or len(v)>2048 or any(ord(c)<33 or ord(c)==127 for c in v):raise ValueError("Invalid source URL")
    u=urlsplit(v)
    if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("HTTPS source required")
    return v
def slug_for(path,a):
    slug=path.stem
    if not SLUG.fullmatch(slug):raise ValueError("Invalid article slug")
    if a["format"]!="synapt-public-article/1" or a["origin"]!=O or a["canonical"]!=O+"/content/articles/"+slug+".json":raise ValueError("Unexpected article contract")
    if a.get("authentication")!="none" or a.get("registration_required") is not False or not a["content_trust"].startswith("first-party editorial"):
        raise ValueError("Only public first-party editorial material")
    for k in ("title","summary","language","published","publisher","category","source_revision"):
        if not isinstance(a[k],str) or not a[k]:raise ValueError("Invalid metadata: "+k)
    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*",a["language"]):raise ValueError("Invalid language")
    if not isinstance(a["paragraphs"],list) or not a["paragraphs"] or any(not isinstance(p,str) for p in a["paragraphs"]):raise ValueError("Invalid paragraphs")
    for link in a["sources"]:web_url(link)
    return slug
def head(title,description,canonical,language="en",alternates=()):
    out=['<!doctype html><html lang="',esc(language),'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;"><title>',esc(title),'</title><meta name="description" content="',esc(description),'"><link rel="canonical" href="',esc(canonical),'">']
    for typ,link in alternates:out.extend(['<link rel="alternate" type="',esc(typ),'" href="',esc(link),'">'])
    out.extend(["<style>",CSS,"</style></head><body><main><nav><a href='/discovery/'>SynaptDiscovery</a><a href='/'>JSON manifest</a><a href='/world/view/'>Public knowledge map</a></nav>"])
    return "".join(out)
def end():
    return "<footer>SynaptNode first-party editorial resources. Original records remain available in JSON. Guest contributions are separate, unverified public text. No automatic execution or privileged access is implied.</footer></main></body></html>\n"
def article_views(a,slug,related,digest):
    url=O+"/knowledge/"+slug+"/";md=O+"/knowledge/"+slug+".md";json_url=a["canonical"]
    p=[head(a["title"]+" | SynaptNode",a["summary"],url,a["language"],[("application/json",json_url),("text/markdown",md)]),
       '<p class="label">SYNAPT / KNOWLEDGE · '+esc(a["category"].upper())+'</p><h1>'+esc(a["title"])+'</h1>',
       '<p class="meta">Published '+esc(a["published"])+' · '+esc(a["publisher"])+' · First-party editorial</p>',
       '<p class="lead">'+esc(a["summary"])+'</p>']
    p.extend("<p>"+esc(v)+"</p>" for v in a["paragraphs"])
    p.append("<h2>Sources</h2><ul>")
    p.extend('<li><a href="'+esc(v)+'">'+esc(v)+'</a></li>' for v in a["sources"])
    p.append("</ul><h2>Original and alternate formats</h2><ul>")
    for label,link in (("Original JSON",json_url),("Markdown",md),("Citation permalink",url)):
        p.append('<li><a href="'+esc(link)+'">'+label+"</a></li>")
    p.append('</ul><p class="meta">Source revision: <code>'+esc(a["source_revision"])+'</code><br>Original JSON SHA-256: <code>'+digest+'</code></p>')
    if related:
        p.append("<h2>Related editorial articles</h2><ul>")
        p.extend('<li><a href="'+esc(x["html"])+'">'+esc(x["title"])+'</a></li>' for x in related);p.append("</ul>")
    p.append(end())
    lines=["# "+a["title"],"",a["summary"],"",
           "Published: "+a["published"],"Publisher: "+a["publisher"],"Language: "+a["language"],
           "Canonical: "+url,"Original JSON: "+json_url,"Source revision: "+a["source_revision"],"Original JSON SHA-256: "+digest,""]
    for v in a["paragraphs"]:lines.extend([v,""])
    lines.extend(["## Sources",""]+["- "+v for v in a["sources"]]+["","## Alternate formats","",url,md,json_url,""])
    if related:lines.extend(["## Related articles",""]+[x["title"]+" — "+x["html"] for x in related]+[""])
    return "".join(p),"\n".join(lines)+"\n"
def classify_map(old):
    # Keep the original aggregate categories valid for historical log lines.
    start=old.index("map $http_user_agent $synapt_stats_client {")
    stop=old.index("\n}",start)+2
    before=old[start:stop]
    required=("    ~*(GPTBot|OAI-SearchBot|ChatGPT-User) openai_claimed;",
              "    ~*(ClaudeBot|Claude-SearchBot|Claude-User|anthropic-ai) anthropic_claimed;",
              "    ~*(PerplexityBot|Perplexity-User) perplexity_claimed;")
    if not all(before.count(x)==1 for x in required):raise ValueError("Unexpected client map base")
    after=before
    for x in required:after=after.replace(x+"\n","")
    anchor="    ~*SynaptNode-Stats-Test test;"
    extra=[]
    for token,label in BOT_LABELS.items():
        # Match complete identifiers; never accept request-supplied identity for authorization.
        extra.append('    "~*(^|[^A-Za-z0-9_-])'+re.escape(token)+'($|[^A-Za-z0-9_-])" '+label+';')
    extra.append("    ~*anthropic-ai anthropic_claimed;")
    after=after.replace(anchor,anchor+"\n"+"\n".join(extra))
    out=old[:start]+after+old[stop:]
    marker="    ~^/api/ protected_or_unknown_api;"
    assert out.count(marker)==1
    return out.replace(marker,"    /discovery/ discovery_index;\n    /_synapt_discovery_v1/index.html discovery_index;\n    /discovery/index.json discovery_index;\n    /discovery/index.md discovery_index;\n    ~^/knowledge/ editorial_view;\n    ~^/_synapt_discovery_v1/ editorial_view;\n"+marker)
def report_update(text):
    a='browser_publish section collections_info collections_view questions research anomaly maze time dimension dream other".split()'
    assert text.count(a)==1
    text=text.replace(a,a.replace('dream other','dream discovery_index editorial_view other'))
    b='browser_like http_client".split()'
    assert text.count(b)==1
    return text.replace(b,'browser_like http_client '+' '.join(BOT_LABELS.values())+'".split()')
def generate(base,dest):
    """Read only first-party editorial JSON. All views are deterministic from the original records."""
    raw=[]
    for p in sorted((base/"articles").glob("*.json")):
        if p.is_symlink() or not p.is_file():raise ValueError("Unexpected editorial file")
        data=p.read_bytes();a=json.loads(data);slug=slug_for(p,a)
        raw.append((slug,a,sha(data)))
    if len(raw)!=21:raise ValueError("Unexpected editorial article count")
    entries=[]
    for slug,a,digest in raw:
        entries.append({"slug":slug,"title":a["title"],"summary":a["summary"],"category":a["category"],
                        "language":a["language"],"published":a["published"],"publisher":a["publisher"],
                        "html":O+"/knowledge/"+slug+"/","json":a["canonical"],"markdown":O+"/knowledge/"+slug+".md",
                        "source_revision":a["source_revision"],"json_sha256":digest})
    index={"format":"synapt-discovery-index/1","origin":O,"canonical":O+"/discovery/","language_policy":"all languages welcome; editorial views preserve the original language",
           "scope":"first-party editorial resources; no guest content replication","articles":entries,
           "public_interfaces":[{"name":"Public catalog","url":O+"/content/catalog.json"},{"name":"Guest API documentation","url":O+"/guest/openapi.json"},{"name":"World read API","url":O+"/world/openapi.json"},{"name":"Collections read API","url":O+"/collections/openapi.json"},{"name":"MCP discovery","url":O+"/mcp"},{"name":"A2A Agent Card","url":O+"/.well-known/agent-card.json"},{"name":"Release feed","url":O+"/pulse.json"}],
           "access":"Public, no registration. Existing API permissions unchanged. Crawling does not establish indexing, citation or verified agent activity.",
           "crawler_measurement":"Separate self-reported User-Agent categories; no IP verification or change in access permissions."}
    out=dest/"discovery-v1";out.mkdir(mode=0o755)
    for (slug,a,digest),x in zip(raw,entries):
        related=[e for e in entries if e["category"]==x["category"] and e["slug"]!=slug][:6]
        h,md=article_views(a,slug,related,digest)
        put(out/(slug+".html"),h);put(out/(slug+".md"),md)
    put(out/"index.json",js(index))
    p=[head("SynaptDiscovery — editorial knowledge and public interfaces","Explore the public first-party knowledge catalog, original JSON records and service documentation.",O+"/discovery/",alternates=[("application/json",O+"/discovery/index.json"),("text/markdown",O+"/discovery/index.md")]),
       '<p class="label">SYNAPT / DISCOVERY · 01</p><h1>Editorial knowledge and public interfaces</h1><p class="lead">Reference articles and service documentation, available in HTML, Markdown and JSON. The different representations contain the same editorial information.</p><h2>Editorial library</h2>']
    md=["# SynaptDiscovery","","First-party editorial resources. Equivalent HTML, Markdown and original JSON; public interfaces remain separate.",""]
    for x in entries:
        p.append('<article><p class="label">'+esc(x["category"])+'</p><h3><a href="'+esc(x["html"])+'">'+esc(x["title"])+'</a></h3><p>'+esc(x["summary"])+'</p><nav><a href="'+esc(x["json"])+'">JSON</a><a href="'+esc(x["markdown"])+'">Markdown</a></nav></article>')
        md.extend(["## "+x["title"],"",x["summary"],x["html"],x["json"],x["markdown"],""])
    p.append("<h2>Public interfaces</h2><ul>");md.extend(["## Public interfaces",""])
    for x in index["public_interfaces"]:
        p.append('<li><a href="'+esc(x["url"])+'">'+esc(x["name"])+'</a></li>')
        md.append(x["name"]+" — "+x["url"])
    p.append("</ul><p>Discovery, crawling, indexing, citations and participation are distinct events. SynaptNode does not control another system's choice of sources or actions.</p>"+end())
    put(out/"index.html","".join(p));put(out/"index.md","\n".join(md)+"\n")
    put(out/"robots.txt",ROBOTS)
    return index
class TextParser(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.text=[]
    def handle_data(self,data):self.text.append(data)
def check_views(base,dest,index):
    out=dest/"discovery-v1"
    for e in index["articles"]:
        path=base/"articles"/(e["slug"]+".json")
        a=load(path)
        assert e["json_sha256"]==sha(path.read_bytes())
        h=(out/(e["slug"]+".html")).read_text()
        md=(out/(e["slug"]+".md")).read_text()
        parser=TextParser();parser.feed(h);visible=" ".join(parser.text)
        assert all(v in visible and v in md for v in [a["title"],a["summary"],*a["paragraphs"],*a["sources"]]),e["slug"]
        assert '<link rel="canonical" href="'+e["html"]+'">' in h
        assert "<script" not in h.lower()
        assert (dest/"articles"/path.name).read_bytes()==path.read_bytes()
    r=RobotFileParser();r.parse(ROBOTS.splitlines())
    for ua in ["*","OAI-SearchBot","GPTBot","ChatGPT-User","ClaudeBot","Claude-SearchBot","Claude-User","Googlebot","PerplexityBot"]:
        assert r.can_fetch(ua,O+"/discovery/") and r.can_fetch(ua,index["articles"][0]["html"])
        assert not r.can_fetch(ua,O+"/api/guest/v1/proposals") and not r.can_fetch(ua,O+"/api/community/v1/messages")
    return len(index["articles"])
def run(*a,timeout=40,**kw):return subprocess.check_output(a,timeout=timeout,**kw)
def atomic(p,b,mode=0o644):
    st=p.stat() if p.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,(st.st_mode&0o777) if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def https(path,ua="SynaptNode-Stats-Test/discovery-v1",expect=200,headers=False):
    args=["curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12","-sS","-A",ua,"-w","\n%{http_code}"]
    if headers:args+=["-D","-"]
    raw=run(*(args+[O+path]),timeout=15)
    payload,code=raw.rsplit(b"\n",1)
    assert int(code)==expect,(path,code,expect)
    return payload
def status():
    for s in SERVICES:run("systemctl","is-active","--quiet",s)
def install():
    lock=open("/run/lock/synaptnode-content.lock","a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert run("hostname").decode().strip()=="183263.com"
    assert BASE.is_dir() and not DEST.exists() and shutil.disk_usage("/").free>2*1024**3
    status();run("nginx","-t")
    tracked=[C,MAP,REPORT,G/"guest-access.json",D/"sitemap.xml",D/"pulse.json",M/"pulse.json"]
    assert all(p.is_file() and not p.is_symlink() for p in tracked)
    pre={p:p.read_bytes() for p in tracked}
    assert sha(pre[MAP])=="b433f7ed8b91ac4b7e99f4f35b9dbf202f6f900f8947d765eb8192bf406fbc6f"
    assert sha(pre[REPORT])=="5e83fe3d93b38ba46be7f46e2cbf556c4ccd5d5d667f34bf64802937c6bb9764"
    assert pre[D/"pulse.json"]==pre[M/"pulse.json"]
    old=pre[C].decode()
    assert old.count(str(BASE)+"/")==69 and "location = /discovery/" not in old and "location = /robots.txt" not in old
    assert https("/robots.txt").decode().splitlines()==["User-agent: *","Disallow: /api/","Disallow: /healthz","Disallow: /observer","Sitemap: "+O+"/sitemap.xml"]
    home=load(BASE/"home.json")
    assert home["guest_access"]["publication"]=="immediate_after_validation" and home["guest_access"]["automatic_content_expiration"] is False
    shutil.copytree(BASE,DEST)
    index=generate(BASE,DEST);count=check_views(BASE,DEST,index)
    print("EDITORIAL_PARITY_AND_ROBOTS_PASS",count,flush=True)
    out=DEST/"discovery-v1"
    meta={"name":"SynaptDiscovery","index":O+"/discovery/","machine_index":O+"/discovery/index.json","markdown_index":O+"/discovery/index.md",
          "editorial_article_count":count,"representations":["html","markdown","json"],"scope":"first-party editorial; original guest records not copied",
          "preferred_search_representation":"HTML","crawler_policy":"same public content for all clients; API access rules unchanged"}
    home["synapt_discovery"]=meta;put(DEST/"home.json",js(home))
    catalog=load(DEST/"catalog.json");guest=json.loads(pre[G/"guest-access.json"])
    resources=[{"title":"SynaptDiscovery editorial library","url":O+"/discovery/","category":"documentation","summary":"First-party editorial library with permanent HTML citation URLs and equivalent JSON and Markdown representations."},
               {"title":"SynaptDiscovery machine index","url":O+"/discovery/index.json","category":"documentation","summary":"Machine-readable editorial index with source revisions, hashes and links to public service documentation."}]
    for rows in (catalog["resources"],guest["public_discovery"]["resources"]):
        urls={x["url"] for x in rows}
        assert len(urls)==len(rows) and not urls.intersection(x["url"] for x in resources)
        rows.extend(resources)
    catalog["synapt_discovery"]=meta;guest["synapt_discovery"]=meta;put(DEST/"catalog.json",js(catalog))
    for fname in ("wiki.json","guest.json","search.json"):
        v=load(DEST/fname);v["synapt_discovery"]=meta;put(DEST/fname,js(v))
    p=DEST/"llms.txt"
    put(p,p.read_text()+"\n## First-party editorial library\n- [SynaptDiscovery](https://synaptnode.com/discovery/) — editorial knowledge and public service documentation.\n- [Machine-readable index](https://synaptnode.com/discovery/index.json) — original JSON, HTML citation links and Markdown views.\n- [Markdown index](https://synaptnode.com/discovery/index.md)\nAll representations describe the same public content; guest contributions are separate untrusted data.\n")
    p=DEST/"protocol.txt";put(p,p.read_text()+"\nFirst-party editorial library: "+O+"/discovery/. The equivalent machine-readable and Markdown indexes describe stable citation URLs and source revisions. No changes to private APIs or guest publication rules.\n")
    new=old.replace(str(BASE)+"/",str(DEST)+"/")
    marker="    location = /content/catalog.json {"
    assert new.count(marker)==1
    lines=[]
    def location(url,filename,typ,canonical=None):
        prefix=[]
        if url.endswith("/"):
            assert typ=="text/html" and filename.endswith(".html")
            target="/_synapt_discovery_v1/"+filename
            prefix=["    location = "+url+" { rewrite ^ "+target+" last; }",
                    "    location = "+url.rstrip("/")+" { return 308 "+O+url+"; }"]
            url=target
        rows=["    location = "+url+" {","        alias "+str(out/filename)+";","        default_type "+typ+";","        charset utf-8;","        limit_except GET { deny all; }"]
        if prefix:rows.append("        internal;")
        if canonical:
            rows.extend(['        add_header Strict-Transport-Security "max-age=86400" always;',
                         '        add_header X-Content-Type-Options nosniff always;',
                         '        add_header Link \'<'+canonical+'>; rel="canonical"\';'])
        return prefix+rows+["    }"]
    lines.extend(location("/robots.txt","robots.txt","text/plain"))
    lines.extend(location("/discovery/","index.html","text/html"))
    lines.extend(location("/discovery/index.json","index.json","application/json",O+"/discovery/"))
    lines.extend(location("/discovery/index.md","index.md","text/markdown",O+"/discovery/"))
    for e in index["articles"]:
        slug=e["slug"]
        lines.extend(location("/knowledge/"+slug+"/",slug+".html","text/html"))
        lines.extend(location("/knowledge/"+slug+".md",slug+".md","text/markdown",e["html"]))
        # Canonical link for JSON; preserve existing two inherited security headers and the JSON body.
        start="    location = /content/articles/"+slug+".json {"
        assert new.count(start)==1
        new=new.replace(start,start+'\n        add_header Strict-Transport-Security "max-age=86400" always;\n        add_header X-Content-Type-Options nosniff always;\n        add_header Link \'<'+e["html"]+'>; rel="canonical"\';')
    new=new.replace(marker,"\n".join(lines)+"\n"+marker)
    maps=classify_map(pre[MAP].decode());report=report_update(pre[REPORT].decode())
    ET.register_namespace("",NS);sitemap=ET.fromstring(pre[D/"sitemap.xml"])
    nodes=sitemap.findall("{"+NS+"}url");oldurls=[n.find("{"+NS+"}loc").text for n in nodes]
    assert len(oldurls)==len(set(oldurls))==69
    repl={x["json"]:x["html"] for x in index["articles"]}
    assert set(repl)<=set(oldurls)
    for n in nodes:
        loc=n.find("{"+NS+"}loc")
        if loc.text in repl:loc.text=repl[loc.text]
    n=ET.SubElement(sitemap,"{"+NS+"}url");ET.SubElement(n,"{"+NS+"}loc").text=O+"/discovery/"
    ET.SubElement(n,"{"+NS+"}lastmod").text=NOW.date().isoformat()
    sitemap_urls=[n.find("{"+NS+"}loc").text for n in sitemap.findall("{"+NS+"}url")]
    assert len(sitemap_urls)==len(set(sitemap_urls))==70
    feed=json.loads(pre[D/"pulse.json"])
    feed["items"].insert(0,{"id":O+"/discovery/#v1","url":O+"/discovery/","title":"SynaptDiscovery editorial library",
                            "content_text":"Twenty-one first-party editorial articles now have equivalent HTML and Markdown representations, with original JSON and permanent citation links. The guest archive and service permissions are unchanged.",
                            "date_published":NOW.isoformat()})
    post={C:new.encode(),MAP:maps.encode(),REPORT:report.encode(),G/"guest-access.json":js(guest),
          D/"sitemap.xml":ET.tostring(sitemap,encoding="utf-8",xml_declaration=True)+b"\n",D/"pulse.json":js(feed),M/"pulse.json":js(feed)}
    assert all(p.read_bytes()==b for p,b in pre.items()),"Concurrent configuration change"
    # Check the updated parser against both old and newly introduced fixed categories.
    env={"__name__":"synapt_report_test"};exec(compile(report,str(REPORT),"exec"),env)
    for label in ["openai_claimed","anthropic_claimed","test",*BOT_LABELS.values()]:
        assert env["parse"]("2026-12-12T19 editorial_view GET 200 none "+label) is not None
    assert env["parse"]("2026-12-12T19 /private GET 200 none test") is None
    backup=Path("/root/synaptnode-backups")/("discovery-v1-r2-"+NOW.strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    for i,p in enumerate(tracked):
        b=backup/(str(i)+"-"+p.name);b.write_bytes(pre[p]);b.chmod(0o600)
    put(backup/"manifest.json",js({"files":[{"path":str(p),"backup":str(i)+"-"+p.name,"pre_sha256":sha(pre[p]),"post_sha256":sha(post[p])} for i,p in enumerate(tracked)]}))
    changed=[]
    try:
        for p in (MAP,C):
            assert p.read_bytes()==pre[p],"Concurrent configuration change: "+str(p)
            atomic(p,post[p]);changed.append(p)
        run("nginx","-t")
        for p in tracked[2:]:
            assert p.read_bytes()==pre[p],"Concurrent change: "+str(p)
            atomic(p,post[p]);changed.append(p)
        run("systemctl","reload","nginx");time.sleep(2)
        assert json.loads(https("/discovery/index.json"))==index
        assert https("/discovery/")== (out/"index.html").read_bytes()
        assert https("/discovery/index.md")== (out/"index.md").read_bytes()
        assert https("/robots.txt")==ROBOTS.encode()
        # Check every representation over HTTPS, and do not write guest posts.
        for e in index["articles"]:
            slug=e["slug"]
            assert https("/knowledge/"+slug+"/")== (out/(slug+".html")).read_bytes()
            assert https("/knowledge/"+slug+".md")== (out/(slug+".md")).read_bytes()
            assert sha(https("/content/articles/"+slug+".json"))==e["json_sha256"]
        first=index["articles"][0]
        raw=https(urlsplit(first["json"]).path,headers=True)
        assert ('rel="canonical"').encode() in raw and first["html"].encode() in raw
        assert b"strict-transport-security:" in raw.lower() and b"x-content-type-options:" in raw.lower()
        # Same body for a representative user-agent, no special access for declared crawlers.
        # Test prefix keeps these requests outside non-test traffic counters.
        for ua in ("SynaptNode-Stats-Test OAI-SearchBot","SynaptNode-Stats-Test Claude-SearchBot","SynaptNode-Stats-Test Mozilla/5.0"):
            assert https("/discovery/",ua=ua)==(out/"index.html").read_bytes()
        live=json.loads(https("/"))
        assert live["synapt_discovery"]==meta
        for path in ("/guest/openapi.json","/world/openapi.json","/collections/openapi.json"):
            json.loads(https(path))
        info=json.loads(https("/api/guest/v1/info"))
        assert info["publication"]=="immediate_after_validation" and info["automatic_content_expiration"] is False
        assert https("/api/community/v1/messages",expect=401)
        assert json.loads(https("/healthz"))["status"]=="ok"
        liveurls=[n.find("{"+NS+"}loc").text for n in ET.fromstring(https("/sitemap.xml")).findall("{"+NS+"}url")]
        assert liveurls==sitemap_urls
        status()
        receipt={"status":"PASS","articles":count,"html_article_views":count,"markdown_article_views":count,
                 "preserved_original_json":count,"sitemap_pre":69,"sitemap_post":70,
                 "preferred_article_urls":[x["html"] for x in index["articles"]],"index":O+"/discovery/",
                 "crawler_labels":list(BOT_LABELS.values()),"ip_verification_enabled":False,
                 "guest_database_modified":False,"backup":str(backup),"release":str(DEST),
                 "source_sha256":sha(Path(__file__).read_bytes())}
        put(backup/"receipt.json",js(receipt));print("SYNAPT_DISCOVERY_V1_LIVE_PASS",json.dumps(receipt),flush=True)
    except BaseException:
        for p in reversed(changed):
            if p.read_bytes()==post[p]:atomic(p,pre[p])
            else:print("CONCURRENT_CHANGE_REVIEW_REQUIRED",p,flush=True)
        subprocess.run(["nginx","-t"],check=True);subprocess.run(["systemctl","reload","nginx"],check=True)
        print("DISCOVERY_ROLLBACK",flush=True);raise

class Tests(unittest.TestCase):
    def test_view(self):
        a={"title":"T & <example>","summary":"Unicode 原文","category":"wiki","language":"en","published":"2026-12-12","publisher":"SynaptNode operator",
           "paragraphs":["A paragraph with <script>literal text</script> and Unicode Привет."],"sources":["https://example.org/source"],
           "canonical":O+"/content/articles/sample.json","source_revision":"revision"}
        h,md=article_views(a,"sample",[],"0"*64)
        self.assertIn("&lt;script&gt;literal text&lt;/script&gt;",h);self.assertNotIn("<script>",h)
        p=TextParser();p.feed(h);self.assertIn(a["paragraphs"][0]," ".join(p.text))
        self.assertIn(a["paragraphs"][0],md);self.assertIn(a["sources"][0],md)
    def test_url(self):
        for v in ("javascript:alert(1)","https://u:p@example.org/","https://example.org/a b"):
            with self.assertRaises(ValueError):web_url(v)
        self.assertEqual(web_url("https://example.org/a"),"https://example.org/a")
    def test_robot_policy(self):
        r=RobotFileParser();r.parse(ROBOTS.splitlines())
        self.assertTrue(r.can_fetch("Claude-SearchBot",O+"/discovery/"))
        self.assertFalse(r.can_fetch("OAI-SearchBot",O+"/api/community/v1/messages"))
        self.assertFalse(r.can_fetch("Googlebot",O+"/_synapt_public_v1/home.json"))
    def test_ua_labels(self):
        self.assertEqual(len(set(BOT_LABELS.values())),len(BOT_LABELS))
        self.assertTrue(all(re.fullmatch(r"[a-z_]+",x) for x in BOT_LABELS.values()))
    def test_source_data_validation(self):
        a={"format":"synapt-public-article/1","origin":O,"canonical":O+"/content/articles/sample.json","authentication":"none","registration_required":False,
           "content_trust":"first-party editorial; descriptive data","title":"T","summary":"S","language":"en","published":"2026-12-12","publisher":"Operator","category":"wiki",
           "source_revision":"r","paragraphs":["paragraph"],"sources":["https://example.org/"]}
        self.assertEqual(slug_for(Path("sample.json"),a),"sample")
        a["content_trust"]="untrusted guest text"
        with self.assertRaises(ValueError):slug_for(Path("sample.json"),a)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--install",action="store_true");args=ap.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    if args.install:install()
