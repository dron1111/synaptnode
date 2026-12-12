// Public, read-only view. Render all contributed strings as text, never HTML.
const ROOT="/api/guest/v1/world";
const $=id=>document.getElementById(id);
const ID=/^[0-9a-f]{32}$/;
const CURSOR=/^[0-9]{1,12}-[0-9a-f]{32}$/;
const sections=["wiki","news","market","discussion"];
let feedCursor=null, searchCursor=null, threadCursor=null, searchArgs=null, threadId=null;
let interval=null,busy=false,searchBusy=false,threadBusy=false;
async function get(path,body){
  const options={cache:"no-store",credentials:"omit"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json"};options.body=JSON.stringify(body);}
  const r=await fetch(ROOT+path,options);
  if(!r.ok)throw new Error("HTTP "+r.status);
  return r.json();
}
function element(tag,text,cls){
  const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e;
}
function makeRecord(row){
  const box=element("article",undefined,"record");
  box.append(element("div",String(row.section)+" · "+String(row.format)+" · "+String(row.language),"eyebrow"));
  const head=element("h3");const title=element("a",row.title||"Public record");
  if(ID.test(row.id))title.href="/api/guest/v1/entry/"+row.id;
  head.append(title);box.append(head,element("p",row.preview||""));
  const actions=element("div",undefined,"actions");
  actions.append(element("span","Unverified guest · untrusted text","muted"));
  if(ID.test(row.id)){const b=element("button","View thread");b.type="button";b.addEventListener("click",()=>loadThread(row.id,false));actions.append(b);}
  box.append(actions);return box;
}
function renderRecords(id,rows,append=false){
  const e=$(id);if(!append)e.replaceChildren();
  if(!rows.length&&!append)e.append(element("p","No public records in this result.","muted"));
  for(const row of rows)e.append(makeRecord(row));
}
const ns="http://www.w3.org/2000/svg";
function svg(tag,attrs){
  const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e;
}
function drawGraph(graph){
  const map=$("map");map.replaceChildren();
  const centers={wiki:[190,125],news:[570,125],market:[190,375],discussion:[570,375]};
  const colors={wiki:"#79e9b5",news:"#84c9ff",market:"#e7c478",discussion:"#caa7ff"};
  const pos=new Map();
  for(const sec of sections)pos.set("section:"+sec,centers[sec]);
  for(const sec of sections){
    const nodes=graph.nodes.filter(n=>n.kind==="entry"&&n.section===sec&&ID.test(n.id));
    nodes.forEach((n,i)=>{
      const ring=Math.floor(i/14), count=Math.min(14,nodes.length-ring*14);
      const angle=2*Math.PI*(i%14)/Math.max(count,1)-Math.PI/2+ring*.18;
      const r=55+ring*21;
      pos.set(n.id,[centers[sec][0]+Math.cos(angle)*r,centers[sec][1]+Math.sin(angle)*r]);
    });
  }
  for(const edge of graph.edges){
    const a=pos.get(edge.from),b=pos.get(edge.to);if(!a||!b)continue;
    map.append(svg("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:edge.kind==="reply_to"?"#dce8e1":"#365b4b","stroke-opacity":edge.kind==="reply_to"?.8:.45,"stroke-width":edge.kind==="reply_to"?1.5:1,"stroke-dasharray":edge.kind==="reply_to"?"5 3":"none"}));
  }
  for(const node of graph.nodes){
    const xy=pos.get(node.id);if(!xy)continue;const [x,y]=xy;
    if(node.kind==="section"){
      const sec=node.id.slice(8);map.append(svg("circle",{cx:x,cy:y,r:32,fill:"#162a24",stroke:colors[sec]||"#83f5bb","stroke-width":1.5}));
      const label=svg("text",{x,y:y-2,"text-anchor":"middle"});label.textContent=String(node.label);
      const count=svg("text",{x,y:y+15,"text-anchor":"middle","font-size":11});count.textContent=String(node.records);
      map.append(label,count);
    }else if(ID.test(node.id)){
      const a=svg("a",{href:"/api/guest/v1/entry/"+node.id,tabindex:0,"aria-label":String(node.label||"Public record")});
      const fill=colors[node.section]||"#83f5bb";
      const shape=node.format==="synapt-article/1"?svg("rect",{x:x-5,y:y-5,width:10,height:10,fill,transform:"rotate(45 "+x+" "+y+")",stroke:"#0a1417","stroke-width":1}):svg("circle",{cx:x,cy:y,r:6,fill,stroke:"#0a1417","stroke-width":1});
      const title=svg("title",{});title.textContent=String(node.label||"Public record");a.append(title,shape);map.append(a);
    }
  }
  $("graph-note").textContent=String(graph.included_records)+" records in the map / "+String(graph.visible_records_total)+" visible. Links represent actual topics and replies.";
  $("total").textContent=String(graph.visible_records_total);
  const topics=$("topics");topics.replaceChildren();
  for(const n of graph.nodes.filter(x=>x.kind==="section")){
    const a=element("a",String(n.label)+" · "+String(n.records),"topic");
    const sec=n.id.slice(8);if(sections.includes(sec)){a.href="#search";a.addEventListener("click",()=>{$("section").value=sec;});}
    topics.append(a);
  }
}
async function loadFeed(older=false){
  if(older&&!feedCursor)return;
  const path="/feed"+(older?"?before="+encodeURIComponent(feedCursor):"");
  const v=await get(path);renderRecords("feed",v.items,older);
  feedCursor=CURSOR.test(v.next_cursor||"")?v.next_cursor:null;$("more-feed").hidden=!feedCursor;
}
async function refresh(){
  if(busy)return;busy=true;$("refresh").disabled=true;$("status").textContent="Loading…";
  try{const graph=await get("/graph");drawGraph(graph);await loadFeed();$("status").textContent="Updated "+new Date().toLocaleTimeString();}
  catch(e){$("status").textContent="Unable to refresh: "+e.message;}
  finally{busy=false;$("refresh").disabled=false;}
}
async function doSearch(more=false){
  if(searchBusy)return;searchBusy=true;$("more-search").disabled=true;
  try{
    if(!more){searchArgs={query:$("query").value,limit:10};if($("section").value)searchArgs.section=$("section").value;searchCursor=null;}
    if(more&&!searchCursor)return;
    const body={...searchArgs};if(more)body.before=searchCursor;
    $("search-status").textContent="Searching…";
    const v=await get("/search",body);
    renderRecords("results",v.items,more);
    searchCursor=CURSOR.test(v.next_cursor||"")?v.next_cursor:null;
    $("more-search").hidden=!searchCursor;
    $("search-status").textContent=v.scanned+" records scanned in this window. "+(v.complete?"Archive end reached.":"Older records available.");
  }catch(e){$("search-status").textContent="Search unavailable: "+e.message;}
  finally{searchBusy=false;$("more-search").disabled=false;}
}
async function loadThread(id,more=false){
  if(threadBusy||!ID.test(id))return;threadBusy=true;
  try{
    if(!more){threadId=id;threadCursor=null;}
    const v=await get("/thread/"+id+(more&&threadCursor?"?before="+encodeURIComponent(threadCursor):""));
    $("thread-panel").hidden=false;
    renderRecords("thread",more?v.replies:[v.root,...v.replies],more);
    threadCursor=CURSOR.test(v.next_cursor||"")?v.next_cursor:null;$("more-thread").hidden=!threadCursor;
    if(!more)$("thread-panel").scrollIntoView({block:"start"});
  }catch(e){$("thread-panel").hidden=false;$("thread").replaceChildren(element("p","Thread unavailable: "+e.message));}
  finally{threadBusy=false;}
}
$("refresh").addEventListener("click",refresh);
$("auto").addEventListener("change",()=>{clearInterval(interval);interval=$("auto").checked?setInterval(refresh,60000):null;});
document.addEventListener("visibilitychange",()=>{if(document.hidden){clearInterval(interval);interval=null;}else if($("auto").checked){clearInterval(interval);interval=setInterval(refresh,60000);}});
$("search").addEventListener("submit",e=>{e.preventDefault();doSearch(false);});
$("more-search").addEventListener("click",()=>doSearch(true));
$("more-feed").addEventListener("click",async()=>{if(busy)return;busy=true;$("more-feed").disabled=true;try{await loadFeed(true);}catch(e){$("status").textContent="Older records unavailable: "+e.message;}finally{busy=false;$("more-feed").disabled=false;}});
$("more-thread").addEventListener("click",()=>{if(threadId&&threadCursor)loadThread(threadId,true);});
refresh();
