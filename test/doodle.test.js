const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  DOODLE_KINDS,
  resolveColor,
  smartStrokeWidth,
  snapToWordBox,
  smoothFreehandPath,
  organicEllipsePath,
  wavyUnderlinePath,
  curvedArrowData,
  curlyBracePath,
  heartPath,
  nudgeRect,
  validateDoodleStep,
} = require("../app/doodle");
const { local, validate, validateModel } = require("../app/commands");
const design = require("../scripts/design");

test("snapToWordBox snaps exact single words and multi-word phrases", () => {
  const words = [
    { text: "Light", confidence: 0.94, rect: { left: 480, top: 520, right: 560, bottom: 552 }, flags: 0 },
    { text: "Reactions", confidence: 0.92, rect: { left: 570, top: 520, right: 710, bottom: 552 }, flags: 2 },
    { text: "Thylakoid", confidence: 0.95, rect: { left: 480, top: 610, right: 580, bottom: 640 }, flags: 2 },
    { text: "Calvin", confidence: 0.91, rect: { left: 1275, top: 560, right: 1365, bottom: 598 }, flags: 0 },
    { text: "Cycle", confidence: 0.93, rect: { left: 1375, top: 560, right: 1455, bottom: 598 }, flags: 2 },
  ];
  const thyl = snapToWordBox(words, "Thylakoid", 1920, 1080);
  assert.deepEqual(thyl, { x: 250, y: 565, w: 52, h: 28 });

  const calvin = snapToWordBox(words, "calvin cycle", 1920, 1080);
  assert.deepEqual(calvin, { x: 664, y: 519, w: 94, h: 35 });

  assert.equal(snapToWordBox(words, "nonexistent", 1920, 1080), null);
});

test("snapToWordBox disambiguates duplicate words using fallback proximity", () => {
  const words = [
    { text: "mid", confidence: 0.95, rect: { left: 200, top: 200, right: 260, bottom: 230 }, flags: 2 },
    { text: "mid", confidence: 0.95, rect: { left: 200, top: 760, right: 260, bottom: 790 }, flags: 2 },
  ];
  // No fallback -> ambiguous -> null
  assert.equal(snapToWordBox(words, "mid", 1000, 1000), null);
  // Fallback near bottom occurrence -> snaps cleanly to y=760
  const near = snapToWordBox(words, "mid", 1000, 1000, { x: 210, y: 745, w: 50, h: 30 });
  assert.deepEqual(near, { x: 200, y: 760, w: 60, h: 30 });
});

test("smartStrokeWidth scales adaptively with feature size and hints", () => {
  const small = smartStrokeWidth("circle", 20, 20);
  const medium = smartStrokeWidth("circle", 80, 60);
  const large = smartStrokeWidth("circle", 300, 260);
  assert.ok(small < medium && medium < large);
  assert.equal(smartStrokeWidth("circle", 300, 300, "thin"), 2.2);
  assert.equal(smartStrokeWidth("circle", 20, 20, "bold"), 4.8);
});

test("SVG generators output clean cubic/quadratic Bezier paths", () => {
  assert.match(organicEllipsePath(500, 300, 80, 35, 7), /^M .+ C /);
  assert.match(wavyUnderlinePath(100, 400, 300, 400, 2, 11), /^M .+ C /);
  const arrow = curvedArrowData(100, 100, 300, 200, 0.4, 2);
  assert.match(arrow.shaft, /^M .+ Q /);
  assert.match(arrow.head, /^M .+ L .+ L /);
  assert.ok(Number.isFinite(arrow.midX) && Number.isFinite(arrow.midY));
  assert.match(curlyBracePath(400, 200, 450, "right"), /^M .+ C .+ C /);
  assert.match(heartPath(600, 250, 60), /^M .+ C .+ Z$/);
  assert.match(smoothFreehandPath([[10, 20], [50, 60], [90, 20]]), /^M .+ C /);
});

test("nudgeRect shifts colliding pills into open space", () => {
  const first = { left: 100, top: 100, width: 120, height: 30 };
  const nudged = nudgeRect({ ...first }, [first], 1000, 800);
  assert.ok(nudged.left !== first.left || nudged.top !== first.top);
});

test("resolveColor accepts token names, aliases, safe hex and rejects injection", () => {
  assert.equal(resolveColor("sky"), "var(--color-sky)");
  assert.equal(resolveColor("red"), "var(--color-stop)");
  assert.equal(resolveColor("#ff2d55"), "#ff2d55");
  assert.equal(resolveColor("url(javascript:alert(1))", "ok"), "var(--color-ok)");
});

test("commands.js accepts valid doodle steps, local clear, and rejects bad kinds", () => {
  assert.ok(DOODLE_KINDS.includes("mindmap"));
  assert.deepEqual(local("clear doodles"), { action: "doodle", kind: "clear", x: 0, y: 0 });
  assert.deepEqual(local("hide maps"), { action: "doodle", kind: "clear", x: 0, y: 0 });

  assert.doesNotThrow(() =>
    validateModel([
      { action: "doodle", kind: "circle", x: 250, y: 560, w: 60, h: 30, target: "Thylakoid", effect: "none" },
      {
        action: "doodle",
        kind: "mindmap",
        x: 0,
        y: 0,
        dim: 0.56,
        spec: JSON.stringify({ root: "Photosynthesis", branches: [{ title: "Light", detail: "ATP" }] }),
        effect: "none",
      },
      { action: "doodle", kind: "clear", x: 0, y: 0, effect: "none" },
    ]),
  );

  assert.throws(() => validate([{ action: "doodle", kind: "laser", x: 10, y: 10 }]));
  assert.throws(() => validate([{ action: "doodle", kind: "mindmap", x: 0, y: 0, spec: "{}" }]));
  assert.ok(validateDoodleStep({ kind: "path", spec: { points: [[10, 10]] } }));
  assert.ok(validateDoodleStep({ kind: "circle", x: 1500, y: 10 }));
});

test("app/doodle.css uses zero raw colors, sizes, or corner radii (design.test.js rule)", () => {
  const css = fs.readFileSync(path.join(__dirname, "..", "app", "doodle.css"), "utf8");
  assert.equal(design.raw(css), 0, "app/doodle.css must use only tokens from app/tokens.css");
});
