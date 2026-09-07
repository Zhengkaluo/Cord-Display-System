(function initializeFullscreenFit(globalScope) {
  "use strict";

  function finitePositive(value) {
    const number = Number(value);
    return Number.isFinite(number) && number > 0 ? number : null;
  }

  function resolveFit(
    mediaWidth,
    mediaHeight,
    viewportWidth,
    viewportHeight,
    threshold = 0.05,
    forceContain = false
  ) {
    const width = finitePositive(mediaWidth);
    const height = finitePositive(mediaHeight);
    const screenWidth = finitePositive(viewportWidth);
    const screenHeight = finitePositive(viewportHeight);
    const safeThreshold = Math.min(1, Math.max(0, Number(threshold) || 0));

    if (!width || !height || !screenWidth || !screenHeight) {
      return {
        fit: "contain",
        difference: null,
        mediaAspect: null,
        screenAspect: null,
      };
    }

    const mediaAspect = width / height;
    const screenAspect = screenWidth / screenHeight;
    const difference = Math.abs(mediaAspect - screenAspect) / screenAspect;
    return {
      fit: !forceContain && difference <= safeThreshold ? "cover" : "contain",
      difference,
      mediaAspect,
      screenAspect,
    };
  }

  const api = { resolveFit };
  globalScope.CORDFullscreenFit = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
}(typeof globalThis !== "undefined" ? globalThis : this));
