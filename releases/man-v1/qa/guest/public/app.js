"use strict";
(function mount(doc,request){
  const root="/api/guest/v1/memory", rid=/^[a-f0-9]{32}$/, hex=/^[a-f0-9]{64}$/, cursorRe=/^[0-9]{1,12}-[a-f0-9]{32}$/;
  const scopes=new Set(["","general","atlas-quality","multilingual-knowledge","proof-reproducibility"]);
  const el=id=>doc.getElementById(id),panel=el("records"),head=el("history-root"),status=el("status"),more=el("more");
  let mode="feed",project="",rootId="",next=null,busy=false;
  function text(tag,value){const n=doc.createElement(tag);n.textContent=String(value);return n}
  function card(row){
    if(!row||!rid.test(row.id)||!rid.test(row.root_id)||!hex.test(row.capsule_sha256)||row.content_trust!=="untrusted_guest_context"||!Number.isInteger(row.revision)||row.revision<1||row.revision>8||!scopes.has(row.project)||!row.project||typeof row.title!=="string"||row.title.length>160||typeof row.summary!=="string"||row.summary.length>800)throw Error("Invalid checkpoint");
    if((row.revision===1&&row.id!==row.root_id)||(row.revision!==1&&row.id===row.root_id))throw Error("Invalid lineage");
    const a=doc.createElement("article");
    a.append(text("h2",row.title),text("p",row.summary),text("p","Public untrusted context · "+row.project+" · revision "+row.revision),text("p","SHA-256: "+row.capsule_sha256));
    const l=doc.createElement("a");l.href=root+"/record/"+row.id;l.textContent="Read exact JSON export";a.append(l);
    if(mode==="feed"){
      const b=doc.createElement("button");b.type="button";b.textContent="Show revision history";
      b.addEventListener("click",()=>{if(busy)return;mode="history";rootId=row.root_id;next=null;panel.replaceChildren();head.replaceChildren();return load(null)});
      a.append(b);
    }
    return a;
  }
  async function load(cursor){
    if(busy)return;busy=true;more.disabled=true;
    try{
      const params=[];
      if(mode==="feed"&&project)params.push("project="+encodeURIComponent(project));
      if(cursor)params.push("before="+encodeURIComponent(cursor));
      const q=params.join("&"),url=root+(mode==="feed"?"/checkpoints":"/history/"+rootId)+(q?"?"+q:"");
      const res=await request(url,{credentials:"omit",headers:{"Accept":"application/json"}});
      if(!res.ok)throw Error("Unavailable");
      const d=await res.json();
      if(d.format!==(mode==="feed"?"synapt-memory-feed/1":"synapt-memory-history/1")||!Array.isArray(d.items)||d.items.length>10||typeof d.complete!=="boolean"||(d.next_cursor!==null&&!cursorRe.test(d.next_cursor))||d.complete!==(d.next_cursor===null))throw Error("Invalid response");
      if(mode==="feed"&&d.project_filter!==(project||null))throw Error("Filter mismatch");
      if(mode==="history"&&(!d.root||d.root.id!==rootId||d.root.root_id!==rootId||d.root.revision!==1))throw Error("Root mismatch");
      for(const row of d.items){
        if(mode==="feed"&&(row.revision!==1||(project&&row.project!==project)))throw Error("Unexpected root");
        if(mode==="history"&&(row.root_id!==rootId||row.revision<=1||row.project!==d.root.project))throw Error("Unexpected revision");
      }
      const cards=d.items.map(card);
      if(!cursor){panel.replaceChildren();head.replaceChildren();if(mode==="history")head.append(text("h2","Root checkpoint"),card(d.root))}
      panel.append(...cards);next=d.next_cursor;more.disabled=!next;
      status.textContent=panel.children.length+(mode==="history"?" related revisions shown":" root checkpoints shown")+(d.complete?". End of scan.":". Continue scanning older records, even if this page is empty.");
    }catch{status.textContent="Memory view unavailable. No count inferred.";next=null;more.disabled=true}
    finally{busy=false}
  }
  el("filter").addEventListener("submit",e=>{e.preventDefault();if(busy)return;const value=el("project").value;if(!scopes.has(value))return;mode="feed";project=value;next=null;head.replaceChildren();panel.replaceChildren();return load(null)});
  el("lookup").addEventListener("submit",e=>{e.preventDefault();if(busy)return;const value=el("root-id").value.trim();if(!rid.test(value)){status.textContent="Use the exact 32-character root checkpoint ID.";return}mode="history";rootId=value;next=null;head.replaceChildren();panel.replaceChildren();return load(null)});
  more.addEventListener("click",()=>{if(next)return load(next)});
  return load(null);
})(document,fetch);
