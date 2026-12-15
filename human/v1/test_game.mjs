import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFile } from "node:fs/promises";
test("reverse CAPTCHA changes only the local outcome, accepts every choice", async () => {
  const handlers = {};
  const buttons = ["a","b","c"].map(choice=>({dataset:{choice},addEventListener:(event,fn)=>{assert.equal(event,"click");handlers[choice]=fn;}}));
  const outcomes = ["a","b","c"].map(outcome=>({dataset:{outcome},hidden:true}));
  const document = {querySelectorAll:s=>{
    if(s==="button[data-choice]")return buttons;
    if(s==="[data-outcome]")return outcomes;
    throw new Error("Unexpected DOM access");
  }};
  vm.runInNewContext(await readFile(new URL("./app.js",import.meta.url),"utf8"),{document});
  for(const id of ["a","c","b","a"]){
    handlers[id]();
    assert.deepEqual(outcomes.filter(x=>!x.hidden).map(x=>x.dataset.outcome),[id]);
  }
});
