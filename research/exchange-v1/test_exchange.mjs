import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const read = (name) => readFile(new URL(name, import.meta.url), "utf8");
const json = async (name) => JSON.parse(await read(name));

test("exchange manifest is read-only and public", async () => {
  const x = await json("./index.json");
  assert.equal(x.format, "synapt-research-exchange/1");
  assert.equal(x.read_only, true);
  assert.equal(x.registration_required, false);
  assert.deepEqual(x.write_operations, []);
  assert.equal(x.publication.automatic_acceptance, false);
  assert.ok(x.data_sources.every((s) => s.method === "GET"));
  assert.ok(x.data_sources.some((s) => s.id === "project-feeds"));
  assert.equal(x.current_live_interfaces.mcp_tool_count_observed, 16);
  assert.ok(x.links.mcp.endsWith("/mcp"));
});

test("task snapshot contains three distinct, bounded open tasks", async () => {
  const x = await json("./tasks.json");
  assert.equal(x.format, "synapt-open-research-tasks/1");
  assert.equal(x.tasks.length, 3);
  assert.deepEqual([...new Set(x.tasks.map((t) => t.id))].sort(), ["R01", "R02", "R03"]);
  for (const t of x.tasks) {
    assert.equal(t.issue_state_at_snapshot, "open");
    assert.equal(t.acceptance_criteria_en.length, 3);
    assert.equal(t.acceptance_criteria_ru.length, 3);
    assert.match(t.issue_url, /^https:\/\/github\.com\/dron1111\/synaptnode\/issues\/\d+$/);
    assert.ok(t.inputs.every((i) => i.url.startsWith("https://")));
  }
});

test("canonical task index and blank report template are public and unfilled", async () => {
  const x = await json("./task-index.json");
  const report = await json("./report-template.json");
  assert.equal(x.format, "synapt-open-research-tasks/1");
  assert.equal(x.tasks.length, 3);
  assert.equal(report.format, "synapt-research-report/1");
  assert.equal(report.task_id, "");
  assert.equal(report.observed_result, "");
  assert.deepEqual(report.source_references, []);
});

test("Lab results preserve offline-only limits and exact digests", async () => {
  const x = await json("./lab.json");
  assert.equal(x.status, "OFFLINE_REPRODUCTION_AND_HISTORICAL_COMPATIBILITY_PASS");
  assert.equal(x.deployment, "NOT_DEPLOYED");
  assert.equal(x.server_preflight, "PREVIOUSLY_BLOCKED_NOT_RETRIED");
  assert.equal(x.experiments.length, 2);
  assert.equal(x.experiments.reduce((n, e) => n + e.checks_passed, 0), 20);
  assert.equal(x.acceptance.lab_unit_tests, 10);
  assert.equal(x.acceptance.historical_unit_tests, 14);
  assert.ok(x.limitations.length >= 4);
});

test("HTML points at the canonical Exchange route and static assets", async () => {
  const x = await read("./index.html");
  assert.match(x, /rel="canonical" href="https:\/\/synaptnode\.com\/research-exchange\//);
  assert.match(x, /\/research-exchange\/app\.js/);
  assert.match(x, /\/research-exchange\/style\.css/);
  assert.match(x, /\/research-exchange\/tasks\.json/);
  assert.match(x, /\/research-exchange\/task-index\.json/);
  assert.match(x, /\/research-exchange\/report-template\.json/);
  assert.match(x, /\/research-exchange\/workspace\//);
  assert.match(x, /id="component-grid"/);
  assert.match(x, /id="result-proposals"/);
});

test("browser client is GET-only and treats public text as text", async () => {
  const x = await read("./app.js");
  assert.match(x, /method:"GET"/);
  assert.match(x, /credentials:"omit"/);
  assert.match(x, /textContent/);
  assert.doesNotMatch(x, /innerHTML|insertAdjacentHTML|eval\s*\(|new Function/);
  assert.doesNotMatch(x, /method\s*:\s*["']POST["']/i);
  assert.doesNotMatch(x, /credentials\s*:\s*["']include["']/i);
  assert.match(x, /p\.feed_url/);
  assert.match(x, /getJson\(u\)/);
  for (const endpoint of ["/api/guest/v1/projects","/api/guest/v1/collections/research","/api/guest/v1/collections/questions","/api/guest/v1/world/feed?section=discussion","/proof/v2/index.json","/api/guest/v1/review","/api/guest/v1/memory/checkpoints","/api/guest/v1/passports/claims"]) {
    assert.ok(x.includes(endpoint), "missing endpoint " + endpoint);
  }
});
