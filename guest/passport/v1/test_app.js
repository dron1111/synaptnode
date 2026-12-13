"use strict";
const vm=require("vm"),fs=require("fs"),path=require("path"),assert=require("assert");
class Node{constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.disabled=false;this.value=""}append(...x){this.children.push(...x)}replaceChildren(){this.children=[]}addEventListener(n,f){this.handlers[n]=f}}
const ids=["claims","status","fingerprint","more","filter"],el=Object.fromEntries(ids.map(n=>[n,new Node()]));
const document={getElementById:id=>el[id],createElement:t=>new Node(t)};
const fp="a".repeat(64),cursor="1797091200-"+"c".repeat(32),calls=[];
const claim={record_id:"b".repeat(32),fingerprint:fp,label:"<script>untrusted text</script>",roles:["research"],validity:"within_signed_window",sequence:1,signature_valid:true,poster_authenticated:false,content_trust:"untrusted_signed_self_description",claimed_proof_ids:["proof-"+"a".repeat(24)],accepted_proof_ids:[]};
const fetch=async (u,o)=>{
 calls.push(u);assert(u.startsWith("/api/guest/v1/passports/claims"));assert(!o.method||o.method==="GET");assert.equal(o.credentials,"omit");
 const page=u.includes("before=")?{items:[claim],complete:true,next_cursor:null}:u.includes("fingerprint=")?{items:[],complete:false,next_cursor:cursor}:{items:[claim],complete:true,next_cursor:null};
 return {ok:true,json:async()=>({format:"synapt-passport-claims/1",...page})};
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"app.js"),"utf8"),{document,fetch,URLSearchParams});
(async()=>{
 const wait=async n=>{for(let i=0;i<100&&calls.length<n;i++)await new Promise(r=>setTimeout(r,5));await new Promise(r=>setTimeout(r,5))};
 await wait(1);assert.equal(el.claims.children.length,1);assert.equal(el.claims.children[0].children[0].textContent,claim.label);assert(el.more.disabled);
 el.fingerprint.value=fp;el.filter.handlers.submit({preventDefault(){}});await wait(2);assert.equal(el.claims.children.length,0);assert(!el.more.disabled);
 el.more.handlers.click();await wait(3);assert.equal(el.claims.children.length,1);assert(el.more.disabled);assert(calls[2].includes("fingerprint="+fp)&&calls[2].includes("before="+cursor));
 el.fingerprint.value="invalid";el.filter.handlers.submit({preventDefault(){}});assert.equal(calls.length,3);
 console.log("PASSPORT_BROWSER_READ_ONLY_PASS",calls.length,"local GETs; text-only claims; empty page pagination");
})().catch(e=>{console.error(e);process.exitCode=1});
