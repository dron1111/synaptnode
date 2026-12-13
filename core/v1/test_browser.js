"use strict";
const vm=require("vm"),fs=require("fs"),path=require("path"),assert=require("assert"),{webcrypto}=require("crypto"),{TextDecoder}=require("util");
const root=__dirname;
class Node{constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.value="";this.disabled=false;}
  append(...x){this.children.push(...x)} replaceChildren(){this.children=[]}
  addEventListener(name,fn){this.handlers[name]=fn}}
const els=Object.fromEntries(["search","q","kind","status","results","prev","next"].map(id=>[id,new Node()]));
els.kind.value="all";
const document={getElementById:id=>els[id],createElement:tag=>new Node(tag)};
let reads=0;
async function fetchLocal(url){
  assert(url.startsWith("/unified-search/catalog/"));
  const file=path.join(root,"public",url.replace(/^\//,""));
  const bytes=fs.readFileSync(file);reads++;
  return {ok:true,json:async()=>JSON.parse(bytes.toString("utf8")),arrayBuffer:async()=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)};
}
const context={document,fetch:fetchLocal,crypto:webcrypto,TextDecoder,URL};
vm.runInNewContext(fs.readFileSync(path.join(root,"public/unified-search/search.js"),"utf8"),context);
(async()=>{
 for(let n=0;n<100&&!els.status.textContent.includes("matching snapshot records");n++)await new Promise(r=>setTimeout(r,20));
 assert(els.status.textContent.includes("1141 matching"),els.status.textContent);
 assert.equal(els.results.children.length,20);
 assert(!els.next.disabled);
 els.next.handlers.click();assert.equal(els.results.children.length,20);assert(!els.prev.disabled);
 els.q.value="citation";els.kind.value="proof";els.search.handlers.submit({preventDefault(){}});
 assert(els.results.children.length>=1);
 assert(els.results.children.some(a=>a.children[0].children.some(l=>l.href.includes("synaptnode.com/proof/"))));
 els.q.value="";els.kind.value="archive";els.search.handlers.submit({preventDefault(){}});
 assert(els.status.textContent.includes("23 matching"));assert(els.results.children.every(a=>a.children[0].children.length===0));
 console.log("BROWSER_SCRIPT_DOM_ACCEPTANCE_PASS",reads,"local reads only");
})().catch(e=>{console.error(e);process.exitCode=1});
