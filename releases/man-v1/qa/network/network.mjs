function need(ok,msg){if(!ok)throw Error(msg)}

function clean(v,max=180){
 need(typeof v==="string","Expected metadata text");
 const s=v.normalize("NFKC").replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/g," ").replace(/\s+/g," ").trim().slice(0,max);
 need(s.length>0&&!/-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:api[_ -]?key|access[_ -]?token)\s*[:=]\s*\S{8,}|(?:sk-|gh[pousr]_)[A-Za-z0-9_-]{20,}|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i.test(s),"Invalid or potentially private metadata");
 return s;
}

function dateOnly(v){if(v==null)return null;need(typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v),"Invalid date");const t=new Date(v+"T00:00:00Z");need(Number.isFinite(t.getTime())&&t.toISOString().slice(0,10)===v,"Invalid calendar date");return v}

function dateTime(v){if(v==null)return null;need(typeof v==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(v),"Expected UTC timestamp");dateOnly(v.slice(0,10));need(Number(v.slice(11,13))<=23&&Number(v.slice(14,16))<=59&&Number(v.slice(17,19))<=59,"Invalid clock");return v}

function publicReference(raw){
 need(typeof raw==="string"&&raw.length<=600&&!/[\s<>"\\\u0000-\u001f]/.test(raw),"Invalid URL");
 const m=/^https:\/\/([A-Za-z0-9.-]+)(?::443)?(\/[^?#]*)?(?:[?#].*)?$/.exec(raw);need(m,"Expected ordinary public HTTPS URL");
 const host=m[1].toLowerCase(),parts=host.split(".");
 need(host.length<=253&&parts.length>=2&&/[a-z]/.test(parts[parts.length-1])&&parts.every(x=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(x))&&!/\.(local|internal|localhost|test|invalid)$/.test(host),"Not a public-domain reference");
 const path=m[2]||"/";need(!path.includes("%")&&!path.includes("@")&&!path.split("/").some(x=>x===".."||x==="."),"Unsupported reference path");
 return "https://"+host+path;
}

function stable(v){if(v===null||typeof v!=="object")return JSON.stringify(v);if(Array.isArray(v))return "["+v.map(stable).join(",")+"]";return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+stable(v[k])).join(",")+"}"}

function dedup(rows){const seen=new Map();let duplicates=0;for(const r of rows){if(seen.has(r.key)){need(stable(seen.get(r.key))===stable(r),"Conflicting source records");duplicates++}else seen.set(r.key,r)}return {records:[...seen.values()].sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0),identical_duplicates:duplicates}}

function normalizeBoards(doc){
 need(doc&&Array.isArray(doc.boards)&&doc.boards.length>0&&doc.boards.length<=500,"Invalid board snapshot");
 const groups={verified:0,reported:0,completeness:0};let archive_links_omitted=0;const rows=[];
 for(const b of doc.boards){
  need(b&&Object.hasOwn(groups,b.group)&&typeof b.link==="boolean","Unknown board group");
  groups[b.group]++;const title=clean(b.name);let url=null;
  if(b.group==="verified"){need(b.link===true,"Source-checked board needs link");url=publicReference(b.url)}
  else if(b.link===true)archive_links_omitted++;
  rows.push({key:url?"venue:"+url:"venue:archive:"+title,source:"boards",kind:"venue",title,url,source_group:b.group,source_observed_date:dateOnly(b.checked),status:{verified:"source_checked",reported:"source_unverified",completeness:"source_not_eligible"}[b.group]});
 }
 return {source:"boards",coverage:"bounded_pinned_source",source_rows:doc.boards.length,groups,archive_links_omitted,...dedup(rows)};
}

function serviceName(n){return typeof n==="string"&&/^[A-Za-z0-9._/-]{3,200}$/.test(n)&&n.includes("/")&&!n.split("/").some(x=>!x||x==="."||x==="..")}

function versionOk(v){return typeof v==="string"&&/^[A-Za-z0-9._+-]{1,128}$/.test(v)}

function serviceRef(n,v){return "https://registry.modelcontextprotocol.io/v0.1/servers/"+encodeURIComponent(n)+"/versions/"+encodeURIComponent(v)}

function normalizeMcpPages(pages){
 need(Array.isArray(pages)&&pages.length>=1&&pages.length<=14,"Invalid page count");
 const rows=[];const groups={active:0,deprecated:0,deleted:0,non_latest:0};let source_rows=0;
 for(const p of pages){
  need(p&&Array.isArray(p.servers)&&p.servers.length<=100,"Invalid registry page");source_rows+=p.servers.length;
  for(const entry of p.servers){
   const s=entry&&entry.server,m=entry&&entry._meta&&entry._meta["io.modelcontextprotocol.registry/official"];
   need(s&&m&&typeof m.isLatest==="boolean"&&["active","deprecated","deleted"].includes(m.status),"Unrecognized registry metadata");
   if(!m.isLatest){groups.non_latest++;continue}
   groups[m.status]++;need(serviceName(s.name)&&versionOk(s.version),"Invalid registry identity");
   const transports=Array.isArray(s.remotes)?[...new Set(s.remotes.map(x=>x&&x.type).filter(x=>["streamable-http","sse"].includes(x)))].sort():[];
   if(Array.isArray(s.packages)&&s.packages.length)transports.push("package");
   rows.push({key:"service:"+s.name,source:"mcp",kind:"service",title:clean(s.title||s.name),registry_name:s.name,version:s.version,url:serviceRef(s.name,s.version),status:m.status==="active"?"registry_listed":"registry_"+m.status,source_updated_at:dateTime(m.updatedAt),transports});
  }
 }
 return {source:"mcp",coverage:"bounded_registry_sample",pages:pages.length,source_rows,groups,...dedup(rows)};
}

function validateNormalized(s){
 need(s&&["boards","mcp"].includes(s.source)&&s.coverage===(s.source==="boards"?"bounded_pinned_source":"bounded_registry_sample")&&Array.isArray(s.records)&&s.records.length<=(s.source==="boards"?500:1400),"Invalid normalized snapshot");
 const keys=new Set();
 for(const r of s.records){
  need(r&&r.source===s.source&&typeof r.key==="string"&&!keys.has(r.key)&&clean(r.title)===r.title,"Invalid or duplicate row");keys.add(r.key);
  if(s.source==="boards"){
   need(r.kind==="venue"&&["source_checked","source_unverified","source_not_eligible"].includes(r.status)&&Object.keys(r).every(k=>["key","source","kind","title","url","source_group","source_observed_date","status"].includes(k)),"Unexpected venue metadata");
   need(({verified:"source_checked",reported:"source_unverified",completeness:"source_not_eligible"})[r.source_group]===r.status,"Venue status mismatch");
   need(r.key===(r.status==="source_checked"?"venue:"+publicReference(r.url):"venue:archive:"+r.title),"Venue identity mismatch");
   if(r.status!=="source_checked")need(r.url===null,"Archive link");
   dateOnly(r.source_observed_date);
  }else{
   need(r.kind==="service"&&serviceName(r.registry_name)&&versionOk(r.version)&&r.key==="service:"+r.registry_name&&r.url===serviceRef(r.registry_name,r.version)&&["registry_listed","registry_deprecated","registry_deleted"].includes(r.status),"Unexpected service metadata");
   need(Object.keys(r).every(k=>["key","source","kind","title","registry_name","version","url","status","source_updated_at","transports"].includes(k))&&Array.isArray(r.transports)&&r.transports.length<=3&&new Set(r.transports).size===r.transports.length&&r.transports.every(x=>["streamable-http","sse","package"].includes(x)),"Unexpected service fields");
   dateTime(r.source_updated_at);
  }
 }
 return s;
}

function planChanges(before,after){
 validateNormalized(before);validateNormalized(after);need(before.source===after.source,"Source mismatch");
 const a=new Map(before.records.map(r=>[r.key,r])),b=new Map(after.records.map(r=>[r.key,r]));
 const added=[],changed=[],unchanged=[],not_in_sample=[];
 for(const [key,r] of b){
  if(!a.has(key)){added.push({key,record:r,decision:"review_required"});continue}
  const old=a.get(key);
  if(stable(old)===stable(r))unchanged.push(key);
  else changed.push({key,fields:[...new Set([...Object.keys(old),...Object.keys(r)])].filter(k=>stable(old[k])!==stable(r[k])).sort(),before:old,after:r,decision:"review_required"});
 }
 for(const [key,r] of a)if(!b.has(key))not_in_sample.push({key,previous:r,decision:"retain_previous_pending_review"});
 const byKey=(x,y)=>x.key<y.key?-1:x.key>y.key?1:0;
 added.sort(byKey);changed.sort(byKey);not_in_sample.sort(byKey);unchanged.sort();
 return {format:"synapt-network-change-plan/1",source:before.source,publication:"not_applied",counts:{before:a.size,after:b.size,added:added.length,changed:changed.length,unchanged:unchanged.length,not_in_sample:not_in_sample.length},added,changed,unchanged,not_in_sample,notice:"Review only. Missing rows are retained pending review; upstream statuses do not authorize a live catalog change."};
}
export {normalizeBoards,normalizeMcpPages,validateNormalized,planChanges,stable};
