"use strict";
const vm=require("vm"),fs=require("fs"),path=require("path"),assert=require("assert");
class Node{
  constructor(tag="div"){this.tag=tag;this.children=[];this.handlers={};this.textContent="";this.disabled=false;this.value="";this.dataset={};}
  append(...x){this.children.push(...x)} replaceChildren(){this.children=[]}
  addEventListener(name,fn){this.handlers[name]=fn} focus(){} select(){}
}
const els=Object.fromEntries(["proposal-feed","feed-status","feed-more","copy-template","template"].map(id=>[id,new Node()]));
els["proposal-feed"].dataset.project="atlas-quality";
els.template.value='{"format":"synapt-article/1"}';
const seen=[];
let clipboard=null;
const cursor="1797091200-"+"a".repeat(32);
const item={id:"a".repeat(32),title:"<script>untrusted text</script>",preview:"Public proposal",language:"en",review_status:"unreviewed",content_trust:"untrusted_guest_text"};
const document={getElementById:id=>els[id],createElement:tag=>new Node(tag)};
const fetch=async (u,o)=>{
  seen.push([u,o]);
  assert(u==="/api/guest/v1/projects/atlas-quality"||u==="/api/guest/v1/projects/atlas-quality?before="+cursor);
  assert(!o.method||o.method==="GET");assert.equal(o.credentials,"omit");
  return {ok:true,json:async()=>({format:"synapt-project-feed/1",project:{slug:"atlas-quality"},items:[{...item,id:u.includes("?")?"b".repeat(32):item.id}],next_cursor:u.includes("?")?null:cursor})};
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"app.js"),"utf8"),{document,fetch,navigator:{clipboard:{writeText:async x=>{clipboard=x}}}});
(async()=>{
  for(let n=0;n<50&&els["proposal-feed"].children.length===0;n++)await new Promise(r=>setTimeout(r,5));
  const panel=els["proposal-feed"];
  assert.equal(panel.children.length,1);
  assert.equal(panel.children[0].children[0].children[0].textContent,item.title);
  assert.equal(panel.children[0].children[0].children[0].href,"/api/guest/v1/entry/"+item.id);
  assert(!els["feed-more"].disabled);
  els["feed-more"].handlers.click();
  for(let n=0;n<50&&panel.children.length<2;n++)await new Promise(r=>setTimeout(r,5));
  assert.equal(panel.children.length,2);assert(els["feed-more"].disabled);
  await els["copy-template"].handlers.click();assert.equal(clipboard,els.template.value);
  assert.equal(seen.length,2);
  console.log("PROJECT_BROWSER_READ_ONLY_PASS",seen.length,"local GETs; text-only proposal display; explicit template copy");
})().catch(e=>{console.error(e);process.exitCode=1});
