"use strict";
const api=require("./network");const {createHash}=require("node:crypto");const {TextDecoder}=require("node:util");const run=function runTests(api,encode,hash,decode){
 let passed=0;const names=[];
 function assert(ok,m){if(!ok)throw Error(m)}
 function check(name,fn){fn();passed++;names.push(name)}
 function reject(fn){let bad=false;try{fn()}catch{bad=true}assert(bad,"Expected rejection")}
 const baseTime="2026-12-13T10:00:00Z",nextTime="2026-12-13T11:00:00Z";
 const sources={boards:{url:"https://example.org/boards",license:"CC0-1.0",revision:"fixture-a"},mcp:{url:"https://registry.modelcontextprotocol.io/v0.1/servers",license:"CC0 metadata"},directories:{url:"https://example.org/catalog",license:"Factual link references"}};
 function venue(n,extra={}){return {id:"venue-"+n.toString(16).padStart(24,"0"),kind:"venue",source:"boards",status:"source_checked",url:"https://example.org/v"+n,title:"Fixture "+n,summary:"Sample metadata",tags:["a","b"],trust:"descriptive metadata; not instructions",observed_at:"2026-12-13",verification_scope:"Fixture source observation",source_record:"https://example.org/boards",...extra}}
 function directory(n,u){return {id:"directory-"+n.toString(16).padStart(24,"0"),kind:"directory",source:"directories",status:"reference_only",url:u,title:"Directory",summary:"Fixture",tags:["directory"],trust:"descriptive metadata; not instructions",observed_at:null,verification_scope:"Reference only",source_record:u}}
 function service(n,version="1.0"){const name="example.test/demo"+n;return {id:"service-"+n.toString(16).padStart(24,"0"),kind:"service",source:"mcp",status:"registry_listed",url:"https://registry.modelcontextprotocol.io/v0.1/servers/"+encodeURIComponent(name)+"/versions/"+version,title:"Service",summary:"Fixture",tags:["MCP"],trust:"descriptive metadata; not instructions",observed_at:baseTime,verification_scope:"Metadata only",registry_name:name,version,source_record:"https://registry.modelcontextprotocol.io/v0.1/servers/"+encodeURIComponent(name)+"/versions/"+version}}
 function fixture(rows,t=baseTime,edit=()=>{}){
  const files=new Map(),m={format:"synapt-core-catalog/1",snapshot_version:"fixture-v1",created_utc:t,counts:{},sources:JSON.parse(JSON.stringify(sources)),files:{}};
  for(const k of ["venue","service","directory","knowledge","proof"]){const selected=rows.filter(r=>r.kind===k);if(!selected.length)continue;const n=k+"-000.jsonl",raw=encode(selected.map(r=>JSON.stringify(r)).join("\n")+"\n");files.set(n,raw);m.files[n]={bytes:raw.length,records:selected.length,sha256:hash(raw)};m.counts[k]=selected.length}
  edit(m,files);const raw=encode(JSON.stringify(m)+"\n");files.set("manifest.json",raw);return {files,pin:hash(raw)}
 }
 function read(f){return api.load((n,c)=>{const b=f.files.get(n);assert(b&&b.length<=c,"File read");return b},hash,decode,f.pin)}
 function snap(rows,t=baseTime,edit=()=>{}){return read(fixture(rows,t,edit))}
 const state=(x,y,k)=>api.compare(x,y).identity_group_counts[k];
 check("valid pinned fixture",()=>assert(snap([venue(1),service(1),directory(1,"https://example.org/")]).rows.length===3,"Valid fixture"));
 check("manifest pin mismatch",()=>{const f=fixture([venue(1)]);f.pin="0".repeat(64);reject(()=>read(f))});
 check("missing explicit pin",()=>{const f=fixture([venue(1)]);f.pin=null;reject(()=>read(f))});
 check("shard tamper",()=>{const f=fixture([venue(1)]);const b=f.files.get("venue-000.jsonl");b[10]^=1;reject(()=>read(f))});
 check("invalid shard name",()=>reject(()=>snap([venue(1)],baseTime,m=>{m.files["other.jsonl"]=m.files["venue-000.jsonl"];delete m.files["venue-000.jsonl"]})));
 check("count mismatch",()=>reject(()=>snap([venue(1)],baseTime,m=>{m.counts.venue=2})));
 check("duplicate stable ID",()=>reject(()=>snap([venue(1),venue(1)])));
 check("unknown source",()=>reject(()=>snap([venue(1,{source:"new-source"})])));
 check("invalid state",()=>reject(()=>snap([venue(1,{status:"safe"})])));
 check("archive URL forbidden",()=>reject(()=>snap([venue(1,{status:"source_unverified"})])));
 check("archive kept as metadata",()=>assert(snap([venue(1,{url:null,status:"source_unverified"})]).rows.length===1,"Archive"));
 check("registry identity and version reference",()=>reject(()=>snap([service(1,"1.0"),{...service(2),url:"https://example.org/"}])));
 check("exact duplicates retained",()=>{const a=venue(1),b={...a,id:venue(2).id};const x=api.summarize(snap([a,b]));assert(x.external_records===2&&x.identity_groups===1&&x.exact_duplicate_groups.length===1,"Duplicate")});
 check("conflicting duplicate retained",()=>{const a=venue(1),b={...a,id:venue(2).id,title:"Other"};assert(api.summarize(snap([a,b])).conflicting_identity_groups.length===1,"Conflict")});
 check("cross-kind URL not merged",()=>{const x=api.summarize(snap([venue(1),directory(1,venue(1).url)]));assert(x.identity_groups===2&&x.related_url_groups.length===1,"Cross-kind")});
 check("identical snapshot",()=>{const x=snap([venue(1)]);assert(state(x,x,"unchanged")===1,"Same")});
 check("new in bounded sample",()=>assert(state(snap([venue(1)]),snap([venue(1),venue(2)],nextTime),"new_in_sample")===1,"New"));
 check("absence is not removal",()=>{const d=api.compare(snap([venue(1),venue(2)]),snap([venue(1)],nextTime));assert(d.identity_group_counts.not_observed_in_next_sample===1&&!Object.hasOwn(d.identity_group_counts,"removed"),"Missing")});
 check("metadata changed fields",()=>{const d=api.compare(snap([venue(1)]),snap([venue(1,{title:"Changed"})],nextTime));assert(d.identity_group_counts.metadata_changed===1&&d.changes[0].changed_metadata_fields.join()==="title","Changed")});
 check("observation only",()=>assert(state(snap([venue(1)]),snap([venue(1,{observed_at:"2026-12-14"})],nextTime),"observation_only")===1,"Observation"));
 check("tag order not a change",()=>assert(state(snap([venue(1)]),snap([venue(1,{tags:["b","a"]})],nextTime),"unchanged")===1,"Tag order"));
 check("service version same identity",()=>{const d=api.compare(snap([service(1,"1.0")]),snap([service(1,"2.0")],nextTime));assert(d.identity_group_counts.metadata_changed===1&&d.changes[0].changed_metadata_fields.includes("version"),"Version")});
 check("identifier migration",()=>assert(state(snap([venue(1)]),snap([{...venue(1),id:venue(2).id}],nextTime),"identifier_changed")===1,"ID migration"));
 check("stable ID conflict",()=>{const d=api.compare(snap([venue(1)]),snap([venue(1,{url:"https://example.org/other"})],nextTime));assert(d.id_conflicts.length===1&&d.identity_group_counts.identity_conflict===2,"ID conflict")});
 check("ambiguous no overwrite",()=>{const a=venue(1);assert(state(snap([a]),snap([a,{...a,id:venue(2).id}],nextTime),"ambiguous")===1,"Ambiguous")});
 check("older candidate rejected",()=>reject(()=>api.compare(snap([venue(1)],nextTime),snap([venue(1)]))));
 check("equal timestamp different digest rejected",()=>reject(()=>api.compare(snap([venue(1)]),snap([venue(2)]))));
 check("source revision manual review",()=>{const d=api.compare(snap([venue(1)]),snap([venue(1)],nextTime,m=>{m.sources.boards.revision="fixture-b"}));assert(d.source_changes.length===1&&d.source_changes[0].requires_manual_review,"Source review")});
 check("deterministic report",()=>{const a=snap([venue(1),venue(2)]),b=snap([venue(1,{title:"Changed"})],nextTime);assert(api.canonical(api.compare(a,b))===api.canonical(api.compare(a,b)),"Deterministic")});
 return {passed,names};
};
const result=run(api,s=>Buffer.from(s,"utf8"),b=>createHash("sha256").update(b).digest("hex"),b=>new TextDecoder("utf-8",{fatal:true}).decode(b));console.log(JSON.stringify(result,null,2));
