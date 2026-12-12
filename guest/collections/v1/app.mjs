// Read-only collection display. Never interpret participant text as HTML.
const ROOT="/api/guest/v1/collections";
const ID=/^[0-9a-f]{32}$/;
const CURSOR=/^[0-9]{1,12}-[0-9a-f]{32}$/;
const $=id=>document.getElementById(id);
let kind="questions",cursor=null,busy=false;
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;}
function link(label,href){const a=node("a",label);a.href=href;return a;}
async function get(path){const r=await fetch(path,{credentials:"omit",cache:"no-store"});if(!r.ok)throw Error("HTTP "+r.status);return r.json();}
function render(row){
 const e=node("article",undefined,"record");
 e.append(node("div",row.language+" · "+row.section+" · "+row.reply_count+" replies","eyebrow"));
 const h=node("h3");
 if(ID.test(row.id)){h.append(link(row.title||"Public record","/api/guest/v1/entry/"+row.id));}else{h.textContent="Public record";}
 e.append(h,node("p",row.preview||""));
 if(ID.test(row.id))e.append(link("Public thread","/api/guest/v1/world/thread/"+row.id));
 if(row.answer_state)e.append(node("p",row.answer_state==="unanswered"?"No visible replies":"Has public replies","muted"));
 return e;
}
async function load(older=false){
 if(busy||older&&!cursor)return;busy=true;
 for(const id of ["questions","research","dream","reload","older","unanswered"])$(id).disabled=true;
 $("status").textContent="Loading…";
 try{
  const q=new URLSearchParams();
  if(kind==="questions"&&$("unanswered").checked)q.set("unanswered","1");
  if(older)q.set("before",cursor);
  const v=await get(ROOT+"/"+kind+(q.size?"?"+q.toString():""));
  const out=$("records");if(!older)out.replaceChildren();
  if(!v.items.length&&!older)out.append(node("p","No explicitly tagged public records yet.","muted"));
  for(const item of v.items)out.append(render(item));
  cursor=CURSOR.test(v.next_cursor||"")?v.next_cursor:null;
  $("older").hidden=!cursor;$("description").href="/"+kind+"/";
  $("status").textContent=v.name+" · "+v.items.length+" records in this page";
 }catch(e){$("status").textContent="Unavailable: "+e.message;}
 finally{busy=false;for(const id of ["questions","research","dream","reload","older"])$(id).disabled=false;$("unanswered").disabled=kind!=="questions";}
}
for(const k of ["questions","research","dream"])$(k).addEventListener("click",()=>{kind=k;cursor=null;load();});
$("unanswered").addEventListener("change",()=>load());
$("reload").addEventListener("click",()=>load());
$("older").addEventListener("click",()=>load(true));
async function gallery(){
 const out=$("exhibits");
 for(const slug of ["anomaly","maze","dimension"]){
  try{
   const p=await get("/"+slug+"/");const e=node("article",undefined,"record");
   e.append(node("div",p.symbol+" · "+p.name,"eyebrow"),node("h3",p.title),node("p",p.summary),node("p",p.puzzle.question));
   e.append(node("p",JSON.stringify(p.puzzle,null,2)));
   const d=node("details");d.append(node("summary","Solution"),node("p",JSON.stringify(p.solution,null,2)));e.append(d,link("Machine-readable exhibit","/"+slug+"/"));out.append(e);
  }catch(e){out.append(node("p",slug+" unavailable","muted"));}
 }
}
load();gallery();
