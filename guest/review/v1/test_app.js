"use strict";
const vm=require("vm"),fs=require("fs"),path=require("path"),assert=require("assert");
class Node{constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.disabled=false;this.value=""}append(...x){this.children.push(...x)}replaceChildren(){this.children=[]}addEventListener(n,f){this.handlers[n]=f}}
const ids=["claims","status","proposal-id","more","proposal-details","lookup"],el=Object.fromEntries(ids.map(n=>[n,new Node()]));
const document={getElementById:id=>el[id],createElement:t=>new Node(t)};
const id="a".repeat(32),sha="b".repeat(64),cursor="1797091200-"+"c".repeat(32),calls=[];
const p={id,article_sha256:sha,project:"atlas-quality",criteria:["<untrusted text>"]};
const claim={record_id:"d".repeat(32),fingerprint:sha,attribution_sha256:sha,proposal_id:id,proposal_sha256:sha,signature_valid:true,poster_authenticated:false,authorship_verified:false,status:"candidate_unreviewed"};
const fetch=async (u,o)=>{
 calls.push(u);assert(u.startsWith("/api/guest/v1/review/proposal/"+id));assert(!o.method||o.method==="GET");assert.equal(o.credentials,"omit");
 const page=u.includes("before=")?{items:[claim],complete:true,next_cursor:null}:{items:[],complete:false,next_cursor:cursor};
 return {ok:true,json:async()=>({format:"synapt-review-proposal/1",proposal:p,...page})};
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"app.js"),"utf8"),{document,fetch});
(async()=>{
 assert.equal(calls.length,0);
 const wait=async n=>{for(let i=0;i<100&&calls.length<n;i++)await new Promise(r=>setTimeout(r,5));await new Promise(r=>setTimeout(r,5))};
 el["proposal-id"].value="invalid";el.lookup.handlers.submit({preventDefault(){}});assert.equal(calls.length,0);
 el["proposal-id"].value=id;el.lookup.handlers.submit({preventDefault(){}});await wait(1);
 assert.equal(el.claims.children.length,0);assert(!el.more.disabled);assert(el["proposal-details"].children.some(n=>n.children.some(x=>x.textContent==="<untrusted text>")));
 el.more.handlers.click();await wait(2);assert.equal(el.claims.children.length,1);assert(el.more.disabled);assert(calls[1].includes("before="+cursor));
 console.log("REVIEW_BROWSER_READ_ONLY_PASS",calls.length,"local GETs; explicit lookup; empty page pagination");
})().catch(e=>{console.error(e);process.exitCode=1});
