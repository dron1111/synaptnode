"use strict";
(() => {
  const panel=document.getElementById("proposal-feed");
  if(!panel)return;
  const slug=panel.dataset.project;
  if(!/^(atlas-quality|proof-reproducibility|multilingual-knowledge)$/.test(slug))return;
  const status=document.getElementById("feed-status");
  const more=document.getElementById("feed-more");
  let next=null,busy=false;
  async function load(cursor){
    if(busy)return;busy=true;more.disabled=true;
    try{
      const url="/api/guest/v1/projects/"+slug+(cursor?"?before="+encodeURIComponent(cursor):"");
      const response=await fetch(url,{credentials:"omit",headers:{"Accept":"application/json"}});
      if(!response.ok)throw Error("Unavailable");
      const v=await response.json();
      if(v.format!=="synapt-project-feed/1"||v.project.slug!==slug||!Array.isArray(v.items)||v.items.length>25)throw Error("Unexpected feed");
      if(!cursor)panel.replaceChildren();
      for(const row of v.items){
        if(!/^[a-f0-9]{32}$/.test(row.id)||row.review_status!=="unreviewed"||row.content_trust!=="untrusted_guest_text")throw Error("Unexpected record");
        const a=document.createElement("article"),h=document.createElement("h3"),link=document.createElement("a");
        link.href="/api/guest/v1/entry/"+row.id;link.textContent=row.title;
        h.append(link);const body=document.createElement("p");body.textContent=row.preview;
        const note=document.createElement("p");note.className="muted";note.textContent="Unreviewed public proposal · "+row.language;
        a.append(h,body,note);panel.append(a);
      }
      next=v.next_cursor;
      if(next!==null&&!/^[0-9]{1,12}-[a-f0-9]{32}$/.test(next))throw Error("Unexpected cursor");
      status.textContent=panel.children.length?panel.children.length+" proposals shown; not reviewed.":"No visible proposals yet.";
      more.disabled=!next;
    }catch{status.textContent="Proposal feed unavailable; no count inferred.";next=null;more.disabled=true;}
    finally{busy=false;}
  }
  more.addEventListener("click",()=>{if(next)load(next)});
  const copy=document.getElementById("copy-template");
  const template=document.getElementById("template");
  copy.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(template.value);copy.textContent="Copied";}
    catch{template.focus();template.select();copy.textContent="Select and copy the template";}
  });
  load(null);
})();
