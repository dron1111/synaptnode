"use strict";
(() => {
  const base="/unified-search/catalog/", el=id=>document.getElementById(id);
  const archived=new Set(["source_unverified","source_not_eligible"]);
  const norm=s=>String(s??"").normalize("NFKC").toLowerCase();
  let rows=[], matches=[], offset=0, ready=false;
  async function load(){
    const m=await fetch(base+"manifest.json",{credentials:"omit"}).then(r=>{if(!r.ok)throw Error("manifest");return r.json()});
    const names=Object.keys(m.files).sort();
    if(m.format!=="synapt-core-catalog/1"||names.length>100)throw Error("invalid manifest");
    for(const n of names){
      if(!/^(venue|service|directory|knowledge|proof)-[0-9]{3}\.jsonl$/.test(n))throw Error("invalid shard");
      const r=await fetch(base+n,{credentials:"omit"});if(!r.ok)throw Error("shard");
      const raw=await r.arrayBuffer();
      if(raw.byteLength!==m.files[n].bytes||raw.byteLength>200000)throw Error("shard size");
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",raw))).map(b=>b.toString(16).padStart(2,"0")).join("");
      if(digest!==m.files[n].sha256)throw Error("shard integrity");
      const part=new TextDecoder("utf-8",{fatal:true}).decode(raw).trim().split("\n").map(JSON.parse);
      if(part.length!==m.files[n].records)throw Error("shard count");
      rows.push(...part);
    }
    if(new Set(rows.map(r=>r.id)).size!==rows.length||rows.length>2500)throw Error("catalog count");
    const resp=await fetch("/proof/v2/overlay.json",{credentials:"omit"});
    if(!resp.ok)throw Error("proof overlay unavailable");
    const bytes=await resp.arrayBuffer();
    if(bytes.byteLength>300000)throw Error("proof overlay size");
    const pin=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(b=>b.toString(16).padStart(2,"0")).join("");
    if(pin!=="408ff94dd345143a2ffa3ba370a69811b704adcfceba131578f6ccab40a5c05f")throw Error("proof overlay integrity");
    const proof=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
    if(proof.format!=="synapt-proof-overlay/1"||proof.version!=="2026-12-13-proof-v2"||!Array.isArray(proof.records)||proof.records.length!==5)throw Error("proof overlay shape");
    const oldProof=new Set(rows.filter(r=>r.kind==="proof").map(r=>r.id));
    const newProof=new Set(proof.records.map(r=>r.id));
    if(newProof.size!==5||[...oldProof].some(id=>!newProof.has(id)))throw Error("proof overlay identity");
    for(const r of proof.records){
      if(r.kind!=="proof"||!/^proof-[a-f0-9]{24}$/.test(r.id)||!Number.isInteger(r.proof_revision)||r.proof_revision<1||!/^https:\/\/synaptnode\.com\/proof\/v2\/[a-z0-9-]+\/v[0-9]+\/$/.test(r.url))throw Error("proof overlay record");
    }
    rows=rows.filter(r=>r.kind!=="proof").concat(proof.records);
    if(new Set(rows.map(r=>r.id)).size!==rows.length)throw Error("duplicate combined record");
    ready=true;find();
  }
  function find(){
    if(!ready)return;
    const terms=Array.from(new Set(norm(el("q").value.trim()).split(/\s+/).filter(Boolean)));
    const kind=el("kind").value;offset=0;
    if(terms.length>12){el("status").textContent="Use at most 12 terms.";el("results").replaceChildren();return;}
    matches=rows.map(r=>{
      if(kind==="archive"?!archived.has(r.status):archived.has(r.status)||(kind!=="all"&&r.kind!==kind))return null;
      const title=norm(r.title),summary=norm(r.summary),tags=norm((r.tags||[]).join(" ")),extra=norm([r.registry_name,r.editorial_slug,r.status,r.access_note].join(" "));
      const hay=[title,summary,tags,extra].join("\n");if(!terms.every(t=>hay.includes(t)))return null;
      const score=terms.reduce((s,t)=>s+5*Number(title.includes(t))+3*Number(tags.includes(t))+2*Number(summary.includes(t))+1,0)+(terms.length&&terms.join(" ")===title?10:0);
      return {r,score};
    }).filter(Boolean).sort((a,b)=>b.score-a.score||a.r.id.localeCompare(b.r.id));
    draw();
  }
  function draw(){
    el("results").replaceChildren();
    el("status").textContent=matches.length+" matching records (Core V1 + Proof V2)";
    for(const {r} of matches.slice(offset,offset+20)){
      const a=document.createElement("article"),h=document.createElement("h2");
      let u=null;try{u=r.url?new URL(r.url):null}catch{}
      if(u&&u.protocol==="https:"&&!u.username&&!u.password){const link=document.createElement("a");link.href=u.href;link.rel="noopener noreferrer";link.textContent=r.title;h.append(link)}else h.textContent=r.title;
      const p=document.createElement("p");p.textContent=r.summary;
      const note=document.createElement("p");note.className="muted";note.textContent=[r.kind,r.status,r.observed_at||"no observation date",r.source,r.verification_scope].join(" · ");
      a.append(h,p,note);el("results").append(a);
    }
    el("prev").disabled=offset===0;el("next").disabled=offset+20>=matches.length;
  }
  el("search").addEventListener("submit",e=>{e.preventDefault();find()});
  el("prev").addEventListener("click",()=>{offset=Math.max(0,offset-20);draw()});
  el("next").addEventListener("click",()=>{if(offset+20<matches.length){offset+=20;draw()}});
  load().catch(()=>{el("status").textContent="Catalog validation failed. Use the public manifest for details.";});
})();
