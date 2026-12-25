const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../site/assets/research-store.js"), "utf8");
const paper = {
  id: "2612.40687",
  title: "Compact and Unified Feed-Forward 4D Gaussian Splatting",
  url: "https://arxiv.org/abs/2612.40687",
  tags: ["动态重建", "4D 重建", "三维几何"],
  first_seen: "2026-12-25",
};
function load(globals = {}) {
  const context = { window: {}, ...globals };
  vm.runInNewContext(source, context);
  return context.window.ResearchStore;
}

test("AI prompt contains the paper metadata and exactly five technical sections", () => {
  const prompt = load().aiPrompt(paper);
  assert.ok(prompt.includes(paper.title));
  assert.ok(prompt.includes(paper.url));
  assert.ok(prompt.includes(paper.tags.join("、")));
  assert.deepEqual(prompt.match(/^\d+\. [^：\n]+/gm), [
    "1. 论文概述", "2. 核心方法与创新（重点）", "3. 实验结果与局限",
    "4. 技术价值与适用性", "5. 开源与使用情况",
  ]);
  assert.doesNotMatch(prompt, /2026-12-25|归档日期|H20|复现步骤|显存评估|验证实验|^6\./m);
  for (const term of [
    "论文原文", "数据流", "设计动机", "Baseline", "时序一致性", "状态持续",
    "几何一致性", "多机位", "控制精度", "模型权重", "在线 Demo",
    "自有数据推理", "运行门槛", "技术推断", "原文章节", "未知",
  ]) {
    assert.ok(prompt.includes(term), `Missing: ${term}`);
  }
});

test("list and detail metadata yield the same prompt; missing tags are supported", () => {
  const store = load();
  const { first_seen, ...detail } = paper;
  assert.equal(store.aiPrompt(paper), store.aiPrompt(detail));
  assert.doesNotThrow(() => store.aiPrompt({ title: paper.title, url: paper.url }));
});

test("clipboard receives the complete new prompt", async () => {
  let copied;
  const store = load({ navigator: { clipboard: { async writeText(value) { copied = value; } } } });
  assert.equal(await store.copyPrompt(paper), true);
  assert.equal(copied, store.aiPrompt(paper));
});

test("clipboard fallback copies the same prompt and removes the temporary element", async () => {
  let copied, removed = false, selected = false;
  const textarea = { style: {}, select() { selected = true; }, remove() { removed = true; } };
  const store = load({
    navigator: { clipboard: { async writeText() { throw Error("permission"); } } },
    document: {
      createElement(tag) { assert.equal(tag, "textarea"); return textarea; },
      body: { append(element) { assert.equal(element, textarea); } },
      execCommand(command) { assert.equal(command, "copy"); copied = textarea.value; return true; },
    },
  });
  assert.equal(await store.copyPrompt(paper), true);
  assert.equal(copied, store.aiPrompt(paper));
  assert.ok(selected && removed);
});
