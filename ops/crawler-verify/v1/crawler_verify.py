#!/usr/bin/env python3
"""CrawlerVerify v1: passive origin-range analytics for the owned SynaptNode vhost.

Only fixed official HTTPS range documents are fetched. The actual peer address
is compared inside nginx; neither IPs nor raw user-agent values enter the new log.
Verification is descriptive telemetry, never an access-control decision.
"""
import argparse, fcntl, gzip, hashlib, ipaddress, json, os, re, shutil, ssl, subprocess, sys, tempfile
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

SOURCES = {
    "oai_search": ("https://openai.com/searchbot.json", "range_match"),
    "oai_train": ("https://openai.com/gptbot.json", "range_match"),
    "oai_user": ("https://openai.com/chatgpt-user.json", "range_match"),
    "oai_ads": ("https://openai.com/adsbot.json", "range_match"),
    "anthropic": ("https://claude.com/crawling/bots.json", "provider_range_match"),
    "google": ("https://developers.google.com/crawling/ipranges/common-crawlers.json", "provider_range_match"),
    "perplexity_search": ("https://www.perplexity.ai/perplexitybot.json", "range_match"),
    "perplexity_user": ("https://www.perplexity.ai/perplexity-user.json", "range_match"),
}
CLAIMS = {
    "oai_searchbot_claimed": "oai_search",
    "gptbot_claimed": "oai_train",
    "chatgpt_user_claimed": "oai_user",
    "oai_adsbot_claimed": "oai_ads",
    "claude_searchbot_claimed": "anthropic",
    "claude_user_claimed": "anthropic",
    "claudebot_claimed": "anthropic",
    "googlebot_claimed": "google",
    "perplexitybot_claimed": "perplexity_search",
    "perplexity_user_claimed": "perplexity_user",
}
UNSUPPORTED = {"claude_agent_claimed","bingbot_claimed","anthropic_claimed"}
OUTCOMES = {"range_match","provider_range_match","no_match","source_unavailable","unsupported","test"}
ROUTES = set("home beacon a2a_card a2a_rpc mcp robots sitemap llms protocol openapi terms release_feed catalog guest_docs guest_info guest_board guest_submit catalog_search world_info world_search world_feed world_topics world_graph world_view world_thread guest_entry articles unknown_gallery world_section browser_publish section collections_info collections_view questions research anomaly maze time dimension dream discovery_index editorial_view research_center benchmark protocol_atlas dataset observatory compatibility other".split())
MAX_BYTES = 1024*1024
BASE=Path("/opt/synaptnode/ops-v1/crawler-verify-v1")
STATE=Path("/var/lib/synaptnode-crawler-verify")
CONF=Path("/etc/nginx/synaptnode-crawler-verify-v1.conf")
SITE=Path("/etc/nginx/sites-available/synaptnode.com")
CATEGORY=Path("/etc/nginx/synaptnode-categories-v1.conf")
LOG=Path("/var/log/nginx/synaptnode-crawler-verify.log")
INCLUDE="include "+str(CONF)+";"
STAMP_PATTERN=re.compile(r"[0-9]{8}T[0-9]{6}Z\Z")
LOG_PATTERN=re.compile(r"synaptnode-crawler-verify[.]log(?:[.]\d+(?:[.]gz)?)?\Z")
PRE_SITE="bdf6edd56e172a3b8bc62df4f62133e21a71166e536be5837a9b20a8d943bdc7"
PRE_CATEGORY="adc588285f3ee266331169ace10e193f3f03b0c27806812b819ac85573970b12"
SERVICES=("nginx","synaptnode.service","synaptnode-guest-trial.service","synaptnode-discovery-mcp.service","synaptnode-discovery-a2a.service","synaptnode-observatory-live.timer")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def js(value):
    return (json.dumps(value,indent=2,ensure_ascii=False)+"\n").encode()

