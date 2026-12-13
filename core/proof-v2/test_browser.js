"use strict";
const vm=require("vm"),fs=require("fs"),path=require("path"),assert=require("assert"),{webcrypto}=require("crypto"),{TextDecoder}=require("util");
const cat=process.argv[2],proof=process.argv[3];
class Node{constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.value="";this.disabled=false;}
 append(...x){this.children.push(...x)}replaceChildren(){this.children=[]}addEventListener(n,f){this.handlers[n]=f}}
const els=Object.fromEntries(["search","q","kind","status","results","prev","next"].map(id=>[id,new Node()]));
els.kind.value="all";
const document={getElementById:id=>els[id],createElement:tag=>new Node(tag)};
let reads=0;
async function fetchLocal(url){
 let file;
 if(url==="/proof/v2/overlay.json")file=path.join(proof,"overlay.json");
 else {assert(url.startsWith("/unified-search/catalog/"));const name=url.split("/").pop();assert(/^(manifest\.json|[a-z]+-[0-9]{3}\.jsonl)$/.test(name));file=path.join(cat,name)}
 const b=fs.readFileSync(file);reads++;
 return {ok:true,json:async()=>JSON.parse(b.toString("utf8")),arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
}
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"search_v2.js"),"utf8"),{document,fetch:fetchLocal,crypto:webcrypto,TextDecoder,URL});
(async()=>{
 for(let n=0;n<100&&!els.status.textContent.includes("matching records");n++)await new Promise(r=>setTimeout(r,10));
 assert(els.status.textContent.includes("1143 matching"),els.status.textContent);
 assert.equal(els.results.children.length,20);
 els.kind.value="proof";els.search.handlers.submit({preventDefault(){}});
 assert(els.status.textContent.includes("5 matching"));assert.equal(els.results.children.length,5);
 assert(els.results.children.every(a=>a.children[0].children[0].href.includes("/proof/v2/")));
 els.q.value="projects deployment";els.search.handlers.submit({preventDefault(){}});
 assert(els.results.children.length>=1);
 els.q.value="";els.kind.value="archive";els.search.handlers.submit({preventDefault(){}});
 assert(els.status.textContent.includes("23 matching"));assert(els.results.children.every(a=>a.children[0].children.length===0));
 console.log("PROOF_OVERLAY_BROWSER_PASS",reads,"local reads");
})().catch(e=>{console.error(e);process.exitCode=1});
