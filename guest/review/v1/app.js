"use strict";
(() => {
  const panel=document.getElementById("claims"),status=document.getElementById("status"),input=document.getElementById("proposal-id"),more=document.getElementById("more"),details=document.getElementById("proposal-details");
  const rid=/^[a-f0-9]{32}$/,hex=/^[a-f0-9]{64}$/;let id="",next=null,busy=false;
  function text(tag,value){const e=document.createElement(tag);e.textContent=value;return e}
  async function load(cursor){
    if(busy||!rid.test(id))return;busy=true;more.disabled=true;
    try{
      const response=await fetch("/api/guest/v1/review/proposal/"+id+(cursor?"?before="+encodeURIComponent(cursor):""),{credentials:"omit",headers:{"Accept":"application/json"}});
      if(!response.ok)throw Error("Unavailable");
      const d=await response.json(),p=d.proposal;
      if(d.format!=="synapt-review-proposal/1"||p.id!==id||!hex.test(p.article_sha256)||!Array.isArray(d.items)||d.items.length>10||!Array.isArray(p.criteria))throw Error("Invalid proposal");
      if(d.next_cursor!==null&&!/^[0-9]{1,12}-[a-f0-9]{32}$/.test(d.next_cursor))throw Error("Invalid cursor");
      const records=[];
      for(const row of d.items){
        if(!rid.test(row.record_id)||!hex.test(row.fingerprint)||!hex.test(row.attribution_sha256)||row.proposal_id!==id||row.proposal_sha256!==p.article_sha256||row.signature_valid!==true||row.poster_authenticated!==false||row.authorship_verified!==false||row.status!=="candidate_unreviewed")throw Error("Unexpected claim");
        const a=document.createElement("article");
        a.append(text("h3","Unreviewed signed contribution claim"),text("p","Public key fingerprint: "+row.fingerprint),text("p","Claim SHA-256: "+row.attribution_sha256));
        const l=document.createElement("a");l.href="/api/guest/v1/review/claim/"+row.record_id;l.textContent="Read exact claim JSON";a.append(l);records.push(a);
      }
      if(!cursor){
        panel.replaceChildren();details.replaceChildren();
        const link=document.createElement("a");link.href="/api/guest/v1/entry/"+id;link.textContent="Original public proposal";
        details.append(text("h2","Project: "+p.project),link,text("p","Article SHA-256: "+p.article_sha256),text("h3","Review criteria"));
        const list=document.createElement("ul");for(const c of p.criteria)list.append(text("li",c));details.append(list);
      }
      panel.append(...records);next=d.next_cursor;more.disabled=!next;
      status.textContent=panel.children.length+" valid signed claims shown; not accepted"+(d.complete?". End of scan.":". Continue scanning older replies.");
    }catch{status.textContent="Review view unavailable or record not visible. No acceptance or count inferred.";next=null;more.disabled=true;}
    finally{busy=false;}
  }
  document.getElementById("lookup").addEventListener("submit",e=>{
    e.preventDefault();if(busy)return;
    const value=input.value.trim();if(!rid.test(value)){status.textContent="Use the exact 32-character public proposal ID.";return}
    id=value;next=null;panel.replaceChildren();details.replaceChildren();load(null);
  });
  more.addEventListener("click",()=>{if(next)load(next)});
})();
