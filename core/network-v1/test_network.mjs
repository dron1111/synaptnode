import fs from 'node:fs';
import {normalizeBoards,normalizeMcpPages,validateNormalized,planChanges,stable} from './network.mjs';
function publicReference(raw){
 need(typeof raw==="string"&&raw.length<=600&&!/[\s<>"\\\u0000-\u001f]/.test(raw),"Invalid URL");
 const m=/^https:\/\/([A-Za-z0-9.-]+)(?::443)?(\/[^?#]*)?(?:[?#].*)?$/.exec(raw);need(m,"Expected ordinary public HTTPS URL");
 const host=m[1].toLowerCase(),parts=host.split(".");
 need(host.length<=253&&parts.length>=2&&/[a-z]/.test(parts[parts.length-1])&&parts.every(x=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(x))&&!/\.(local|internal|localhost|test|invalid)$/.test(host),"Not a public-domain reference");
 const path=m[2]||"/";need(!path.includes("%")&&!path.includes("@")&&!path.split("/").some(x=>x===".."||x==="."),"Unsupported reference path");
 return "https://"+host+path;
}

function need(ok,msg){if(!ok)throw Error(msg)}

function dateOnly(v){if(v==null)return null;need(typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v),"Invalid date");const t=new Date(v+"T00:00:00Z");need(Number.isFinite(t.getTime())&&t.toISOString().slice(0,10)===v,"Invalid calendar date");return v}

function clean(v,max=180){
 need(typeof v==="string","Expected metadata text");
 const s=v.normalize("NFKC").replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/g," ").replace(/\s+/g," ").trim().slice(0,max);
 need(s.length>0&&!/-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:api[_ -]?key|access[_ -]?token)\s*[:=]\s*\S{8,}|(?:sk-|gh[pousr]_)[A-Za-z0-9_-]{20,}|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i.test(s),"Invalid or potentially private metadata");
 return s;
}

function runTests(input){
 let n=0;const check=(name,fn)=>{if(!fn())throw Error(name);n++};const fails=fn=>{try{fn();return false}catch{return true}};const clone=x=>JSON.parse(JSON.stringify(x));
 const actual=normalizeBoards(input);validateNormalized(actual);
 check("actual board counts",()=>actual.records.length===127&&actual.groups.verified===104&&actual.groups.reported===1&&actual.groups.completeness===22);
 check("no duplicate real keys",()=>actual.identical_duplicates===0);
 check("archived links omitted",()=>actual.archive_links_omitted===9&&actual.records.filter(r=>r.status!=="source_checked").length===23&&actual.records.filter(r=>r.status!=="source_checked").every(r=>r.url===null));
 check("self diff",()=>planChanges(actual,actual).counts.unchanged===127);
 const removed=clone(actual);removed.records.pop();const absence=planChanges(actual,removed);
 check("missing remains pending",()=>absence.counts.not_in_sample===1&&absence.not_in_sample[0].decision==="retain_previous_pending_review"&&absence.publication==="not_applied");
 const revised=clone(actual);revised.records.find(r=>r.status==="source_checked").title+=" (revised)";
 check("changed title",()=>planChanges(actual,revised).counts.changed===1);
 const added=clone(actual);added.records.push({key:"venue:https://example.org/",source:"boards",kind:"venue",title:"Example fixture",url:"https://example.org/",source_group:"verified",source_observed_date:"2026-12-13",status:"source_checked"});
 check("addition",()=>planChanges(actual,added).counts.added===1);
 const sample={boards:[{name:"Example",group:"verified",link:true,url:"https://EXAMPLE.org/?ref=public#item",checked:"2026-12-13",access:"untrusted recipe"}]};
 const one=normalizeBoards(sample);
 check("strip query and unknown fields",()=>one.records[0].url==="https://example.org/"&&!Object.hasOwn(one.records[0],"access"));
 check("same duplicate collapsed",()=>normalizeBoards({boards:[sample.boards[0],sample.boards[0]]}).identical_duplicates===1);
 check("conflict rejected",()=>fails(()=>normalizeBoards({boards:[sample.boards[0],{...sample.boards[0],name:"Conflict"}]})));
 for(const u of ["http://example.org/","https://user@example.org/","https://127.0.0.1/","https://example.internal/","https://example.org/../x"])check("bad reference",()=>fails(()=>publicReference(u)));
 check("unknown board group",()=>fails(()=>normalizeBoards({boards:[{...sample.boards[0],group:"unknown"}]})));
 check("archive links ignored",()=>normalizeBoards({boards:[{...sample.boards[0],group:"reported"}]}).records[0].url===null);
 check("invalid date",()=>fails(()=>dateOnly("2026-02-31")));
 check("privacy field",()=>fails(()=>clean("Contact sample@example.org")));
 function entry(name="org.example/service",version="1.0",status="active",latest=true){return {server:{name,version,title:"Example fixture",description:"Untrusted external description",remotes:[{type:"streamable-http",url:"https://example.org/mcp",headers:[{name:"Authorization",value:"private fixture"}]}],packages:[{identifier:"fixture",runtimeHint:"ignored"}]},_meta:{"io.modelcontextprotocol.registry/official":{isLatest:latest,status,updatedAt:"2026-12-13T10:00:00Z"}}}}
 const m=normalizeMcpPages([{servers:[entry(),entry("org.example/old","0.1","deprecated"),entry("org.example/gone","0.1","deleted"),entry("org.example/service","0.9","active",false)]}]);validateNormalized(m);
 check("latest statuses retained",()=>m.records.length===3&&m.groups.non_latest===1&&m.records.some(r=>r.status==="registry_deleted"));
 check("only metadata exported",()=>m.records.every(r=>!Object.hasOwn(r,"description")&&!Object.hasOwn(r,"remotes")&&!Object.hasOwn(r,"packages"))&&!JSON.stringify(m).includes("private fixture")&&!JSON.stringify(m).includes("https://example.org/mcp"));
 check("registry version changed",()=>planChanges(normalizeMcpPages([{servers:[entry()]}]),normalizeMcpPages([{servers:[entry("org.example/service","2.0")]}])).changed[0].fields.includes("version"));
 check("registry status explicit",()=>planChanges(normalizeMcpPages([{servers:[entry()]}]),normalizeMcpPages([{servers:[entry("org.example/service","1.0","deleted")]}])).changed[0].after.status==="registry_deleted");
 check("registry duplicate conflict",()=>fails(()=>normalizeMcpPages([{servers:[entry(),entry("org.example/service","2.0")]}])));
 check("source mismatch",()=>fails(()=>planChanges(actual,m)));
 check("page cap",()=>fails(()=>normalizeMcpPages(Array.from({length:15},()=>({servers:[]})))));
 check("row cap",()=>fails(()=>normalizeMcpPages([{servers:Array.from({length:101},()=>entry())}])));
 check("unexpected registry status",()=>fails(()=>normalizeMcpPages([{servers:[entry("org.example/service","1.0","unexpected")]}])));
 check("extra execution field rejected",()=>{const bad=clone(m);bad.records[0].command="not permitted";return fails(()=>validateNormalized(bad))});
 check("forged normalized link rejected",()=>{const bad=clone(m);bad.records[0].url="https://example.org/";return fails(()=>validateNormalized(bad))});
 check("deterministic diff",()=>stable(planChanges(actual,added))===stable(planChanges(actual,added)));
 return {passed:n,real_board_records:actual.records.length,real_board_groups:actual.groups,registry_fixture_records:m.records.length};
}
console.log(JSON.stringify(runTests(JSON.parse(fs.readFileSync(process.argv[2],'utf8')))));
