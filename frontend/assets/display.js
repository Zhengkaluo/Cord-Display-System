const scenes = [...document.querySelectorAll("[data-scene]")];
const visualPanels = [...document.querySelectorAll("[data-visual-panel]")];
const connections = [...document.querySelectorAll("[data-connection]")];
const musicScene = document.querySelector('[data-scene="now_playing"]');
const musicLogo = musicScene.querySelector(".music-logo");
const christmasLogos = [...musicLogo.querySelectorAll("[data-christmas-logo]")];
const trackTitle = document.querySelector("[data-track-title]");
const artistNotice = document.querySelector("[data-artist-notice]");
const fullscreenScenes = [...document.querySelectorAll("[data-fullscreen-scene]")];
const colorFill = window.CORDColorFill;
const fullscreenFit = window.CORDFullscreenFit;
const snowmanDisplay = window.CORDSnowman?.createDisplay(musicScene.querySelector("[data-snowman-stage]"));
const VISUAL_ASPECT_RATIOS = {
  "1:1": 1,
  "3:4": 3 / 4,
  "4:3": 4 / 3,
  "2:3": 2 / 3,
  "9:16": 9 / 16,
  "9:19.5": 9 / 19.5,
};
const VISUAL_SIZE_HEIGHTS = {
  mini: 30,
  tiny: 42,
  small: 55,
  medium: 72,
  large: 88,
  fill: 100,
};
const TRACK_TITLE_SIZES = [108, 96, 84, 72, 60, 48];
const NOTICE_TITLE_SIZES = [64, 56, 48];
let visualBackgroundSignature = "";
let visualBackgroundRequest = 0;
let fullscreenBackgroundRequest = 0;
let latestState = null;

function setText(selector, value, fallback = "—") {
  document.querySelectorAll(selector).forEach((element) => {
    element.textContent = value || fallback;
  });
}

function setLines(selector, value, fallback = "—") {
  document.querySelectorAll(selector).forEach((element) => {
    element.replaceChildren();
    String(value || fallback).split(/\r?\n/).forEach((line, index) => {
      if (index) element.append(document.createElement("br"));
      element.append(document.createTextNode(line));
    });
  });
}

function setScopedText(scope, selector, value, fallback = "—") {
  const element = scope.querySelector(selector);
  if (element) element.textContent = value || fallback;
}

function setScopedLines(scope, selector, value, fallback = "—") {
  const element = scope.querySelector(selector);
  if (!element) return;
  element.replaceChildren();
  String(value || fallback).split(/\r?\n/).forEach((line, index) => {
    if (index) element.append(document.createElement("br"));
    element.append(document.createTextNode(line));
  });
}

