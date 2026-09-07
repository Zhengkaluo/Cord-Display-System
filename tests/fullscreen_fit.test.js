"use strict";

const assert = require("assert");
const fullscreenFit = require("../frontend/assets/fullscreen-fit.js");

const exact = fullscreenFit.resolveFit(1920, 1080, 1920, 1080, 0.05);
assert.strictEqual(exact.fit, "cover");
assert.strictEqual(exact.difference, 0);

const near = fullscreenFit.resolveFit(1800, 1080, 1920, 1080, 0.07);
assert.strictEqual(near.fit, "cover");
assert.ok(near.difference > 0.05 && near.difference < 0.07);

const sixteenTen = fullscreenFit.resolveFit(1600, 1000, 1920, 1080, 0.05);
assert.strictEqual(sixteenTen.fit, "contain");

const portrait = fullscreenFit.resolveFit(1080, 1920, 1920, 1080, 0.05);
assert.strictEqual(portrait.fit, "contain");

const ambientExact = fullscreenFit.resolveFit(1920, 1080, 1920, 1080, 0.05, true);
assert.strictEqual(ambientExact.fit, "contain");

const unknown = fullscreenFit.resolveFit(0, 0, 1920, 1080, 0.05);
assert.strictEqual(unknown.fit, "contain");
assert.strictEqual(unknown.difference, null);

console.log("fullscreen-fit tests: OK");