def regular(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected regular file: "+str(path))
    return path.read_bytes()

def parse_prefixes(raw):
    if len(raw)>MAX_BYTES:
        raise ValueError("Range document too large")
    doc=json.loads(raw)
    if not isinstance(doc,dict):
        raise ValueError("Invalid range document")
    entries=doc.get("prefixes")
    if not isinstance(entries,list) or not 1<=len(entries)<=10000:
        raise ValueError("Invalid prefix count")
    networks=[]
    for row in entries:
        if not isinstance(row,dict) or len(row)!=1:
            raise ValueError("Unexpected prefix record")
        key,value=next(iter(row.items()))
        if key not in ("ipv4Prefix","ipv6Prefix") or not isinstance(value,str) or len(value)>80 or "/" not in value:
            raise ValueError("Invalid prefix")
        net=ipaddress.ip_network(value,strict=True)
        if net.version!=int(key[3]) or not net.is_global or not net.network_address.is_global or not net.broadcast_address.is_global:
            raise ValueError("Invalid public prefix")
        if net.prefixlen < (8 if net.version==4 else 16):
            raise ValueError("Unexpectedly broad prefix")
        networks.append(net)
    collapsed=[]
    for version in (4,6):
        collapsed.extend(ipaddress.collapse_addresses(n for n in networks if n.version==version))
    creation=doc.get("creationTime")
    if creation is not None:
        if not isinstance(creation,str) or len(creation)>40:
            raise ValueError("Invalid source timestamp")
        datetime.fromisoformat(creation.replace("Z","+00:00"))
    return tuple(str(n) for n in collapsed),len(entries),creation

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError("Unexpected redirect from official source")

def fetch_sources():
    # Ignore ambient HTTP proxies; use ordinary certificate verification.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),
                                      urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    result={}
    for name,(url,scope) in SOURCES.items():
        try:
            request=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"SynaptNode-CrawlerVerify/1.0"})
            with opener.open(request,timeout=10) as response:
                if response.status!=200 or response.geturl()!=url:
                    raise ValueError("Unexpected source response")
                raw=response.read(MAX_BYTES+1)
            ranges,n,creation=parse_prefixes(raw)
            result[name]={"available":True,"ranges":ranges,"source_url":url,"scope":scope,
                          "fetched_utc":datetime.now(timezone.utc).isoformat(),"source_creation_time":creation,
                          "document_sha256":sha(raw),"published_prefix_count":n,"normalized_prefix_count":len(ranges)}
        except Exception as exc:
            # Do not publish arbitrary upstream error text.
            result[name]={"available":False,"ranges":(),"source_url":url,"scope":scope,
                          "error_class":type(exc).__name__}
    return result

def render(sources, now):
    if set(sources)!=set(SOURCES) or now.utcoffset()!=timedelta(0):
        raise ValueError("Unexpected source set or time zone")
    stamp=now.strftime("%Y%m%dT%H%M%SZ")
    today=now.date().isoformat()
    tomorrow=(now.date()+timedelta(days=1)).isoformat()
    lines=["# SynaptNode passive crawler-origin analytics; no access rules.",
           "# Snapshot "+stamp,
           'map $time_iso8601 $synapt_cv_day {',
           '    default unknown;',
           '    "~^(?<synapt_cv_date>[0-9]{4}-[0-9]{2}-[0-9]{2})T" $synapt_cv_date;',
           '}']
    for name,(_,scope) in SOURCES.items():
        doc=sources[name]
        # Never interpolate any unvalidated upstream strings into nginx.
        ranges=tuple(str(ipaddress.ip_network(x,strict=True)) for x in doc["ranges"]) if doc["available"] else ()
        lines.extend(["geo $realip_remote_addr $synapt_cv_ip_"+name+" {","    default 0;"])
        lines.extend("    "+x+" 1;" for x in ranges)
        lines.append("}")
        lines.extend(["map $synapt_cv_day $synapt_cv_fresh_"+name+" {","    default 0;"])
        if doc["available"] and ranges:
            lines.extend(["    "+today+" 1;","    "+tomorrow+" 1;"])
        lines.append("}")
        lines.extend(['map "$synapt_cv_fresh_'+name+':$synapt_cv_ip_'+name+'" $synapt_cv_result_'+name+' {',
                      "    default source_unavailable;",
                      '    "1:0" no_match;',
                      '    "1:1" '+scope+";","}"])
    lines.extend(["map $synapt_stats_client $synapt_cv_result {","    default unsupported;","    test test;"])
    lines.extend("    "+claim+" $synapt_cv_result_"+source+";" for claim,source in CLAIMS.items())
    lines.append("}")
    lines.extend(['map "$synapt_stats_loggable:$synapt_stats_client" $synapt_cv_loggable {',"    default 0;"])
    lines.extend('    "1:'+claim+'" 1;' for claim in sorted(set(CLAIMS)|UNSUPPORTED|{"test"}))
    lines.extend(["}", "log_format synapt_cv_v1 '$synapt_stats_hour $synapt_stats_route $synapt_stats_client $synapt_cv_result $status "+stamp+"';"])
    return ("\n".join(lines)+"\n").encode()

