#!/usr/bin/env node
"use strict";
const fs=require("node:fs"),path=require("node:path"),{createHash}=require("node:crypto"),{TextDecoder}=require("node:util");
const api=require("./network");
function localSnapshot(directory,pin){
 const root=path.resolve(directory);
 const st=fs.lstatSync(root);
 if(!st.isDirectory()||st.isSymbolicLink())throw Error("Select an extracted regular catalog directory");
 return api.load((name,cap)=>{
  if(name!=="manifest.json"&&!/^(venue|service|directory|knowledge|proof)-[0-9]{3}\.jsonl$/.test(name))throw Error("Unexpected file name");
  const p=path.join(root,name),info=fs.lstatSync(p);
  if(!info.isFile()||info.isSymbolicLink()||info.size>cap)throw Error("Invalid local file");
  const b=fs.readFileSync(p);if(b.length>cap)throw Error("File size changed");return b;
 },b=>createHash("sha256").update(b).digest("hex"),b=>new TextDecoder("utf-8",{fatal:true}).decode(b),pin);
}
try{
 const [mode,...args]=process.argv.slice(2);
 let result;
 if(mode==="inspect"&&args.length===2)result=api.summarize(localSnapshot(args[0],args[1]));
 else if(mode==="compare"&&args.length===4)result=api.compare(localSnapshot(args[0],args[1]),localSnapshot(args[2],args[3]));
 else throw Error("Usage: node compare.js inspect <catalog> <manifest-sha256> | compare <old-catalog> <old-sha256> <new-catalog> <new-sha256>");
 process.stdout.write(JSON.stringify(result,null,2)+"\n");
}catch(e){console.error("NETWORK_REJECTED:",e.message);process.exitCode=1;}