function formatTime(value) {
  if (!Number.isFinite(value) || value < 0) return "—:—";
  const seconds = Math.floor(value);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function displayTrackTitle(title, artist) {
  const credit = title.match(/^(.+?)(?:\s*([(\[（])\s*|\s+)(?:feat(?:uring)?|ft)\.?\s+(.+)$/i);
  if (!credit) return title;

  const [, mainTitle, opening, suffix] = credit;
  const closing = { "(": ")", "[": "]", "（": "）" }[opening];
  if (closing && !suffix.endsWith(closing)) return title;
  const guests = closing ? suffix.slice(0, -1) : suffix;
  if (/[()[\]（）]/.test(guests)) return title;

  // Split explicit credit lists while preserving commas and ampersands inside artist names.
  const normalize = (value) => value.normalize("NFKC").toLowerCase().trim().replace(/\s+/g, " ");
  const listed = new Set(normalize(artist).split(/\s*(?:\/|、|;)\s*|\s+(?:feat(?:uring)?|ft)\.?\s+/));
  const names = normalize(guests);
  const allListed = names && (listed.has(names)
    || names.split(/\s*[,/&+、;]\s*/).every((name) => name && listed.has(name)));
  return allListed ? mainTitle.trimEnd() : title;
}

function fitTrackTitle() {
  const sizes = musicScene.classList.contains("has-artist-notice") ? NOTICE_TITLE_SIZES : TRACK_TITLE_SIZES;
  trackTitle.classList.remove("is-clamped");
  for (const size of sizes) {
    trackTitle.style.setProperty("--track-title-size", size);
    const lineHeight = parseFloat(getComputedStyle(trackTitle).lineHeight);
    if (trackTitle.getBoundingClientRect().height <= 2 * lineHeight + 1) return;
  }
  trackTitle.classList.add("is-clamped");
}

function setConnection(status) {
  connections.forEach((element) => {
    element.textContent = status === "online" ? "LIVE" : "RECONNECTING";
    element.classList.toggle("is-online", status === "online");
    element.classList.toggle("is-offline", status !== "online");
  });
}

function resetVisualBackground(state = "fallback") {
  visualPanels.forEach((panel) => {
    panel.style.setProperty("--visual-fill-color", colorFill?.SAFE_KHAKI || "#D9C486");
    panel.classList.remove("is-safe-bg");
    panel.dataset.fillState = state;
    panel.dataset.fillColor = colorFill?.SAFE_KHAKI || "#D9C486";
  });
}

async function updateVisualBackground(url, mediaType, config) {
  const mode = colorFill?.getFillMode("now_playing", config) || "analogous";
  const thresholdValue = Number(config.visual_bg_conflict_threshold);
  const threshold = Number.isFinite(thresholdValue) ? thresholdValue : 0.15;
  const signature = `${mediaType}:${url}|${mode}|${threshold}`;
  if (signature === visualBackgroundSignature) return;
  visualBackgroundSignature = signature;
  const request = ++visualBackgroundRequest;
  resetVisualBackground(url ? "sampling" : "fallback");
  if (!url || !colorFill) return;

  const sample = await colorFill.sampleMediaColor(url, mediaType);
  if (request !== visualBackgroundRequest) return;
  const resolved = colorFill.resolveVisualBackground(sample, {
    mode,
    threshold,
    defaultBackground: colorFill.SAFE_KHAKI,
  });
  visualPanels.forEach((panel) => {
    panel.style.setProperty("--visual-fill-color", resolved.color);
    panel.classList.toggle("is-safe-bg", resolved.conflict);
    panel.dataset.fillState = resolved.fallback
      ? "fallback"
      : (resolved.conflict ? "safe" : "sampled");
    panel.dataset.fillMode = resolved.mode;
    panel.dataset.fillColor = resolved.color;
  });
}

function renderVisual(state) {
  const previousImage = musicScene.querySelector("[data-visual-image]");
  const previousBounds = previousImage?.getBoundingClientRect();
  const previousSource = previousImage?.getAttribute("src");
  const track = state.track || {};
  const config = state.config || {};
  const display = state.display || {};

  // R9 左侧中段插播：midinsert_active 时用插播素材覆盖常态左侧视觉（沿用 R6.1 定宽居中，右侧不受影响）。
  const midActive = Boolean(display.midinsert_active);
  const midUrl = String(display.midinsert_media_url || "");
  const midIsVideo = display.midinsert_media_type === "video" && midUrl;

  const mode = midActive
    ? (midIsVideo ? "video" : "image")
    : (config.visual_mode || "album_cover");
  const customUrl = midActive ? midUrl : String(config.visual_url || "");
  const useVideo = midActive ? midIsVideo : (mode === "video" && customUrl);
  const imageUrl = midActive
    ? (midIsVideo ? "" : midUrl)
    : (mode === "image" ? customUrl : String(track.cover_url || ""));
  const configuredAspect = midActive
    ? String(display.midinsert_aspect || "1:1")
    : String(config.visual_aspect || "1:1");
  const aspect = (!midActive && mode === "album_cover") || (!midActive && !VISUAL_ASPECT_RATIOS[configuredAspect])
    ? "1:1"
    : configuredAspect;
  const sizeKey = midActive ? display.midinsert_size : config.visual_size;
  const size = VISUAL_SIZE_HEIGHTS[sizeKey] ? sizeKey : "medium";
  const height = VISUAL_SIZE_HEIGHTS[size];
  const aspectValue = midActive ? Number(aspect) || 1 : VISUAL_ASPECT_RATIOS[aspect];
  const width = height * aspectValue;

  // R6.1：左栏改为定宽背景板，宽度不再随素材变化，右侧信息区宽度随之固定。
  // 素材按 visual_size 的高度在板内居中缩放，档位越小四周留白越多。
  musicScene.style.setProperty("--visual-panel-padding", "0vw");
  musicScene.style.setProperty("--visual-height", `${height}vh`);
  musicScene.style.setProperty("--visual-width", `${width}vh`);
  musicScene.style.setProperty("--visual-aspect", aspect.replace(":", " / "));
  musicScene.dataset.visualAspect = aspect;
  musicScene.dataset.visualSize = size;

  // R6.1：画廊边框——仅 album_cover 且非 fill 档、visual_frame 非 none 时生效；自定义 image/video 与插播素材不加。
  const frameOption = String(config.visual_frame || "none");
  const frame = (!midActive && mode === "album_cover" && size !== "fill" && frameOption !== "none")
    ? frameOption
    : "none";

  visualPanels.forEach((panel) => {
    const art = panel.querySelector("[data-visual-art]");
    const image = panel.querySelector("[data-visual-image]");
    const video = panel.querySelector("[data-visual-video]");
    panel.classList.toggle("is-video", useVideo);
    panel.setAttribute(
      "aria-label",
      useVideo ? "自定义循环视频" : (mode === "image" ? "自定义图片" : "专辑封面")
    );
    if (art) art.dataset.frame = frame;
    if (useVideo) {
      if (video.getAttribute("src") !== customUrl) {
        video.src = customUrl;
        video.load();
      }
      return;
    }
    video.pause();
    if (image.getAttribute("src") !== imageUrl) {
      panel.querySelectorAll("[data-outgoing-image]").forEach(element => element.remove());
      if (previousSource && previousBounds?.width && image.complete && image.naturalWidth > 0) {
        const outgoing = image.cloneNode();
        outgoing.removeAttribute("data-visual-image");
        outgoing.setAttribute("data-outgoing-image", "");
        outgoing.style.cssText = `position:fixed;left:${previousBounds.left}px;top:${previousBounds.top}px;width:${previousBounds.width}px;height:${previousBounds.height}px;object-fit:contain;pointer-events:none;z-index:1;`;
        panel.append(outgoing);
        const fade = outgoing.animate([{ opacity: 1 }, { opacity: 0 }], {
          duration: Number(config.transition_ms ?? 750), easing: "ease-in-out", fill: "forwards",
        });
        fade.finished.then(() => outgoing.remove(), () => outgoing.remove());
      }
      image.style.visibility = "hidden";
      image.onload = () => {
        if (image.getAttribute("src") === imageUrl) {
          image.style.visibility = "";
          image.getAnimations().forEach(animation => animation.cancel());
          image.animate([{ opacity: 0 }, { opacity: 1 }], {
            duration: Number(config.transition_ms ?? 750), easing: "ease-in-out",
          });
        }
      };
      if (imageUrl) image.src = imageUrl;
      else image.removeAttribute("src");
    }
    art.classList.toggle("has-cover", Boolean(imageUrl));
  });
  updateVisualBackground(useVideo ? customUrl : imageUrl, useVideo ? "video" : "image", config);
}

function applyFullscreenFit(scene) {
  const media = scene.querySelector("[data-fullscreen-video]:not([hidden]), [data-fullscreen-image]:not([hidden])");
  const panel = scene.querySelector("[data-fullscreen-panel]");
  if (!media || !panel || !fullscreenFit) return;
  const isVideo = media.tagName === "VIDEO";
  const mediaWidth = isVideo ? media.videoWidth : media.naturalWidth;
  const mediaHeight = isVideo ? media.videoHeight : media.naturalHeight;
  const result = fullscreenFit.resolveFit(
    mediaWidth,
    mediaHeight,
    window.innerWidth,
    window.innerHeight,
    scene._fitThreshold,
    scene.dataset.scene === "ambient"
  );
  panel.style.setProperty("--fullscreen-object-fit", result.fit);
  panel.dataset.fit = result.fit;
  panel.dataset.aspectDifference = result.difference === null
    ? "unknown"
    : result.difference.toFixed(4);
  scene.classList.toggle("is-contain", result.fit === "contain");
  scene.classList.toggle("is-cover", result.fit === "cover");
}

async function updateFullscreenBackground(scene, url, mediaType, config) {
  const panel = scene.querySelector("[data-fullscreen-panel]");
  if (!panel) return;
  const mode = colorFill?.getFillMode(scene.dataset.scene, config) || "analogous";
  const signature = `${mediaType}:${url}|${mode}`;
  if (panel.dataset.backgroundSignature === signature) return;
  panel.dataset.backgroundSignature = signature;
  const request = ++fullscreenBackgroundRequest;
  panel.dataset.backgroundRequest = String(request);
  panel.style.setProperty("--fullscreen-fill-color", colorFill?.SAFE_KHAKI || "#D9C486");
  panel.dataset.fillState = url ? "sampling" : "fallback";
  if (!url || !colorFill) return;

  const sample = await colorFill.sampleMediaColor(url, mediaType);
  if (panel.dataset.backgroundRequest !== String(request)) return;
  const resolved = colorFill.resolveVisualBackground(sample, {
    mode,
    threshold: 0,
    defaultBackground: colorFill.SAFE_KHAKI,
  });
  panel.style.setProperty("--fullscreen-fill-color", resolved.color);
  panel.dataset.fillState = resolved.fallback ? "fallback" : "sampled";
  panel.dataset.fillMode = resolved.mode;
  panel.dataset.fillColor = resolved.color;
}

function renderFullscreenScene(scene, content, config, options = {}) {
  const image = scene.querySelector("[data-fullscreen-image]");
  const video = scene.querySelector("[data-fullscreen-video]");
  const fallback = scene.querySelector("[data-fullscreen-fallback]");
  const url = String(content.media_url || content.image_url || "");
  const mediaType = (options.mediaType || content.media_type) === "video" ? "video" : "image";
  const useVideo = Boolean(url) && mediaType === "video" && video;
  const hasMedia = Boolean(url);
  scene._fitThreshold = Number(config.fullscreen_fit_threshold ?? 0.05);
  scene.classList.toggle("has-media", hasMedia);

  setScopedText(scene, "[data-fullscreen-eyebrow]", content.eyebrow, "CORD UPDATE");
  setScopedLines(scene, "[data-fullscreen-title]", content.title, "CORD");
  setScopedLines(scene, "[data-fullscreen-details]", content.details, "");
  setScopedText(scene, "[data-fullscreen-callout]", content.callout, "");
  setScopedText(scene, "[data-fullscreen-footer]", content.footer, "CORD COFFEE");

  if (video) {
    video.hidden = !useVideo;
    if (!useVideo) video.pause();
  }
  image.hidden = !hasMedia || useVideo;

  const media = useVideo ? video : image;
  if (hasMedia && media) {
    const updateReadiness = () => {
      if (media.hidden || media.getAttribute("src") !== url) return;
      const ready = useVideo ? !video.error && video.readyState >= 2 : image.complete && image.naturalWidth > 0;
      if (fallback) fallback.hidden = ready;
      applyFullscreenFit(scene);
    };
    if (useVideo) video.onloadeddata = updateReadiness;
    else image.onload = updateReadiness;
    media.onerror = updateReadiness;
    if (media.getAttribute("src") !== url) {
      media.src = url;
      if (useVideo) media.load();
    }
    updateReadiness();
  } else {
    if (fallback) fallback.hidden = false;
    const panel = scene.querySelector("[data-fullscreen-panel]");
    if (panel) {
      panel.dataset.fit = "fallback";
      panel.dataset.aspectDifference = "unknown";
    }
    scene.classList.remove("is-contain", "is-cover");
  }
  updateFullscreenBackground(scene, url, mediaType, config);
}

function renderFullscreenScenes(state) {
  const config = state.config || {};
  fullscreenScenes.forEach((scene) => {
    const mode = scene.dataset.scene;
    if (mode === "ambient") {
      renderFullscreenScene(scene, {
        image_url: config.ambient_media_url || "",
      }, config, { mediaType: config.ambient_media_type || "image" });
      return;
    }
    renderFullscreenScene(scene, state.content?.[mode] || {}, config);
  });
}

function renderScene(mode, transitionMs) {
  const safeMode = ["now_playing", "promotion", "store_event", "ambient"].includes(mode)
    ? mode
    : "now_playing";
  document.documentElement.style.setProperty("--transition-ms", `${transitionMs}ms`);
  scenes.forEach((scene) => {
    const active = scene.dataset.scene === safeMode;
    scene.classList.toggle("is-active", active);
    scene.setAttribute("aria-hidden", active ? "false" : "true");
  });
}

function syncVisibleVideos(state) {
  document.querySelectorAll("[data-visual-video], [data-fullscreen-video]").forEach((video) => {
    const scene = video.closest("[data-scene]");
    const visualVideo = video.hasAttribute("data-visual-video");
    const visible = scene?.dataset.scene === state.display?.mode && !video.hidden
      && (!visualVideo || video.closest("[data-visual-panel]")?.classList.contains("is-video"));
    const signature = `${video.getAttribute("src")}|${visualVideo ? state.display?.midinsert_ends_at || "visual" : state.display?.insert_ends_at || state.display?.display_item_id || "manual"}`;
    if (visible) {
      if (!video._wasVisible || video._playSignature !== signature) {
        try { video.currentTime = 0; } catch (_) {}
        video._playSignature = signature;
      }
      video.muted = true;
      video.play().catch(() => {});
    } else video.pause();
    video._wasVisible = visible;
  });
}

function renderMusicLogo(state, regularPlayback) {
  const variant = state.config?.right_bg_variant === "bright" ? "bright" : "dark";
  const christmasLogo = regularPlayback && state.config?.christmas_logo_enabled === true
    ? christmasLogos.find((image) => image.dataset.christmasLogo === variant)
    : null;
  const loaded = christmasLogo?.complete && christmasLogo.naturalWidth > 0;
  for (const image of christmasLogos) image.hidden = !loaded || image !== christmasLogo;
  musicLogo.classList.toggle("has-christmas-logo", Boolean(loaded));
}

for (const image of christmasLogos) {
  image.addEventListener("load", () => {
    if (latestState) renderMusicLogo(latestState, isRegularPlayback(latestState));
  });
}

function isRegularPlayback(state) {
  return state.display?.mode === "now_playing" && !state.display.midinsert_active;
}

function render(state) {
  const previous = latestState;
  latestState = state;
  const track = state.track || {};
  const notice = state.content?.artist_notice || {};
  setText("[data-track-artist]", track.artist);
  setText("[data-track-album]", track.album, "Unknown album");
  setText("[data-position]", formatTime(track.position));
  setText("[data-duration]", formatTime(track.duration));
  setText("[data-playback-status]", String(track.playback_status || "waiting").toUpperCase());
  setText("[data-source]", `${track.app_name || "unknown player"} · ${state.system?.source || "local source"}`.toUpperCase());
  setText("[data-revision]", `REV ${state.revision ?? "—"}`);

  setText("[data-notice-eyebrow]", notice.eyebrow, "ARTIST IN TOWN");
  setText("[data-notice-date-time]", `${notice.date_label || "DATE TBA"} · ${notice.time_label || "TBA"}`);
  setText("[data-notice-location]", `${notice.venue || "VENUE TBA"} · ${notice.city || "CITY TBA"}`);
  const noticeFooter = artistNotice.querySelector("[data-notice-footer]");
  const footer = notice.footer?.trim();
  noticeFooter.hidden = !footer || ["UPCOMING PERFORMANCE", "UPCOMING PERFORMANCE · VERIFIED LISTING"].includes(footer);
  noticeFooter.textContent = footer || "";
  const hasArtistNotice = Boolean(state.display?.artist_event_id);
  artistNotice.hidden = !hasArtistNotice;
  musicScene.classList.toggle("has-artist-notice", hasArtistNotice);
  musicScene.classList.toggle("is-right-bright", state.config?.right_bg_variant === "bright");
  if (!previous || track.title !== previous.track?.title || track.artist !== previous.track?.artist
      || hasArtistNotice !== Boolean(previous.display?.artist_event_id)) {
    trackTitle.textContent = displayTrackTitle(track.title || "No track information", track.artist || "");
    fitTrackTitle();
  }

  const duration = Number(track.duration);
  const position = Number(track.position);
  // 进度条兜底：QQ音乐 SMTC 对部分曲目（长曲/VIP/切歌瞬间）会上报错误的 duration，
  // 常表现为 position 超过 duration。此时判为不可靠时长，进度条不画满、退化为不确定态（0），
  // 待 SMTC 修正 duration 后自然恢复，避免个别脏数据把进度条 clamp 成 100% 假装播完。
  const durationReliable = Number.isFinite(duration) && duration > 0
    && Number.isFinite(position) && position <= duration + 2;
  const progress = durationReliable
    ? Math.max(0, Math.min(100, (position / duration) * 100))
    : 0;
  document.querySelectorAll("[data-progress]").forEach((bar) => {
    bar.style.width = `${progress}%`;
  });

  renderVisual(state);
  renderFullscreenScenes(state);
  renderScene(state.display?.mode, Number(state.config?.transition_ms ?? 750));
  syncVisibleVideos(state);
  const regularPlayback = isRegularPlayback(state);
  renderMusicLogo(state, regularPlayback);
  snowmanDisplay?.sync(state.config?.snowman, regularPlayback);
}

async function loadInitialState() {
  const response = await fetch("/api/state", { cache: "no-store" });
  if (!response.ok) throw new Error(`state request failed: ${response.status}`);
  render(await response.json());
}

function connectEvents() {
  const source = new EventSource("/api/events");
  source.addEventListener("open", () => setConnection("online"));
  source.addEventListener("state", (event) => render(JSON.parse(event.data)));
  source.addEventListener("error", () => setConnection("offline"));
}

loadInitialState().catch(() => setConnection("offline"));
connectEvents();

let resizeFrame = 0;
window.addEventListener("resize", () => {
  window.cancelAnimationFrame(resizeFrame);
  resizeFrame = window.requestAnimationFrame(() => {
    fitTrackTitle();
    if (latestState) renderFullscreenScenes(latestState);
  });
});
