(function initializeColorFill(globalScope) {
  "use strict";

  const SAFE_KHAKI = "#D9C486";
  const SAFE_DARK = "#2D3130";
  const SAFE_LIGHT = "#F3ECDC";
  const VALID_MODES = new Set(["analogous", "contrast"]);
  const sampleCache = new Map();
  const MAX_CACHE_ENTRIES = 64;

  function clamp(value, minimum, maximum) {
    return Math.min(maximum, Math.max(minimum, value));
  }

  function normalizedSample(sample) {
    if (!sample || typeof sample !== "object") return null;
    const r = Number(sample.r);
    const g = Number(sample.g);
    const b = Number(sample.b);
    if (![r, g, b].every(Number.isFinite)) return null;
    return {
      r: clamp(Math.round(r), 0, 255),
      g: clamp(Math.round(g), 0, 255),
      b: clamp(Math.round(b), 0, 255),
    };
  }

  function parseHexColor(value) {
    const match = String(value || "").trim().match(/^#([0-9a-f]{6})$/i);
    if (!match) return null;
    return {
      r: parseInt(match[1].slice(0, 2), 16),
      g: parseInt(match[1].slice(2, 4), 16),
      b: parseInt(match[1].slice(4, 6), 16),
    };
  }

  function rgbToHsl(sample) {
    const normalized = normalizedSample(sample);
    if (!normalized) return null;
    const r = normalized.r / 255;
    const g = normalized.g / 255;
    const b = normalized.b / 255;
    const maximum = Math.max(r, g, b);
    const minimum = Math.min(r, g, b);
    const delta = maximum - minimum;
    let hue = 0;
    const lightness = (maximum + minimum) / 2;
    const saturation = delta === 0
      ? 0
      : delta / (1 - Math.abs(2 * lightness - 1));

    if (delta !== 0) {
      if (maximum === r) hue = 60 * (((g - b) / delta) % 6);
      else if (maximum === g) hue = 60 * (((b - r) / delta) + 2);
      else hue = 60 * (((r - g) / delta) + 4);
    }
    if (hue < 0) hue += 360;
    return { h: hue, s: saturation, l: lightness };
  }

  function hslToRgb({ h, s, l }) {
    const hue = ((h % 360) + 360) % 360;
    const saturation = clamp(s, 0, 1);
    const lightness = clamp(l, 0, 1);
    const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation;
    const secondary = chroma * (1 - Math.abs(((hue / 60) % 2) - 1));
    const offset = lightness - chroma / 2;
    let channels;
    if (hue < 60) channels = [chroma, secondary, 0];
    else if (hue < 120) channels = [secondary, chroma, 0];
    else if (hue < 180) channels = [0, chroma, secondary];
    else if (hue < 240) channels = [0, secondary, chroma];
    else if (hue < 300) channels = [secondary, 0, chroma];
    else channels = [chroma, 0, secondary];
    return {
      r: Math.round((channels[0] + offset) * 255),
      g: Math.round((channels[1] + offset) * 255),
      b: Math.round((channels[2] + offset) * 255),
    };
  }

  function toHex(sample) {
    const normalized = normalizedSample(sample);
    if (!normalized) return SAFE_KHAKI;
    const channel = (value) => value.toString(16).padStart(2, "0").toUpperCase();
    return `#${channel(normalized.r)}${channel(normalized.g)}${channel(normalized.b)}`;
  }

  function resolveFillColor(sample, { mode = "analogous" } = {}) {
    const hsl = rgbToHsl(sample);
    if (!hsl) return SAFE_KHAKI;
    const resolvedMode = VALID_MODES.has(mode) ? mode : "analogous";
    const hue = resolvedMode === "contrast" ? hsl.h + 180 : hsl.h;
    const saturationFactor = resolvedMode === "contrast" ? 0.7 : 0.45;
    const saturationMaximum = resolvedMode === "contrast" ? 0.55 : 0.42;
    return toHex(hslToRgb({
      h: hue,
      s: clamp(hsl.s * saturationFactor, 0.12, saturationMaximum),
      l: clamp(hsl.l * 0.58, 0.15, 0.42),
    }));
  }

  function relativeLuminance(sample) {
    const normalized = normalizedSample(sample);
    if (!normalized) return null;
    const linear = (value) => {
      const channel = value / 255;
      return channel <= 0.04045
        ? channel / 12.92
        : ((channel + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * linear(normalized.r)
      + 0.7152 * linear(normalized.g)
      + 0.0722 * linear(normalized.b);
  }

  function hasLuminanceConflict(sample, background = SAFE_KHAKI, threshold = 0.15) {
    const sampleLuminance = relativeLuminance(sample);
    const backgroundLuminance = relativeLuminance(parseHexColor(background));
    const safeThreshold = Number.isFinite(Number(threshold))
      ? clamp(Number(threshold), 0, 1)
      : 0.15;
    if (sampleLuminance === null || backgroundLuminance === null) return false;
    return Math.abs(sampleLuminance - backgroundLuminance) < safeThreshold;
  }

  function safeBackgroundFor(sample) {
    const luminance = relativeLuminance(sample);
    if (luminance === null) return SAFE_KHAKI;
    return luminance >= 0.42 ? SAFE_DARK : SAFE_LIGHT;
  }

  function getFillMode(scene, config = {}) {
    void scene;
    return VALID_MODES.has(config.bg_fill_mode) ? config.bg_fill_mode : "analogous";
  }

  function resolveVisualBackground(sample, options = {}) {
    const normalized = normalizedSample(sample);
    const mode = VALID_MODES.has(options.mode) ? options.mode : "analogous";
    if (!normalized) {
      return {
        color: SAFE_KHAKI,
        fillColor: SAFE_KHAKI,
        conflict: false,
        fallback: true,
        mode,
      };
    }
    const fillColor = resolveFillColor(normalized, { mode });
    const conflict = hasLuminanceConflict(
      normalized,
      options.defaultBackground || SAFE_KHAKI,
      options.threshold
    );
    return {
      color: conflict ? safeBackgroundFor(normalized) : fillColor,
      fillColor,
      conflict,
      fallback: false,
      mode,
    };
  }

  function dominantColorFromPixels(pixelData) {
    if (!pixelData || !Number.isFinite(pixelData.length)) return null;
    const buckets = new Map();
    for (let index = 0; index + 3 < pixelData.length; index += 4) {
      const alpha = pixelData[index + 3];
      if (alpha < 96) continue;
      const r = pixelData[index];
      const g = pixelData[index + 1];
      const b = pixelData[index + 2];
      const key = `${r >> 4}-${g >> 4}-${b >> 4}`;
      const bucket = buckets.get(key) || { count: 0, r: 0, g: 0, b: 0 };
      bucket.count += 1;
      bucket.r += r;
      bucket.g += g;
      bucket.b += b;
      buckets.set(key, bucket);
    }
    let dominant = null;
    buckets.forEach((bucket) => {
      if (!dominant || bucket.count > dominant.count) dominant = bucket;
    });
    if (!dominant) return null;
    return {
      r: dominant.r / dominant.count,
      g: dominant.g / dominant.count,
      b: dominant.b / dominant.count,
    };
  }

  function sampleDrawable(drawable, width, height) {
    if (!globalScope.document || !width || !height) return null;
    const canvas = globalScope.document.createElement("canvas");
    canvas.width = 48;
    canvas.height = 48;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) return null;
    context.drawImage(drawable, 0, 0, width, height, 0, 0, canvas.width, canvas.height);
    return dominantColorFromPixels(context.getImageData(0, 0, canvas.width, canvas.height).data);
  }

  function withTimeout(executor, timeoutMs = 8000) {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        globalScope.clearTimeout(timer);
        resolve(value);
      };
      const timer = globalScope.setTimeout(() => finish(null), timeoutMs);
      try {
        executor(finish);
      } catch (error) {
        finish(null);
      }
    });
  }

  function sampleImage(url) {
    return withTimeout((finish) => {
      const image = new globalScope.Image();
      image.crossOrigin = "anonymous";
      image.addEventListener("load", () => {
        try {
          finish(sampleDrawable(image, image.naturalWidth, image.naturalHeight));
        } catch (error) {
          finish(null);
        }
      }, { once: true });
      image.addEventListener("error", () => finish(null), { once: true });
      image.src = url;
    });
  }

  function sampleVideo(url) {
    return withTimeout((finish) => {
      const video = globalScope.document.createElement("video");
      video.crossOrigin = "anonymous";
      video.muted = true;
      video.playsInline = true;
      video.preload = "auto";
      video.addEventListener("loadeddata", () => {
        try {
          finish(sampleDrawable(video, video.videoWidth, video.videoHeight));
        } catch (error) {
          finish(null);
        }
      }, { once: true });
      video.addEventListener("error", () => finish(null), { once: true });
      video.src = url;
      video.load();
    });
  }

  function rememberSample(key, promise) {
    if (sampleCache.size >= MAX_CACHE_ENTRIES) {
      sampleCache.delete(sampleCache.keys().next().value);
    }
    sampleCache.set(key, promise);
    return promise;
  }

  function sampleMediaColor(url, mediaType = "image") {
    const normalizedUrl = String(url || "").trim();
    if (!normalizedUrl || !globalScope.document) return Promise.resolve(null);
    const type = mediaType === "video" ? "video" : "image";
    const key = `${type}:${normalizedUrl}`;
    if (sampleCache.has(key)) return sampleCache.get(key);
    const samplePromise = (type === "video" ? sampleVideo(normalizedUrl) : sampleImage(normalizedUrl))
      .catch(() => null);
    return rememberSample(key, samplePromise);
  }

  function clearColorCache() {
    sampleCache.clear();
  }

  const api = {
    SAFE_KHAKI,
    SAFE_DARK,
    SAFE_LIGHT,
    clearColorCache,
    dominantColorFromPixels,
    getFillMode,
    hasLuminanceConflict,
    relativeLuminance,
    resolveFillColor,
    resolveVisualBackground,
    safeBackgroundFor,
    sampleMediaColor,
  };

  globalScope.CORDColorFill = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
}(typeof globalThis !== "undefined" ? globalThis : this));
