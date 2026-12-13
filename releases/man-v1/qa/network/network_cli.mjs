#!/usr/bin/env node
// Offline-only metadata review. No HTTP, provider calls or publication.
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {normalizeBoards,normalizeMcpPages,validateNormalized,planChanges,stable} from "./network.mjs";
const policy=JSON.parse(fs.readFileSync(new URL("./source-policy.json",import.meta.url),"utf8"));
const sha=b=>createHash("sha256").update(b).digest("hex");
function need(ok,msg){if(!ok)throw Error(msg)}
function read(file,max){const s=fs.lstatSync(file);need(s.isFile()&&!s.isSymbolicLink()&&s.size<=max,"Expected bounded regular local file");const b=fs.readFileSync(file);need(b.length===s.size,"Input changed");return b}
function json(b){return JSON.parse(b.toString("utf8"))}
function write(file,obj){fs.writeFileSync(file,JSON.stringify(obj,null,2)+"\n",{flag:"wx",mode:0o600})}
function pack(snapshot,provenance){validateNormalized(snapshot);const data={format:"synapt-network-snapshot/1",snapshot,provenance,publication:"candidate_only"};return {...data,sha256:sha(Buffer.from(stable(data),"utf8"))}}
function unpack(file){const p=json(read(file,4000000));const {sha256,...data}=p;need(data.format==="synapt-network-snapshot/1"&&data.publication==="candidate_only"&&sha(Buffer.from(stable(data),"utf8"))===sha256,"Snapshot digest mismatch");validateNormalized(data.snapshot);return p}
function boards(input,output){
 const b=read(input,250000),blob=createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex"),p=policy.adapters.boards;
 need(blob===p.blob,"Board revision not reviewed");
 write(output,pack(normalizeBoards(json(b)),{source:p.source_url,revision:p.revision,license_url:p.license_url,raw_sha256:sha(b),git_blob:blob,verification:"Exact reviewed pinned source; no new observation."}));
}
function mcp(dir,output){
 const p=policy.adapters.mcp,m=json(read(path.join(dir,"capture.json"),200000));
 need(m.format==="synapt-network-mcp-capture/1"&&m.terms_revision===p.terms_revision&&m.coverage==="bounded_registry_sample"&&Array.isArray(m.pages)&&m.pages.length>=1&&m.pages.length<=14,"Unreviewed source manifest");
 need(typeof m.observed_at==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(m.observed_at)&&Number.isFinite(Date.parse(m.observed_at)),"Expected capture timestamp");
 const pages=[],pins=[];
 for(let i=0;i<m.pages.length;i++){const q=m.pages[i],name="page-"+String(i+1).padStart(3,"0")+".json";need(q&&q.file===name&&typeof q.sha256==="string"&&/^[a-f0-9]{64}$/.test(q.sha256),"Unexpected page manifest");const b=read(path.join(dir,name),4000000);need(sha(b)===q.sha256,"Captured page hash mismatch");pages.push(json(b));pins.push({file:name,sha256:q.sha256})}
 write(output,pack(normalizeMcpPages(pages),{source:p.source_url,terms_revision:m.terms_revision,license_url:p.license_url,claimed_capture_utc:m.observed_at,pages:pins,verification:"Local capture integrity only; claimed source and time are not independently authenticated."}));
}
function compare(before,after,output){const a=unpack(before),b=unpack(after);write(output,{...planChanges(a.snapshot,b.snapshot),previous_snapshot_sha256:a.sha256,candidate_snapshot_sha256:b.sha256})}
try{const [mode,...args]=process.argv.slice(2);if(mode==="boards"&&args.length===2)boards(...args);else if(mode==="mcp"&&args.length===2)mcp(...args);else if(mode==="compare"&&args.length===3)compare(...args);else throw Error("Usage: node network_cli.mjs boards <pinned-boards.json> <new-snapshot.json> | mcp <capture-directory> <new-snapshot.json> | compare <previous.json> <candidate.json> <new-review-plan.json>");console.log("LOCAL_REVIEW_OUTPUT_CREATED")}catch(e){console.error("STOP:",e.message);process.exitCode=1}
