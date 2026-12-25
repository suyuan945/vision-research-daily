const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Evaluate the actual rendering functions without initializing the browser,
// loading indexes or making network requests.
const source = fs.readFileSync(path.join(__dirname, "../site/assets/app.js"), "utf8");
const functions = source.slice(0, source.indexOf('document.addEventListener("click"'));
const context = vm.createContext({ URL });
vm.runInContext(functions, context);
const paper = { id: "2612.12345", title: "Paper", tags: ["4D 重建"],
  abstract: "Original abstract", summary_zh: "中文研究内容 <script>", first_seen: "2026-12-25" };

test("paper cards and archive rows share the single Chinese overview", () => {
  for (const html of [context.paperCard(paper, {}), context.archivePaperRow(paper, {}, true)]) {
    assert.equal((html.match(/中文速览：/g) || []).length, 1);
    assert.ok(html.includes("中文研究内容 &lt;script&gt;"));
    assert.doesNotMatch(html, /中文总结|Original abstract/);
  }
  assert.ok(context.matchesPaper(paper, "中文研究内容"));
});

test("missing overviews show the original abstract, never a pending status", () => {
  const html = context.paperSummary({ abstract: "Original abstract" });
  assert.ok(html.includes("Abstract"));
  assert.ok(html.includes("Original abstract"));
  assert.doesNotMatch(html, /中文总结|中文速览待补|待补充|待补/);
  assert.equal(context.paperSummary({}), "");
});
