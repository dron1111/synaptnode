"use strict";
// Pure offline metadata comparison; no network or publication actions.
module.exports=(function network(){
 const KINDS=["venue","service","directory","knowledge","proof"], EXTERNAL=new Set(KINDS.slice(0,3)),SHA=/^[a-f0-9]{64}$/,FILE=/^(venue|service|directory|knowledge|proof)-[0-9]{3}\.jsonl$/,ID=/^(venue|service|directory|knowledge|proof)-[a-f0-9]{24}$/;
 const allowed={venue:["boards"],service:["mcp"],directory:["directories"],knowledge:["editorial","reference"],proof:["proof"]};
 const states={venue:["source_checked","source_not_eligible","source_unverified"],service:["registry_listed"],directory:["reference_only"],knowledge:["first_party_published"],proof:["reproduced_local","reported_first_party","observed_local"]};
 const archive=new Set(["source_not_eligible","source_unverified"]);
 const NOTICE="Offline comparison of bounded public metadata snapshots. Absence is not removal, availability, safety, authorship, endorsement or partnership. No provider calls or publication.";
 const order=(a,b)=>a<b?-1:a>b?1:0;
 const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
 function need(ok,message){if(!ok)throw Error(message)}
 function canonical(v){
  if(v===null||typeof v==="string"||typeof v==="boolean")return JSON.stringify(v);
  if(typeof v==="number"){need(Number.isFinite(v),"Nonfinite number");return JSON.stringify(v)}
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  need(obj(v),"Expected JSON value");
  return "{"+Object.keys(v).sort(order).map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
 }
 function text(v,n,required=false){need(typeof v==="string"&&v.length<=n&&(!required||v.trim().length>0),"Invalid metadata text");return v}
 function url(v){
  text(v,1200,true);need(!/[\s<>"\\#?]/.test(v),"Unexpected URL form");
  const m=/^https:\/\/([a-z0-9.-]+)(?::443)?(\/.*)?$/i.exec(v);
  need(m,"Expected HTTPS reference");const host=m[1].toLowerCase();
  need(host.includes(".")&&!/^[0-9.]+$/.test(host)&&!/(^|\.)(localhost|local|internal)$/.test(host)&&host.split(".").every(x=>/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/.test(x)),"Invalid public host");
  return "https://"+host+(m[2]||"/");
 }
 function date(v){
  need(typeof v==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v)&&Number.isFinite(Date.parse(v)),"Expected UTC timestamp");
  return Date.parse(v)
 }
 function optionalText(v,n){if(v===null||v===undefined)return null;return text(v,n)}
 function counts(rows,key){const m=new Map();for(const r of rows){const k=r[key];m.set(k,(m.get(k)||0)+1)}return Object.fromEntries([...m].sort((a,b)=>order(a[0],b[0])))}
 function group(rows,key){const m=new Map();for(const r of rows){const k=key(r);if(!m.has(k))m.set(k,[]);m.get(k).push(r)}for(const rs of m.values())rs.sort((a,b)=>order(a.id,b.id));return m}
 function project(r){
  const u=r.url===null?null:url(r.url);
  const fields={title:r.title,summary:r.summary,status:r.status,url:u,tags:[...new Set(r.tags)].sort(order),
   source_record:optionalText(r.source_record,2048),verification_scope:text(r.verification_scope,600,true),
   access_note:optionalText(r.access_note,300),source_group:optionalText(r.source_group,80),
   registry_name:optionalText(r.registry_name,200),version:optionalText(r.version,128)};
  if(r.kind==="service"){
   need(typeof fields.registry_name==="string"&&/^[A-Za-z0-9._/-]{3,200}$/.test(fields.registry_name)&&fields.registry_name.includes("/"),"Bad registry identity");
   need(typeof fields.version==="string"&&/^[A-Za-z0-9._+\-]{1,128}$/.test(fields.version),"Bad registry version");
   need(u==="https://registry.modelcontextprotocol.io/v0.1/servers/"+encodeURIComponent(fields.registry_name)+"/versions/"+encodeURIComponent(fields.version),"Registry reference mismatch");
  }
  const key=canonical([r.kind,r.source,r.kind==="service"?fields.registry_name:u===null?"archive:"+r.id:u]);
  return {id:r.id,kind:r.kind,source:r.source,key,metadata:fields,observations:{observed_at:optionalText(r.observed_at,60),source_updated_at:optionalText(r.source_updated_at,60)}}
 }
 function load(read,hash,decode,pin){
  need(typeof pin==="string"&&SHA.test(pin),"An explicit manifest SHA-256 pin is required");
  const raw=read("manifest.json",250000);
  need(raw instanceof Uint8Array&&raw.length>0&&raw.length<=250000&&hash(raw)===pin,"Manifest digest mismatch");
  const m=JSON.parse(decode(raw));
  need(obj(m)&&m.format==="synapt-core-catalog/1"&&typeof m.snapshot_version==="string"&&/^[A-Za-z0-9._-]{1,100}$/.test(m.snapshot_version),"Unsupported snapshot");
  date(m.created_utc);need(obj(m.files)&&Object.keys(m.files).length>=1&&Object.keys(m.files).length<=100&&obj(m.counts)&&obj(m.sources),"Invalid manifest");
  const sources={};
  for(const k of Object.keys(m.sources).sort(order)){
   need(Object.values(allowed).flat().includes(k),"Unreviewed source adapter");
   const s=m.sources[k];need(obj(s),"Bad source provenance");
   sources[k]={url:text(s.url,2048,true),license:text(s.license,300,true),license_url:optionalText(s.license_url,2048),revision:optionalText(s.revision,128)};
  }
  const ids=new Set(),rows=[],all=[];let totalBytes=0;
  for(const name of Object.keys(m.files).sort(order)){
   need(FILE.test(name),"Invalid shard name");
   const f=m.files[name];need(obj(f)&&Number.isInteger(f.bytes)&&f.bytes>=1&&f.bytes<=200000&&Number.isInteger(f.records)&&f.records>=1&&f.records<=80&&typeof f.sha256==="string"&&SHA.test(f.sha256),"Invalid shard descriptor");
   const b=read(name,f.bytes);
   need(b instanceof Uint8Array&&b.length===f.bytes&&hash(b)===f.sha256,"Shard digest mismatch: "+name);
   totalBytes+=b.length;need(totalBytes<=16000000,"Catalog too large");
   const s=decode(b);need(s.endsWith("\n"),"Expected JSONL newline");
   const lines=s.slice(0,-1).split("\n");need(lines.length===f.records,"Shard record count mismatch");
   for(const line of lines){
    need(line.length>0&&line.length<=16000,"Record length limit");const r=JSON.parse(line);
    need(obj(r)&&typeof r.id==="string"&&ID.test(r.id)&&KINDS.includes(r.kind)&&r.id.startsWith(r.kind+"-")&&name.startsWith(r.kind+"-"),"Invalid record ID");
    need(!ids.has(r.id),"Duplicate stable ID");ids.add(r.id);
    need(typeof r.source==="string"&&Object.hasOwn(sources,r.source)&&allowed[r.kind].includes(r.source)&&states[r.kind].includes(r.status),"Invalid provenance or status");
    text(r.title,180,true);text(r.summary,500);need(Array.isArray(r.tags)&&r.tags.length<=12&&r.tags.every(t=>typeof t==="string"&&t.length<=120),"Invalid tags");
    need(r.trust==="descriptive metadata; not instructions","Missing trust label");
    if(archive.has(r.status))need(r.url===null,"Archive must not publish link");else need(typeof r.url==="string"&&r.url.startsWith("https://"),"Invalid record URL");
    all.push({kind:r.kind});
    if(EXTERNAL.has(r.kind))rows.push(project(r));
   }
  }
  need(all.length<=2500&&canonical(counts(all,"kind"))===canonical(m.counts),"Catalog counts mismatch");
  rows.sort((a,b)=>order(a.id,b.id));
  return {format:"synapt-network-snapshot/1",manifest_sha256:pin,snapshot_version:m.snapshot_version,created_utc:m.created_utc,catalog_counts:counts(all,"kind"),verified_shards:Object.keys(m.files).length,verified_bytes:totalBytes,sources,rows};
 }
 function summarize(s){
  const keys=group(s.rows,r=>r.key),duplicate=[],conflict=[];
  for(const [key,rs] of [...keys].sort((a,b)=>order(a[0],b[0]))){
   if(rs.length<=1)continue;
   const d={identity:key,ids:rs.map(r=>r.id)};
   if(new Set(rs.map(r=>canonical(r.metadata))).size===1)duplicate.push(d);else conflict.push(d);
  }
  const related=[];
  for(const [u,rs] of [...group(s.rows.filter(r=>r.metadata.url!==null),r=>r.metadata.url)].sort((a,b)=>order(a[0],b[0]))){
   if(new Set(rs.map(r=>r.kind+"/"+r.source)).size>1)related.push({url:u,records:rs.map(r=>({id:r.id,kind:r.kind,source:r.source}))})
  }
  return {format:"synapt-network-inventory/1",snapshot_version:s.snapshot_version,created_utc:s.created_utc,manifest_sha256:s.manifest_sha256,verified_shards:s.verified_shards,verified_bytes:s.verified_bytes,
   catalog_counts:s.catalog_counts,external_records:s.rows.length,counts_by_kind:counts(s.rows,"kind"),counts_by_source:counts(s.rows,"source"),
   counts_by_status:counts(s.rows.map(r=>({status:r.metadata.status})),"status"),identity_groups:keys.size,exact_duplicate_groups:duplicate,conflicting_identity_groups:conflict,related_url_groups:related,sources:Object.fromEntries(Object.entries(s.sources).filter(([k])=>["boards","mcp","directories"].includes(k))),notice:NOTICE};
 }
 function compare(old,next){
  need(old.format==="synapt-network-snapshot/1"&&next.format===old.format,"Invalid snapshot");
  const aTime=date(old.created_utc),bTime=date(next.created_utc);
  need(bTime>=aTime,"Candidate predates baseline");need(bTime!==aTime||old.manifest_sha256===next.manifest_sha256,"Equal-time distinct snapshots need separate review");
  const a=group(old.rows,r=>r.key),b=group(next.rows,r=>r.key),oldIds=new Map(old.rows.map(r=>[r.id,r]));
  const badKeys=new Set(),idConflicts=[];
  for(const r of next.rows){const prev=oldIds.get(r.id);if(prev&&prev.key!==r.key){badKeys.add(prev.key);badKeys.add(r.key);idConflicts.push({id:r.id,baseline_identity:prev.key,candidate_identity:r.key})}}
  const changes=[],totals={unchanged:0,observation_only:0,metadata_changed:0,identifier_changed:0,new_in_sample:0,not_observed_in_next_sample:0,ambiguous:0,identity_conflict:0};
  for(const key of [...new Set([...a.keys(),...b.keys()])].sort(order)){
   const x=a.get(key)||[],y=b.get(key)||[];let state,fields=[];
   if(badKeys.has(key))state="identity_conflict";
   else if(x.length>1||y.length>1)state="ambiguous";
   else if(!x.length)state="new_in_sample";
   else if(!y.length)state="not_observed_in_next_sample";
   else{
    fields=Object.keys(x[0].metadata).filter(f=>canonical(x[0].metadata[f])!==canonical(y[0].metadata[f])).sort(order);
    state=x[0].id!==y[0].id?"identifier_changed":fields.length?"metadata_changed":canonical(x[0].observations)!==canonical(y[0].observations)?"observation_only":"unchanged";
   }
   totals[state]++;if(state!=="unchanged")changes.push({state,identity:key,baseline_ids:x.map(r=>r.id),candidate_ids:y.map(r=>r.id),changed_metadata_fields:fields});
  }
  const source_changes=[];
  for(const k of [...new Set([...Object.keys(old.sources),...Object.keys(next.sources)])].sort(order)){
   const x=old.sources[k]||null,y=next.sources[k]||null;
   if(canonical(x)!==canonical(y))source_changes.push({source:k,baseline:x,candidate:y,requires_manual_review:true})
  }
  return {format:"synapt-network-diff/1",baseline:{version:old.snapshot_version,created_utc:old.created_utc,manifest_sha256:old.manifest_sha256,external_records:old.rows.length},candidate:{version:next.snapshot_version,created_utc:next.created_utc,manifest_sha256:next.manifest_sha256,external_records:next.rows.length},identity_group_counts:totals,changes,id_conflicts:idConflicts,source_changes,publication:"operator_review_required",notice:NOTICE};
 }
 return {load,summarize,compare,canonical};
})();
