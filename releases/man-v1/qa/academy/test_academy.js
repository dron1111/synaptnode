"use strict";
const fs=require("fs"),assert=require("assert");
const validate=function validate(d){
 if(d.format!=="synapt-academy-curriculum/1"||d.deployment!=="candidate_not_deployed")throw Error("format");
 const slugs=new Set(),ids=new Set();
 const p=v=>v&&typeof v.en==="string"&&v.en.trim()&&typeof v.ru==="string"&&v.ru.trim();
 if(d.modules.length!==8)throw Error("module count");
 for(const m of d.modules){
  if(!/^[a-z0-9-]+$/.test(m.slug)||slugs.has(m.slug)||!p(m.title)||!p(m.goal)||!p(m.practice)||!["foundation","practice"].includes(m.level)||!m.points.every(p)||!m.refs.length||!m.refs.every(k=>Object.hasOwn(d.sources,k)))throw Error("module");
  slugs.add(m.slug);
  if(m.questions.length!==3)throw Error("question count");
  for(const q of m.questions){
   if(ids.has(q.id)||!p(q.prompt)||!p(q.explanation)||q.options.length!==3||new Set(q.options.map(o=>o.id)).size!==3||!q.options.every(o=>p(o.text))||!q.options.some(o=>o.id===q.answer))throw Error("question");
   ids.add(q.id);
  }
 }
 if(d.sources.memory.state!=="candidate_not_deployed"||ids.size!==24)throw Error("scope");
 return {modules:slugs.size,questions:ids.size,languages:d.languages.length};
};
const grade=function grade(questions,answers){
 const allowed=new Set(questions.map(q=>q.id));
 if(!answers||typeof answers!=="object"||Array.isArray(answers)||Object.keys(answers).some(k=>!allowed.has(k)))throw Error("answer keys");
 return {total:questions.length,answered:questions.filter(q=>Object.hasOwn(answers,q.id)).length,correct:questions.filter(q=>answers[q.id]===q.answer).length,scope:"self_assessment_only"};
};
const d=JSON.parse(fs.readFileSync(__dirname+"/curriculum.json","utf8"));const q=d.modules.flatMap(m=>m.questions);assert.deepStrictEqual(validate(d),{modules:8,questions:24,languages:2});assert.equal(grade(q,Object.fromEntries(q.map(x=>[x.id,x.answer]))).correct,24);assert.equal(grade(q,{}).answered,0);assert.throws(()=>grade(q,{missing:"a"}));console.log("ACADEMY_LOCAL_TEST_PASS");
