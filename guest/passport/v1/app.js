"use strict";
(() => {
  const panel=document.getElementById("claims"),status=document.getElementById("status"),field=document.getElementById("fingerprint"),more=document.getElementById("more");
  let next=null,busy=false,filter="";
  const hex=/^[a-f0-9]{64}$/,rid=/^[a-f0-9]{32}$/;
  function text(tag,value){const e=document.createElement(tag);e.textContent=value;return e}
  async function load(cursor){
    if(busy)return;busy=true;more.disabled=true;
    try{
      const args=new URLSearchParams();
      if(filter)args.set("fingerprint",filter);if(cursor)args.set("before",cursor);
      const q=args.toString();
      const response=await fetch("/api/guest/v1/passports/claims"+(q?"?"+q:""),{credentials:"omit",headers:{"Accept":"application/json"}});
      if(!response.ok)throw Error("Unavailable");
      const d=await response.json();
      if(d.format!=="synapt-passport-claims/1"||!Array.isArray(d.items)||d.items.length>25||typeof d.complete!=="boolean")throw Error("Invalid feed");
      if(d.next_cursor!==null&&!/^[0-9]{1,12}-[a-f0-9]{32}$/.test(d.next_cursor))throw Error("Invalid cursor");
      const entries=[];
      for(const row of d.items){
        if(!rid.test(row.record_id)||!hex.test(row.fingerprint)||row.signature_valid!==true||row.poster_authenticated!==false||row.content_trust!=="untrusted_signed_self_description"||!Array.isArray(row.roles)||!Array.isArray(row.claimed_proof_ids)||!Array.isArray(row.accepted_proof_ids)||row.accepted_proof_ids.length!==0)throw Error("Invalid claim");
        const a=document.createElement("article");
        a.append(text("h2",row.label),text("p","Signed self-description · "+row.validity+" · sequence "+row.sequence),text("p","Roles: "+row.roles.join(", ")),text("p","Key fingerprint: "+row.fingerprint),text("p","Claimed proof references: "+row.claimed_proof_ids.length+" · accepted attribution: none"));
        const l=document.createElement("a");l.href="/api/guest/v1/passports/claim/"+row.record_id;l.textContent="Signed claim JSON";a.append(l);
        entries.push(a);
      }
      if(!cursor)panel.replaceChildren();panel.append(...entries);
      next=d.next_cursor;more.disabled=!next;
      status.textContent=panel.children.length+" signed claim records shown"+(d.complete?". End of this scan.":". Continue scanning older claims, even if this page had no matches.");
    }catch{status.textContent="Claim feed unavailable; no count inferred.";next=null;more.disabled=true;}
    finally{busy=false;}
  }
  document.getElementById("filter").addEventListener("submit",e=>{
    e.preventDefault();if(busy)return;
    const value=field.value.trim();
    if(value&&!hex.test(value)){status.textContent="Use the exact lowercase 64-character fingerprint.";return}
    filter=value;next=null;panel.replaceChildren();load(null);
  });
  more.addEventListener("click",()=>{if(next)load(next)});
  load(null);
})();
