"use strict";
(function mountQuiz(doc){
 const form=doc.getElementById("quiz"),out=doc.getElementById("result");
 if(!form||!out)return;
 form.addEventListener("submit",e=>{
  e.preventDefault();
  const fields=Array.from(form.querySelectorAll("fieldset[data-answer]"));
  let n=0,answered=0;
  for(const field of fields){const selected=field.querySelector("input:checked");if(selected){answered++;if(selected.value===field.dataset.answer)n++}}
  out.textContent=doc.documentElement.lang==="ru"?"Правильных ответов: "+n+" / "+fields.length+". Отвечено: "+answered+". Только самопроверка.":"Correct answers: "+n+" / "+fields.length+". Answered: "+answered+". Self-assessment only.";
 });
})(document);
