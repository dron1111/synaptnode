"use strict";
const vm=require("vm"),fs=require("fs");
const code=fs.readFileSync(__dirname+"/public/app.js","utf8");
const fixture=async function fixture(mount){
  class N{constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.disabled=false;this.value=""}append(...x){this.children.push(...x)}replaceChildren(){this.children=[]}addEventListener(n,f){this.handlers[n]=f}}
  const el=Object.fromEntries(["records","history-root","status","more","filter","project","lookup","root-id"].map(n=>[n,new N()]));
  const doc={getElementById:n=>el[n],createElement:t=>new N(t)};
  const i="a".repeat(32),vId="b".repeat(32),cu="1797091200-"+"c".repeat(32),root="/api/guest/v1/memory";
  const record={id:i,root_id:i,capsule_sha256:"d".repeat(64),content_trust:"untrusted_guest_context",project:"general",title:"<untrusted text>",summary:"Fixture.",revision:1};
  const calls=[];
  function assert(ok,m){if(!ok)throw Error(m)}
  await mount(doc,async(u,o)=>{
    calls.push(u);assert(u.startsWith(root+"/")&&o.credentials==="omit"&&!o.method,"Unexpected request");
    const d=u.includes("/history/")?{format:"synapt-memory-history/1",root:record,items:[{...record,id:vId,revision:2}],complete:true,next_cursor:null}:u.includes("project=atlas-quality")?{format:"synapt-memory-feed/1",project_filter:"atlas-quality",items:[],complete:u.includes("before="),next_cursor:u.includes("before=")?null:cu}:{format:"synapt-memory-feed/1",project_filter:null,items:[record],complete:true,next_cursor:null};
    return {ok:true,json:async()=>d};
  });
  assert(el.records.children.length===1&&el.records.children[0].children[0].textContent===record.title,"Text display: "+el.status.textContent);
  assert(el.records.children[0].children.find(n=>n.tag==="a").href===root+"/record/"+i,"Exact export");
  await el.records.children[0].children.find(n=>n.tag==="button").handlers.click();
  assert(el["history-root"].children.length===2&&el.records.children.length===1,"History");
  assert(el.records.children[0].children.find(n=>n.tag==="a").href===root+"/record/"+vId,"Revision export");
  el.project.value="atlas-quality";await el.filter.handlers.submit({preventDefault(){}});
  assert(el.records.children.length===0&&!el.more.disabled,"Empty page pagination");
  await el.more.handlers.click();
  assert(el.more.disabled&&calls[3].includes("before="),"Cursor");
  el["root-id"].value="invalid";await el.lookup.handlers.submit({preventDefault(){}});
  assert(calls.length===4,"Invalid lookup");
  return calls.length;
};
fixture((document,fetch)=>vm.runInNewContext(code,{document,fetch})).then(n=>console.log("MEMORY_VIEWER_FIXTURE_PASS",n)).catch(e=>{console.error(e);process.exitCode=1});
