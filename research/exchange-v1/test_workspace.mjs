import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
const root = new URL("./workspace/", import.meta.url);
const read = async name => readFile(new URL(name, root), "utf8");

test("workspace page is canonical, linked and has the complete local workbench", async () => {
  const x = await read("index.html");
  assert.match(x, /rel="canonical" href="https:\/\/synaptnode\.com\/research-exchange\/workspace\//);
  for (const id of ["project-select","criteria-list","proposal-list","load-more","draft-title","draft-claim","draft-method","draft-limitations","draft-sources","article-output","save-draft","build-json","copy-json","download-json"]) assert.match(x,new RegExp('id="'+id+'"'));
  assert.match(x,/draft is stored only in this browser/i);
  assert.match(x,/nothing is sent to SynaptNode/i);
  assert.match(x,/\/research-exchange\/workspace\/app\.js/);
  assert.match(x,/\/research-exchange\/workspace\/style\.css/);
});

test("workspace client is same-origin GET-only and renders untrusted public text safely", async () => {
  const x = await read("app.js");
  assert.match(x,/method:"GET"/);
  assert.match(x,/credentials:"omit"/);
  assert.match(x,/textContent/);
  assert.doesNotMatch(x,/innerHTML|insertAdjacentHTML|eval\s*\(|new Function/);
  assert.doesNotMatch(x,/method\s*:\s*["']POST["']/i);
  assert.match(x,/synapt-project-feed\/1/);
  assert.match(x,/untrusted_guest_text/);
  assert.match(x,/synapt-article\/1/);

  assert.match(x,/ruProjectCopy/);
  assert.match(x,/Повысить точность публичного атласа/);
  assert.match(x,/Создать запись о независимой, ограниченной проверке/);
  assert.match(x,/Предложить понятное объяснение существующей публичной технической справки/);
  assert.match(x,/t\.summary_ru\?t\.summary_ru:\(localized&&localized\.summary\)\|\|p\.summary/);
  assert.match(x,/t\.goal_ru\?t\.goal_ru:\(localized&&localized\.goal\)\|\|p\.goal/);
  assert.match(x,/Array\.isArray\(t\.acceptance_criteria_ru\)\?t\.acceptance_criteria_ru:\(localized&&localized\.criteria\)\|\|p\.criteria/);
  assert.match(x,/localStorage\.setItem/);
  assert.match(x,/localStorage\.removeItem/);
  assert.match(x,/research-exchange\/task-index\.json/);
});

test("workspace includes the explicit project allowlist and no automatic publication", async () => {
  const x = await read("app.js");
  for (const slug of ["atlas-quality","proof-reproducibility","multilingual-knowledge"]) assert.ok(x.includes(slug));
  assert.match(x,/requires_explicit_review_and_submission|publication is public/i);
  const page = await read("index.html");
  assert.ok(page.includes("/publish/"));
});
