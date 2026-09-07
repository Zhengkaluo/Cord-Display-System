"use strict";

const assert = require("assert");
const colorFill = require("../frontend/assets/color-fill.js");

assert.strictEqual(colorFill.resolveFillColor(null), colorFill.SAFE_KHAKI);
assert.strictEqual(colorFill.getFillMode("now_playing", { bg_fill_mode: "contrast" }), "contrast");
assert.strictEqual(colorFill.getFillMode("future-scene", { bg_fill_mode: "invalid" }), "analogous");

const warm = { r: 176, g: 61, b: 37 };
const analogous = colorFill.resolveFillColor(warm, { mode: "analogous" });
const contrast = colorFill.resolveFillColor(warm, { mode: "contrast" });
assert.match(analogous, /^#[0-9A-F]{6}$/);
assert.match(contrast, /^#[0-9A-F]{6}$/);
assert.notStrictEqual(analogous, contrast);
assert.strictEqual(
  colorFill.resolveFillColor(warm, { mode: "analogous" }),
  analogous,
  "the pure color transform must be deterministic"
);

assert.strictEqual(
  colorFill.hasLuminanceConflict({ r: 217, g: 196, b: 134 }, colorFill.SAFE_KHAKI, 0.15),
  true
);
assert.strictEqual(
  colorFill.hasLuminanceConflict({ r: 4, g: 0, b: 0 }, colorFill.SAFE_KHAKI, 0.15),
  false
);
assert.strictEqual(colorFill.safeBackgroundFor({ r: 240, g: 230, b: 210 }), colorFill.SAFE_DARK);
assert.strictEqual(colorFill.safeBackgroundFor({ r: 10, g: 20, b: 30 }), colorFill.SAFE_LIGHT);

const conflictResult = colorFill.resolveVisualBackground(
  { r: 217, g: 196, b: 134 },
  { mode: "analogous", threshold: 0.15 }
);
assert.strictEqual(conflictResult.conflict, true);
assert.strictEqual(conflictResult.color, colorFill.SAFE_DARK);

const fallbackResult = colorFill.resolveVisualBackground(null, { mode: "contrast" });
assert.strictEqual(fallbackResult.fallback, true);
assert.strictEqual(fallbackResult.color, colorFill.SAFE_KHAKI);

const pixels = new Uint8ClampedArray([
  170, 60, 40, 255,
  172, 62, 42, 255,
  10, 120, 150, 255,
  0, 0, 0, 0,
]);
const dominant = colorFill.dominantColorFromPixels(pixels);
assert.ok(dominant.r > 170 && dominant.r < 173);
assert.ok(dominant.g > 60 && dominant.g < 63);
assert.ok(dominant.b > 40 && dominant.b < 43);

console.log("color-fill tests: OK");