def summary(sources,now,config):
    return {"format":"synapt-crawler-source-state/1","snapshot":now.strftime("%Y%m%dT%H%M%SZ"),
            "generated_utc":now.isoformat(),
            "expires_utc":(now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=2)).isoformat(),
            "configuration_sha256":sha(config),
            "sources":{k:{x:y for x,y in v.items() if x!="ranges"} for k,v in sources.items()},
            "covered_claims":sorted(CLAIMS),"unsupported_claims":sorted(UNSUPPORTED)}

def parse_line(line):
    parts=line.split()
    if len(parts)!=6:
        return None
    h,route,claim,match,status,snapshot=parts
    if route not in ROUTES or claim not in set(CLAIMS)|UNSUPPORTED|{"test"} or match not in OUTCOMES or not re.fullmatch(r"[1-5][0-9][0-9]",status) or not STAMP_PATTERN.fullmatch(snapshot):
        return None
    try:
        dt=datetime.strptime(h,"%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
        datetime.strptime(snapshot,"%Y%m%dT%H%M%SZ")
    except ValueError:
        return None
    if claim=="test" and match!="test" or claim in UNSUPPORTED and match!="unsupported" or claim in CLAIMS and match not in {"range_match","provider_range_match","no_match","source_unavailable"}:
        return None
    if claim in CLAIMS and match in {"range_match","provider_range_match"} and match!=SOURCES[CLAIMS[claim]][1]:
        return None
    return dt,route,claim,match,int(status),snapshot

def report(hours):
    if type(hours) is not int or not 1<=hours<=168:
        raise ValueError("Hours must be 1..168")
    now=datetime.now(timezone.utc)
    cutoff=now.replace(minute=0,second=0,microsecond=0)-timedelta(hours=hours)
    counts=Counter();snapshots=Counter();bad=0;first=None;latest=None
    for p in sorted(LOG.parent.glob(LOG.name+"*")):
        if not LOG_PATTERN.fullmatch(p.name) or p.is_symlink() or not p.is_file():
            continue
        with (gzip.open if p.suffix==".gz" else open)(p,"rt",encoding="utf-8",errors="replace") as f:
            for line in f:
                row=parse_line(line)
                if row is None:
                    bad+=1;continue
                dt,route,claim,match,status,snapshot=row
                if dt<cutoff or dt>now:
                    continue
                first=dt if first is None else min(first,dt)
                latest=dt if latest is None else max(latest,dt)
                counts[(claim,match)]+=1;snapshots[snapshot]+=1
    by_claim={}
    for (claim,match),n in sorted(counts.items()):
        by_claim.setdefault(claim,{})[match]=n
    totals={k:sum(n for (_,m),n in counts.items() if m==k) for k in sorted(OUTCOMES)}
    return {"format":"synapt-crawler-verification-report/1","measured_utc":now.isoformat(),
            "window":"Previous "+str(hours)+" complete UTC hour buckets plus current partial hour.",
            "coverage_first_hour_utc":first.isoformat() if first else None,
            "coverage_latest_hour_utc":latest.isoformat() if latest else None,
            "by_claim":by_claim,"by_outcome":totals,"snapshot_counts":dict(snapshots),
            "invalid_lines_ignored":bad,"source_state":json.loads(regular(STATE/"sources.json")),
            "limits":["Range matching is not cryptographic authentication or proof of a model/user identity.",
                      "Anthropic's common bot list and Google's common crawler list establish only a provider-range match.",
                      "No match does not establish spoofing; sources and networks can change.",
                      "Bingbot, Claude-Agent and generic legacy Anthropic claims are not verified in this version.",
                      "No retrospective attribution. Test-labelled traffic is excluded from crawler-match totals."]}

def run(*a,timeout=40,**kw):
    return subprocess.check_output([str(x) for x in a],timeout=timeout,**kw)

def atomic(path,data,mode=0o644):
    st=path.stat() if path.exists() else None
    fd,tmp=tempfile.mkstemp(prefix=".synapt-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,st.st_mode&0o777 if st else mode)
        if st:os.chown(tmp,st.st_uid,st.st_gid)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def lock():
    f=open("/run/lock/synaptnode-content.lock","a")
    fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    return f

def check_host():
    assert run("hostname").decode().strip()=="183263.com"
    assert datetime.now().astimezone().utcoffset()==timedelta(0),"Server timezone is not UTC"
    for svc in SERVICES:run("systemctl","is-active","--quiet",svc)
    assert shutil.disk_usage("/").free>2*1024**3

def source_metadata(sources,now,conf):
    return summary(sources,now,conf)

def refresh():
    held=lock()
    check_host()
    assert regular(SITE).decode().count(INCLUDE)==1
    old=regular(CONF);oldstate=regular(STATE/"sources.json")
    assert json.loads(oldstate)["configuration_sha256"]==sha(old),"Current source state mismatch"
    sources=fetch_sources()
    if not any(x["available"] for x in sources.values()):
        raise RuntimeError("All official range sources unavailable; retaining previous expiring snapshot")
    now=datetime.now(timezone.utc)
    config=render(sources,now);meta=js(summary(sources,now,config))
    try:
        assert regular(CONF)==old
        atomic(CONF,config)
        run("nginx","-t")
        run("systemctl","reload","nginx")
        atomic(STATE/"sources.json",meta,0o600)
        print("CRAWLER_SOURCE_REFRESH_PASS",json.dumps({"snapshot":now.isoformat(),"available":sum(x["available"] for x in sources.values()),"sources":len(SOURCES)}),flush=True)
    except BaseException:
        if regular(CONF)==config:atomic(CONF,old)
        if regular(STATE/"sources.json")==meta:atomic(STATE/"sources.json",oldstate,0o600)
        run("nginx","-t");run("systemctl","reload","nginx")
        raise

def install():
    import pwd,grp,time
    held=lock()
    check_host()
    assert sha(regular(SITE))==PRE_SITE and sha(regular(CATEGORY))==PRE_CATEGORY,"Site base changed"
    version=run("nginx","-V",stderr=subprocess.STDOUT)
    assert b"--with-http_realip_module" in version
    # The checked deployment has no real-IP trust or PROXY protocol rewriting.
    cfg=run("nginx","-T",stderr=subprocess.STDOUT)
    assert not re.search(rb"(?m)^\s*(?:set_real_ip_from|real_ip_header|real_ip_recursive)\b|^\s*listen\b[^;\n]*\bproxy_protocol\b",cfg)
    assert not any(p.exists() or p.is_symlink() for p in (CONF,BASE,STATE,LOG))
    units=Path("/etc/systemd/system")
    service=units/"synaptnode-crawler-verify.service"
    timer=units/"synaptnode-crawler-verify.timer"
    assert not service.exists() and not timer.exists()
    sources=fetch_sources()
    now=datetime.now(timezone.utc)
    available=sum(v["available"] for v in sources.values())
    assert available>=1,"No official range sources available"
    config=render(sources,now);meta=js(summary(sources,now,config))
    old=regular(SITE);text=old.decode()
    marker="include /etc/nginx/synaptnode-categories-v1.conf;"
    assert text.count(marker)==1 and INCLUDE not in text
    text=text.replace(marker,marker+"\n"+INCLUDE)
    marker="access_log /var/log/nginx/synaptnode-categories.log synapt_categories_v1 if=$synapt_stats_loggable;"
    assert text.count(marker)==2
    text=re.sub(r"(?m)^([ \t]*)"+re.escape(marker)+r"$",lambda m:m.group(0)+"\n"+m.group(1)+"access_log "+str(LOG)+" synapt_cv_v1 if=$synapt_cv_loggable;",text)
    new=text.encode()
    backup=Path("/root/synaptnode-backups")/("crawler-verify-v1-"+now.strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(mode=0o700)
    atomic(backup/"site.conf",old,0o600)
    atomic(backup/"manifest.json",js({"pre_sha256":sha(old),"post_sha256":sha(new),"source_state":json.loads(meta),"new_config_sha256":sha(config),"installer_sha256":sha(Path(__file__).read_bytes())}),0o600)
    unit=("[Unit]\nDescription=SynaptNode passive crawler range refresh\nAfter=network-online.target nginx.service\nWants=network-online.target\n\n"
          "[Service]\nType=oneshot\nExecStart=/usr/bin/python3 -B "+str(BASE/"crawler_verify.py")+" --refresh\n"
          "TimeoutStartSec=150\nNoNewPrivileges=yes\nPrivateTmp=yes\nProtectHome=yes\nMemoryMax=128M\nTasksMax=32\nUMask=0077\n").encode()
    schedule=b"[Unit]\nDescription=Refresh official SynaptNode crawler ranges daily\n\n[Timer]\nOnCalendar=*-*-* 02:10:00 UTC\nAccuracySec=30s\nPersistent=true\nUnit=synaptnode-crawler-verify.service\n\n[Install]\nWantedBy=timers.target\n"
    changed=False;created=[]
    try:
        BASE.mkdir(mode=0o755);STATE.mkdir(mode=0o700)
        atomic(BASE/"crawler_verify.py",Path(__file__).read_bytes())
        atomic(STATE/"sources.json",meta,0o600)
        atomic(CONF,config);created.append(CONF)
        fd=os.open(LOG,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o640)
        os.fchown(fd,pwd.getpwnam("www-data").pw_uid,grp.getgrnam("adm").gr_gid);os.close(fd)
        assert regular(SITE)==old
        atomic(SITE,new);changed=True
        run("nginx","-t");run("systemctl","reload","nginx")
        time.sleep(2)
        # Ordinary diagnostic label only; no simulated external crawler activity.
        status=run("curl","--noproxy","*","--resolve","synaptnode.com:443:127.0.0.1","--connect-timeout","5","--max-time","12",
                   "-sS","-A","SynaptNode-Stats-Test/crawler-verify-v1","-o","/dev/null","-w","%{http_code}","https://synaptnode.com/discovery/")
        assert status==b"200"
        time.sleep(1)
        assert any(row and row[2:4]==("test","test") and row[4]==200 for row in (parse_line(l) for l in LOG.read_text().splitlines())),"Diagnostic metric missing"
        for p,data in ((service,unit),(timer,schedule)):
            atomic(p,data);created.append(p)
        run("systemd-analyze","verify",service,timer)
        run("systemctl","daemon-reload")
        run("systemctl","enable","--now",timer.name)
        run("systemctl","is-enabled","--quiet",timer.name);run("systemctl","is-active","--quiet",timer.name)
        check_host()
        receipt={"status":"PASS","sources_available":available,"sources_total":len(SOURCES),
                 "covered_claims":len(CLAIMS),"unsupported_claims":sorted(UNSUPPORTED),
                 "diagnostic_log_pass":True,"access_policy_changed":False,"timer_enabled":True,
                 "next_refresh":run("systemctl","show",timer.name,"-p","NextElapseUSecRealtime","--value").decode().strip(),
                 "backup":str(backup),"source_state":json.loads(meta)}
        atomic(backup/"receipt.json",js(receipt),0o600)
        print("CRAWLER_VERIFY_LIVE_PASS",json.dumps(receipt),flush=True)
    except BaseException:
        if timer in created:subprocess.run(["systemctl","disable","--now",timer.name],check=False)
        if changed and regular(SITE)==new:atomic(SITE,old)
        for p in reversed(created):
            if p.is_file() and not p.is_symlink():p.unlink()
        if service in created or timer in created:subprocess.run(["systemctl","daemon-reload"],check=True)
        if changed:run("nginx","-t");run("systemctl","reload","nginx")
        print("CRAWLER_VERIFY_ROLLBACK",flush=True);raise

if __name__=="__main__":
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--install",action="store_true")
    g.add_argument("--refresh",action="store_true")
    g.add_argument("--report",type=int,metavar="HOURS")
    g.add_argument("--probe",action="store_true")
    args=p.parse_args()
    if args.install:install()
    elif args.refresh:refresh()
    elif args.report is not None:print(json.dumps(report(args.report),indent=2))
    else:
        now=datetime.now(timezone.utc);sources=fetch_sources();config=render(sources,now)
        print(json.dumps(summary(sources,now,config),indent=2))
