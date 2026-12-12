const form = document.querySelector("#track-form");
const message = document.querySelector("#form-message");
const stateJson = document.querySelector("#state-json");
const connection = document.querySelector("#connection");
const togglePlay = document.querySelector("#toggle-play");
const visualForm = document.querySelector("#visual-form");
const visualMessage = document.querySelector("#visual-message");
const visualPreviewArt = document.querySelector("#visual-preview-art");
const visualPreviewVideo = document.querySelector("#visual-preview-video");
const sceneMessage = document.querySelector("#scene-message");
const schedulerForm = document.querySelector("#scheduler-form");
const schedulerMessage = document.querySelector("#scheduler-message");
const ambientForm = document.querySelector("#ambient-form");
const ambientMessage = document.querySelector("#ambient-message");
const artistEventForm = document.querySelector("#artist-event-form");
const eventMessage = document.querySelector("#event-message");
const eventTableBody = document.querySelector("#event-table-body");
const eventMatchStatus = document.querySelector("#event-match-status");
const displayItemForm = document.querySelector("#display-item-form");
const displayItemMessage = document.querySelector("#display-item-message");
const displayItemTableBody = document.querySelector("#display-item-table-body");
const displayItemImagePreview = document.querySelector("#display-item-image-preview");
const christmasLogoEnabled = document.querySelector("#christmas-logo-enabled");
const christmasLogoMessage = document.querySelector("#christmas-logo-message");
const snowmanEditor = window.CORDSnowman?.createEditor(document.querySelector("[data-snowman-editor]"), postJSON);

const playlist = [
  { title: "Subterranean Homesick Alien", artist: "Radiohead", album: "OK Computer", duration: 267 },
  { title: "Friday Morning", artist: "Khruangbin", album: "The Universe Smiles Upon You", duration: 158 },
  { title: "People Everywhere (Still Alive)", artist: "Khruangbin", album: "The Universe Smiles Upon You", duration: 472 },
  { title: "A Walk", artist: "Tycho", album: "Dive", duration: 316 },
];
const VISUAL_ASPECT_RATIOS = {
  "1:1": 1,
  "3:4": 3 / 4,
  "4:3": 4 / 3,
  "2:3": 2 / 3,
  "9:16": 9 / 16,
  "9:19.5": 9 / 19.5,
};

let latestState = null;
let christmasLogoState = null;
let christmasLogoSaving = false;
let playlistIndex = 0;
let formInitialized = false;
let visualFormInitialized = false;
let schedulerFormInitialized = false;
let ambientFormInitialized = false;
let artistEvents = [];
let displayItems = [];
let displayItemPreviewObjectUrl = "";
let activeContentCategory = "store_event";

function setConnection(status) {
  connection.textContent = status === "online" ? "LIVE" : "RECONNECTING";
  connection.classList.toggle("is-online", status === "online");
  connection.classList.toggle("is-offline", status !== "online");
}

function formatTime(value) {
  if (!Number.isFinite(value)) return "—";
  const seconds = Math.floor(value);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function greatestCommonDivisor(left, right) {
  let a = Math.abs(Math.round(left));
  let b = Math.abs(Math.round(right));
  while (b) {
    [a, b] = [b, a % b];
  }
  return a || 1;
}

function formatAspectRatio(width, height) {
  const divisor = greatestCommonDivisor(width, height);
  return `${Math.round(width) / divisor}:${Math.round(height) / divisor}`;
}

function resolveVisualAspectDimensions(width, height, selectedAspect) {
  const actual = width / height;
  const matches = Object.entries(VISUAL_ASPECT_RATIOS)
    .map(([aspect, expected]) => ({
      aspect,
      difference: Math.abs(actual - expected) / expected,
    }))
    .sort((left, right) => left.difference - right.difference);
  const matchedAspect = matches[0]?.difference <= 0.03 ? matches[0].aspect : "";
  const actualLabel = matchedAspect || formatAspectRatio(width, height);

  if (!matchedAspect) {
    throw new Error(`素材实际宽高比为 ${actualLabel}，不符合允许的比例。请选择 1:1、3:4、4:3、2:3、9:16 或 9:19.5 的素材。`);
  }

  return {
    actualLabel,
    matchedAspect,
    previousAspect: selectedAspect,
    changed: selectedAspect !== matchedAspect,
  };
}

function mediaFileDimensions(file) {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const isVideo = file.type.startsWith("video/") || /\.(m4v|mov|mp4|webm)$/i.test(file.name);
    const media = document.createElement(isVideo ? "video" : "img");
    if (isVideo) media.preload = "metadata";
    const cleanup = () => URL.revokeObjectURL(objectUrl);
    const succeed = () => {
      const width = isVideo ? media.videoWidth : media.naturalWidth;
      const height = isVideo ? media.videoHeight : media.naturalHeight;
      cleanup();
      if (!width || !height) reject(new Error("无法读取素材尺寸，请换一个文件。"));
      else resolve({ width, height });
    };
    media.addEventListener(isVideo ? "loadedmetadata" : "load", succeed, { once: true });
    media.addEventListener("error", () => {
      cleanup();
      reject(new Error("无法读取素材尺寸，请换一个文件。"));
    }, { once: true });
    media.src = objectUrl;
  });
}

async function resolveVisualAspect(file, selectedAspect) {
  const { width, height } = await mediaFileDimensions(file);
  return resolveVisualAspectDimensions(width, height, selectedAspect);
}

function renderVisualPreview(mode, visualUrl, track = {}) {
  const imageUrl = mode === "album_cover" ? String(track.cover_url || "") : String(visualUrl || "");
  const useVideo = mode === "video" && Boolean(visualUrl);
  visualPreviewVideo.style.display = useVideo ? "block" : "none";
  visualPreviewArt.style.display = useVideo ? "none" : "block";

  if (useVideo) {
    if (visualPreviewVideo.getAttribute("src") !== visualUrl) {
      visualPreviewVideo.src = visualUrl;
      visualPreviewVideo.load();
    }
    visualPreviewVideo.play().catch(() => {});
    return;
  }

  visualPreviewVideo.pause();
  visualPreviewArt.style.backgroundImage = imageUrl
    ? `url(${JSON.stringify(imageUrl)})`
    : "";
  visualPreviewArt.style.backgroundSize = imageUrl ? "cover" : "";
}

function render(state) {
  latestState = state;
  const track = state.track || {};
  document.querySelector("#revision").textContent = `REV ${state.revision ?? "—"}`;
  document.querySelector("#display-mode").textContent = state.display?.mode || "—";
  document.querySelectorAll("[data-scene-mode]").forEach((button) => {
    button.classList.toggle(
      "is-active",
      state.display?.control_mode === "manual" && button.dataset.sceneMode === state.display?.mode
    );
  });
  document.querySelector("[data-control-mode='auto']").classList.toggle(
    "is-active",
    state.display?.control_mode === "auto"
  );
  if (state.display?.control_mode === "auto" && state.display?.insert_source === "scheduler") {
    eventMatchStatus.textContent = `自动插播：${state.display.display_item_name || "活动／推荐"} · ${state.display.insert_duration_seconds || "—"} 秒。结束后回到最新曲目。`;
    eventMatchStatus.classList.add("has-match");
  } else if (state.display?.control_mode === "auto" && state.display?.artist_event_id) {
    eventMatchStatus.textContent = `自动匹配：${state.display.matched_artist || track.artist || "当前音乐人"} → ${state.content?.artist_notice?.venue || "演出提示"} · ${state.content?.artist_notice?.date_label || ""}`;
    eventMatchStatus.classList.add("has-match");
  } else if (state.display?.control_mode === "auto") {
    eventMatchStatus.textContent = `自动匹配：${track.artist || "当前音乐人"} 未命中有效演出，显示普通播放界面。`;
    eventMatchStatus.classList.remove("has-match");
  } else if (state.display?.artist_event_id) {
    eventMatchStatus.textContent = `手动预览：${state.display.matched_artist || track.artist || "音乐人"} 的演出信息已并入正在播放右侧。`;
    eventMatchStatus.classList.add("has-match");
  } else {
    eventMatchStatus.textContent = `当前为手动预览：${state.display?.mode || "—"}。完成后请恢复自动匹配。`;
    eventMatchStatus.classList.remove("has-match");
  }
  document.querySelector("#source-mode").textContent = state.config?.source_mode || "—";
  document.querySelector("#platform").textContent = state.system?.platform || "—";
  document.querySelector("#source-status").textContent = `${state.system?.connection || "—"} · ${state.system?.message || ""}`;
  document.querySelector("#player-app").textContent = track.app_name || "—";
  document.querySelector("#current-track").textContent = `${track.title || "—"} — ${track.artist || "—"}`;
  document.querySelector("#current-playback").textContent = `${track.playback_status || "—"} · ${formatTime(track.position)} / ${formatTime(track.duration)}`;
  document.querySelector("#position-accuracy").textContent = track.position_accuracy || "—";
  document.querySelector("#updated-at").textContent = state.updated_at || "—";
  const visualMode = state.config?.visual_mode || "album_cover";
  const visualUrl = state.config?.visual_url || "";
  document.querySelector("#current-visual-mode").textContent = visualMode.replace("_", " ").toUpperCase();
  stateJson.textContent = JSON.stringify(state, null, 2);
  togglePlay.textContent = track.is_playing ? "暂停" : "播放";

  if (!formInitialized) {
    form.elements.title.value = track.title || "";
    form.elements.artist.value = track.artist || "";
    form.elements.album.value = track.album || "";
    form.elements.position.value = track.position ?? "";
    form.elements.duration.value = track.duration ?? "";
    formInitialized = true;
  }

  if (!visualFormInitialized) {
    visualForm.elements.visual_mode.value = visualMode;
    visualForm.elements.visual_url.value = visualUrl;
    visualForm.elements.visual_aspect.value = state.config?.visual_aspect || "1:1";
    visualForm.elements.visual_size.value = state.config?.visual_size || "medium";
    visualForm.elements.visual_frame.value = state.config?.visual_frame || "none";
    visualForm.elements.visual_bg_conflict_threshold.value = state.config?.visual_bg_conflict_threshold ?? 0.15;
    visualForm.elements.right_bg_variant.value = state.config?.right_bg_variant || "dark";
    visualForm.elements.bg_fill_mode.value = state.config?.bg_fill_mode || "analogous";
    visualForm.elements.fullscreen_fit_threshold.value = state.config?.fullscreen_fit_threshold ?? 0.05;
    visualFormInitialized = true;
  }
  if (!schedulerFormInitialized) {
    schedulerForm.elements.auto_insert_enabled.checked = Boolean(state.config?.auto_insert_enabled);
    schedulerForm.elements.insert_min_interval_minutes.value = state.config?.insert_min_interval_minutes ?? 20;
    schedulerForm.elements.non_music_hourly_max_percent.value = state.config?.non_music_hourly_max_percent ?? 10;
    schedulerForm.elements.insert_min_song_seconds.value = state.config?.insert_min_song_seconds ?? 240;
    schedulerForm.elements.insert_at_percent.value = state.config?.insert_at_percent ?? 50;
    schedulerForm.elements.midinsert_enabled.checked = Boolean(state.config?.midinsert_enabled);
    schedulerForm.elements.duration_min_seconds.value = state.config?.duration_min_seconds ?? 30;
    schedulerForm.elements.duration_max_seconds.value = state.config?.duration_max_seconds ?? 1800;
    schedulerFormInitialized = true;
  }
  if (!ambientFormInitialized) {
    ambientForm.elements.ambient_media_type.value = state.config?.ambient_media_type || "image";
    ambientForm.elements.ambient_media_url.value = state.config?.ambient_media_url || "";
    ambientFormInitialized = true;
  }
  const scheduler = state.scheduler || {};
  document.querySelector("#scheduler-diagnostics").textContent = [
    state.display?.control_mode === "auto" ? "自动运行" : "手动模式 · 结束预览后请恢复自动",
    "中段最近检查：" + (scheduler.midinsert_reason || "等待更新"),
    "曲末最近检查：" + (scheduler.fullscreen_reason || "等待更新"),
    "上次自动中段：" + (scheduler.last_midinsert || "本次启动后暂无"),
    "上次自动全屏：" + (scheduler.last_fullscreen || "本次启动后暂无"),
    ...(scheduler.midinsert_cooldowns || []).map(item => item.name + " · 冷却剩余 " + Math.ceil(item.remaining_seconds / 60) + " 分钟"),
  ].join("\n");
  renderVisualPreview(visualMode, visualUrl, track);
  syncChristmasLogo(state);
  snowmanEditor?.sync(state);
}

function syncChristmasLogo(state) {
  const startedAt = state.system?.started_at;
  if (!christmasLogoState || startedAt !== christmasLogoState.startedAt || state.revision >= christmasLogoState.revision) {
    christmasLogoState = {
      startedAt,
      revision: state.revision,
      enabled: state.config?.christmas_logo_enabled === true,
    };
  }
  if (!christmasLogoSaving) {
    christmasLogoEnabled.checked = christmasLogoState.enabled;
    christmasLogoEnabled.disabled = false;
  }
}

christmasLogoEnabled.addEventListener("change", async () => {
  const enabled = christmasLogoEnabled.checked;
  christmasLogoSaving = true;
  christmasLogoEnabled.disabled = true;
  christmasLogoMessage.textContent = "正在保存…";
  try {
    syncChristmasLogo(await postJSON("/api/christmas-logo", { enabled }));
    christmasLogoMessage.textContent = enabled ? "圣诞 Logo 已开启。" : "已切回常规 Logo。";
  } catch (error) {
    christmasLogoMessage.textContent = `保存失败：${error.message}`;
  } finally {
    christmasLogoSaving = false;
    christmasLogoEnabled.checked = christmasLogoState.enabled;
    christmasLogoEnabled.disabled = false;
  }
});

async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `request failed: ${response.status}`);
  return result;
}

async function requestJSON(url, options = {}) {
  const response = await fetch(url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `request failed: ${response.status}`);
  return result;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(form);
  try {
    await postJSON("/api/mock/track", {
      title: String(data.get("title") || ""),
      artist: String(data.get("artist") || ""),
      album: String(data.get("album") || ""),
      position: data.get("position") === "" ? null : Number(data.get("position")),
      duration: data.get("duration") === "" ? null : Number(data.get("duration")),
    });
    message.textContent = "已推送到显示端。";
  } catch (error) {
    message.textContent = error.message;
  }
});

visualForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  let mode = visualForm.elements.visual_mode.value;
  let visualUrl = visualForm.elements.visual_url.value.trim();
  const file = visualForm.elements.media_file.files[0];
  let aspectResolution = null;

  try {
    if (file) {
      visualMessage.textContent = "正在检查素材比例…";
      aspectResolution = await resolveVisualAspect(file, visualForm.elements.visual_aspect.value);
      visualForm.elements.visual_aspect.value = aspectResolution.matchedAspect;
      visualMessage.textContent = "正在上传素材…";
      const uploadResponse = await fetch("/api/media", {
        method: "PUT",
        headers: {
          "Content-Type": file.type || "application/octet-stream",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: file,
      });
      const upload = await uploadResponse.json();
      if (!uploadResponse.ok) {
        throw new Error(upload.error || `upload failed: ${uploadResponse.status}`);
      }
      visualUrl = upload.url;
      mode = upload.media_type;
      visualForm.elements.visual_mode.value = mode;
      visualForm.elements.visual_url.value = visualUrl;
    }

    if (mode !== "album_cover" && !visualUrl) {
      throw new Error("自定义图片或视频需要先选择文件，或填写素材地址。");
    }
    await postJSON("/api/config", {
      visual_mode: mode,
      visual_url: visualUrl,
      visual_aspect: visualForm.elements.visual_aspect.value,
      visual_size: visualForm.elements.visual_size.value,
      visual_frame: visualForm.elements.visual_frame.value,
      visual_bg_conflict_threshold: Number(visualForm.elements.visual_bg_conflict_threshold.value),
      right_bg_variant: visualForm.elements.right_bg_variant.value,
      bg_fill_mode: visualForm.elements.bg_fill_mode.value,
      fullscreen_fit_threshold: Number(visualForm.elements.fullscreen_fit_threshold.value),
    });
    if (mode === "album_cover") {
      visualMessage.textContent = "已切换为跟随专辑封面。";
    } else if (aspectResolution?.changed) {
      visualMessage.textContent = `左侧视觉已更新。素材实际宽高比为 ${aspectResolution.actualLabel}，与原所选 ${aspectResolution.previousAspect} 不符，已自动调整为 ${aspectResolution.matchedAspect}。`;
    } else {
      visualMessage.textContent = aspectResolution
        ? `左侧视觉已更新。素材实际宽高比为 ${aspectResolution.actualLabel}。`
        : "左侧视觉已更新。";
    }
    visualForm.elements.media_file.value = "";
  } catch (error) {
    visualMessage.textContent = error.message;
  }
});

visualForm.elements.media_file.addEventListener("change", async () => {
  const file = visualForm.elements.media_file.files[0];
  if (!file) return;
  const selectedAspect = visualForm.elements.visual_aspect.value;
  visualMessage.textContent = "正在识别素材比例…";
  try {
    const resolution = await resolveVisualAspect(file, selectedAspect);
    visualForm.elements.visual_aspect.value = resolution.matchedAspect;
    visualMessage.textContent = resolution.changed
      ? `素材实际宽高比为 ${resolution.actualLabel}，与原所选 ${selectedAspect} 不符，已自动调整为 ${resolution.matchedAspect}。`
      : `素材实际宽高比为 ${resolution.actualLabel}，与所选比例一致。`;
  } catch (error) {
    visualMessage.textContent = error.message;
  }
});

visualForm.addEventListener("input", () => {
  if (!latestState) return;
  renderVisualPreview(
    visualForm.elements.visual_mode.value,
    visualForm.elements.visual_url.value.trim(),
    latestState.track || {}
  );
});

document.querySelector(".scene-buttons").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  try {
    if (button.dataset.controlMode === "auto") {
      await postJSON("/api/display", { control_mode: "auto" });
      sceneMessage.textContent = "已恢复自动运行：演出匹配和自然结束插播均按规则执行。";
    } else if (button.dataset.sceneMode) {
      await postJSON("/api/display", { mode: button.dataset.sceneMode, control_mode: "manual" });
      sceneMessage.textContent = `已切换到“${button.textContent.trim()}”手动预览。`;
    }
  } catch (error) {
    sceneMessage.textContent = error.message;
  }
});

schedulerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await postJSON("/api/config", {
      auto_insert_enabled: schedulerForm.elements.auto_insert_enabled.checked,
      insert_min_interval_minutes: Number(schedulerForm.elements.insert_min_interval_minutes.value || 0),
      non_music_hourly_max_percent: Number(schedulerForm.elements.non_music_hourly_max_percent.value || 0),
      insert_min_song_seconds: Number(schedulerForm.elements.insert_min_song_seconds.value || 0),
      insert_at_percent: Number(schedulerForm.elements.insert_at_percent.value || 0),
      midinsert_enabled: schedulerForm.elements.midinsert_enabled.checked,
      duration_min_seconds: Number(schedulerForm.elements.duration_min_seconds.value || 0),
      duration_max_seconds: Number(schedulerForm.elements.duration_max_seconds.value || 0),
    });
    schedulerMessage.textContent = "曲间插播规则已保存。";
  } catch (error) {
    schedulerMessage.textContent = error.message;
  }
});

ambientForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  let mediaType = ambientForm.elements.ambient_media_type.value;
  let mediaUrl = ambientForm.elements.ambient_media_url.value.trim();
  const file = ambientForm.elements.ambient_media_file.files[0];
  try {
    if (file) {
      ambientMessage.textContent = "正在上传门店宣传素材…";
      const uploadResponse = await fetch("/api/media", {
        method: "PUT",
        headers: {
          "Content-Type": file.type || "application/octet-stream",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: file,
      });
      const upload = await uploadResponse.json();
      if (!uploadResponse.ok) {
        throw new Error(upload.error || `upload failed: ${uploadResponse.status}`);
      }
      mediaType = upload.media_type;
      mediaUrl = upload.url;
      ambientForm.elements.ambient_media_type.value = mediaType;
      ambientForm.elements.ambient_media_url.value = mediaUrl;
    }
    await postJSON("/api/config", {
      ambient_media_type: mediaType,
      ambient_media_url: mediaUrl,
    });
    if (!mediaUrl) {
      throw new Error("请先选择门店宣传素材，或填写素材地址。");
    }
    await postJSON("/api/display", { mode: "ambient", control_mode: "manual" });
    ambientForm.elements.ambient_media_file.value = "";
    ambientMessage.textContent = "门店宣传素材已保存并进入全屏播放。";
  } catch (error) {
    ambientMessage.textContent = error.message;
  }
});

document.querySelector("#exit-ambient").addEventListener("click", async () => {
  try {
    await postJSON("/api/display", { control_mode: "auto" });
    ambientMessage.textContent = "已退出门店宣传并恢复自动运行。";
  } catch (error) {
    ambientMessage.textContent = error.message;
  }
});

function formPayload(targetForm) {
  return Object.fromEntries(
    [...new FormData(targetForm).entries()].map(([key, value]) => [key, String(value)])
  );
}

function resetArtistEventForm() {
  artistEventForm.reset();
  artistEventForm.elements.id.value = "";
  artistEventForm.elements.enabled.checked = true;
  artistEventForm.elements.eyebrow.value = "ARTIST IN TOWN";
  artistEventForm.elements.footer.value = "UPCOMING PERFORMANCE · VERIFIED LISTING";
  document.querySelector("#event-form-title").textContent = "新增演出";
  eventMessage.textContent = "";
}

function editArtistEvent(record) {
  resetArtistEventForm();
  Object.entries(record).forEach(([key, value]) => {
    const field = artistEventForm.elements[key];
    if (!field) return;
    if (field.type === "checkbox") field.checked = Boolean(value);
    else field.value = Array.isArray(value) ? value.join(", ") : value ?? "";
  });
  document.querySelector("#event-form-title").textContent = `编辑：${record.artist_name}`;
  artistEventForm.scrollIntoView({ behavior: "smooth", block: "start" });
}

function cell(text, className = "") {
  const element = document.createElement("td");
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function renderArtistEvents() {
  eventTableBody.replaceChildren();
  if (!artistEvents.length) {
    const row = document.createElement("tr");
    const empty = cell("还没有演出记录。新增后，系统会自动匹配当前音乐人。", "empty-cell");
    empty.colSpan = 4;
    row.append(empty);
    eventTableBody.append(row);
    return;
  }
  artistEvents.forEach((record) => {
    const row = document.createElement("tr");
    const status = document.createElement("span");
    status.className = `status-chip ${record.enabled ? "is-enabled" : ""}`;
    status.textContent = record.enabled ? "启用" : "停用";
    const statusCell = document.createElement("td");
    statusCell.append(status);

    const artistCell = document.createElement("td");
    const artistName = document.createElement("strong");
    artistName.textContent = record.artist_name;
    const aliases = document.createElement("small");
    aliases.textContent = record.aliases.length ? record.aliases.join(" · ") : "无别名";
    artistCell.append(artistName, aliases);

    const eventCell = document.createElement("td");
    eventCell.append(document.createTextNode(`${record.date_label} · ${record.time_label || "时间待定"}`));
    const venue = document.createElement("small");
    venue.textContent = [record.venue, record.city].filter(Boolean).join(" · ") || "场地待定";
    eventCell.append(venue);


    const actionsCell = document.createElement("td");
    actionsCell.className = "row-actions";
    [
      ["preview", "预览"],
      ["edit", "编辑"],
      ["toggle", record.enabled ? "停用" : "启用"],
      ["delete", "删除"],
    ].forEach(([action, label]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.eventAction = action;
      button.dataset.eventId = String(record.id);
      button.textContent = label;
      actionsCell.append(button);
    });
    row.append(statusCell, artistCell, eventCell, actionsCell);
    eventTableBody.append(row);
  });
}

async function loadArtistEvents() {
  const result = await requestJSON("/api/artist-events", { cache: "no-store" });
  artistEvents = result.items || [];
  renderArtistEvents();
}

artistEventForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = formPayload(artistEventForm);
  const eventId = data.id;
  delete data.id;
  data.enabled = artistEventForm.elements.enabled.checked;
  try {
    const method = eventId ? "PUT" : "POST";
    const url = eventId ? `/api/artist-events/${eventId}` : "/api/artist-events";
    await requestJSON(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    await loadArtistEvents();
    resetArtistEventForm();
    eventMessage.textContent = eventId ? "演出记录已更新。" : "演出记录已新增。";
  } catch (error) {
    eventMessage.textContent = error.message;
  }
});

eventTableBody.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-event-action]");
  if (!button) return;
  const record = artistEvents.find((item) => item.id === Number(button.dataset.eventId));
  if (!record) return;
  const action = button.dataset.eventAction;
  if (action === "edit") {
    editArtistEvent(record);
    return;
  }
  if (action === "delete" && !window.confirm(`确定删除 ${record.artist_name} 的这条演出记录吗？`)) return;
  try {
    if (action === "preview") {
      await postJSON(`/api/artist-events/${record.id}/preview`, {});
      eventMessage.textContent = `正在预览 ${record.artist_name} 的演出提示。`;
    } else if (action === "toggle") {
      await requestJSON(`/api/artist-events/${record.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: !record.enabled }),
      });
      await loadArtistEvents();
    } else if (action === "delete") {
      await requestJSON(`/api/artist-events/${record.id}`, { method: "DELETE" });
      await loadArtistEvents();
      eventMessage.textContent = "演出记录已删除。";
    }
  } catch (error) {
    eventMessage.textContent = error.message;
  }
});

document.querySelector("#new-event").addEventListener("click", () => {
  resetArtistEventForm();
  artistEventForm.scrollIntoView({ behavior: "smooth", block: "start" });
});
document.querySelector("#cancel-event-edit").addEventListener("click", resetArtistEventForm);

function resetDisplayItemForm() {
  if (displayItemPreviewObjectUrl) URL.revokeObjectURL(displayItemPreviewObjectUrl);
  displayItemPreviewObjectUrl = "";
  displayItemForm.reset();
  displayItemForm.elements.id.value = "";
  displayItemForm.elements.enabled.checked = true;
  displayItemForm.elements.category.value = activeContentCategory;
  displayItemForm.elements.display_seconds.value = "20";
  displayItemForm.elements.priority.value = "0";
  renderDisplayItemImagePreview("");
  document.querySelector("#display-item-form-title").textContent = "新增活动／推荐内容";
  displayItemMessage.textContent = "";
}

function editDisplayItem(record) {
  resetDisplayItemForm();
  Object.entries(record).forEach(([key, value]) => {
    const field = displayItemForm.elements[key];
    if (!field) return;
    if (field.type === "checkbox") field.checked = Boolean(value);
    else field.value = value ?? "";
  });
  renderDisplayItemImagePreview(record.media_url || "", record.media_type);
  document.querySelector("#display-item-form-title").textContent = `编辑：${record.name}`;
  displayItemForm.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderDisplayItems() {
  displayItemTableBody.replaceChildren();
  const items = displayItems.filter((item) => item.category === activeContentCategory);
  if (!items.length) {
    const row = document.createElement("tr");
    const empty = cell("这一分类还没有内容，点击新增即可。", "empty-cell");
    empty.colSpan = 5;
    row.append(empty);
    displayItemTableBody.append(row);
    return;
  }
  items.forEach((record) => {
    const row = document.createElement("tr");
    const statusCell = document.createElement("td");
    const status = document.createElement("span");
    status.className = `status-chip ${record.enabled ? "is-enabled" : ""}`;
    status.textContent = !record.enabled ? "停用" : record.eligible ? "有效" : "未生效";
    statusCell.append(status);
    const nameCell = cell(record.name);
    const type = document.createElement("small");
    type.textContent = `${record.category === "store_event" ? "活动" : "推荐"} · ${record.media_url ? (record.media_type === "video" ? "视频" : "图片") : "备用文字"}`;
    nameCell.append(type);
    const contentCell = document.createElement("td");
    if (record.media_url) {
      const thumb = document.createElement(record.media_type === "video" ? "video" : "img");
      thumb.className = "content-thumbnail";
      if (record.media_type === "video") { thumb.muted = true; thumb.preload = "metadata"; }
      else { thumb.alt = record.name; thumb.loading = "lazy"; }
      thumb.src = record.media_url;
      contentCell.append(thumb);
    }
    const info = document.createElement("small");
    info.textContent = `${record.media_width ? `${record.media_width}×${record.media_height} · ` : ""}${record.midinsert_note || ""}`;
    contentCell.append(info);
    if (!record.media_url) contentCell.append(document.createTextNode(record.title));
    if (record.migration_note) {
      const note = document.createElement("small");
      note.className = "migration-note";
      note.textContent = record.migration_note;
      contentCell.append(note);
    }
    const rangeCell = cell(`${record.display_seconds} 秒`);
    const range = document.createElement("small");
    range.textContent = `${record.active_from || "不限"} → ${record.active_until || "不限"}`;
    rangeCell.append(range);
    const actionsCell = document.createElement("td");
    actionsCell.className = "row-actions";
    [["preview-mid", "中段预览"], ["preview", "全屏预览"], ["edit", "编辑"], ["toggle", record.enabled ? "停用" : "启用"], ["delete", "删除"]].forEach(([action, label]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.displayItemAction = action;
      button.dataset.displayItemId = String(record.id);
      button.textContent = label;
      if (action === "preview-mid" && !record.midinsert_eligible) {
        button.disabled = true;
        button.title = record.midinsert_note;
      }
      if (action === "preview" && record.insert_placement === "midinsert") {
        button.disabled = true;
        button.title = "仅左侧中段";
      }
      actionsCell.append(button);
    });
    row.append(statusCell, nameCell, contentCell, rangeCell, actionsCell);
    displayItemTableBody.append(row);
  });
}

async function loadDisplayItems() {
  const result = await requestJSON("/api/display-items", { cache: "no-store" });
  displayItems = result.items || [];
  renderDisplayItems();
}

function renderDisplayItemImagePreview(url, mediaType = displayItemForm.elements.media_type.value) {
  const image = displayItemImagePreview.querySelector("img");
  const video = displayItemImagePreview.querySelector("video");
  const hasMedia = Boolean(url);
  const useVideo = hasMedia && mediaType === "video";
  displayItemImagePreview.classList.toggle("has-image", hasMedia);
  image.hidden = !hasMedia || useVideo;
  video.hidden = !useVideo;
  video.pause();
  if (useVideo) {
    if (video.getAttribute("src") !== url) { video.src = url; video.load(); }
    image.removeAttribute("src");
  } else {
    video.removeAttribute("src");
    video.load();
    if (hasMedia) image.src = url;
    else image.removeAttribute("src");
  }
}

function sourceDimensions(url, mediaType) {
  return new Promise((resolve, reject) => {
    const video = mediaType === "video";
    const media = document.createElement(video ? "video" : "img");
    if (video) media.preload = "metadata";
    let settled = false;
    const finish = (error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      const width = video ? media.videoWidth : media.naturalWidth;
      const height = video ? media.videoHeight : media.naturalHeight;
      if (video) { media.pause(); media.removeAttribute("src"); media.load(); }
      if (error || !width || !height) reject(new Error("尺寸无法识别。"));
      else resolve({ width, height });
    };
    const timer = setTimeout(() => finish(true), 10000);
    media.addEventListener(video ? "loadedmetadata" : "load", () => finish(false), { once: true });
    media.addEventListener("error", () => finish(true), { once: true });
    media.src = url;
  });
}

["media_url", "media_type"].forEach((key) => displayItemForm.elements[key].addEventListener("input", () => {
  renderDisplayItemImagePreview(displayItemPreviewObjectUrl || displayItemForm.elements.media_url.value.trim());
}));

displayItemForm.elements.media_file.addEventListener("change", () => {
  if (displayItemPreviewObjectUrl) URL.revokeObjectURL(displayItemPreviewObjectUrl);
  const file = displayItemForm.elements.media_file.files[0];
  displayItemPreviewObjectUrl = file ? URL.createObjectURL(file) : "";
  if (file) displayItemForm.elements.media_type.value = file.type.startsWith("video/") || /\.(mp4|webm|mov|m4v)$/i.test(file.name) ? "video" : "image";
  renderDisplayItemImagePreview(displayItemPreviewObjectUrl || displayItemForm.elements.media_url.value.trim());
});

displayItemForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = formPayload(displayItemForm);
  const itemId = data.id;
  delete data.id;
  delete data.media_file;
  data.enabled = displayItemForm.elements.enabled.checked;
  data.priority = Number(data.priority || 0);
  data.display_seconds = Number(data.display_seconds || 20);
  data.midinsert_cooldown_minutes = Number(data.midinsert_cooldown_minutes ?? 30);
  data.media_width = data.media_height = 0;
  const button = displayItemForm.querySelector('[type="submit"]');
  button.disabled = true;
  let dimensionWarning = "";
  try {
    const file = displayItemForm.elements.media_file.files[0];
    if (file) {
      displayItemMessage.textContent = "正在上传素材…";
      const upload = await requestJSON("/api/media", {
        method: "PUT", headers: { "Content-Type": file.type || "application/octet-stream", "X-Filename": encodeURIComponent(file.name) }, body: file,
      });
      data.media_url = upload.url;
      data.media_type = upload.media_type;
      displayItemForm.elements.media_url.value = upload.url;
      displayItemForm.elements.media_type.value = upload.media_type;
    }
    if (data.media_url) {
      displayItemMessage.textContent = "正在识别素材尺寸…";
      try {
        const dimensions = file ? await mediaFileDimensions(file) : await sourceDimensions(data.media_url, data.media_type);
        data.media_width = dimensions.width;
        data.media_height = dimensions.height;
      } catch (error) { dimensionWarning = error.message; }
    }
    const saved = await requestJSON(itemId ? `/api/display-items/${itemId}` : "/api/display-items", {
      method: itemId ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
    });
    activeContentCategory = saved.category;
    updateContentTabs();
    await loadDisplayItems();
    resetDisplayItemForm();
    displayItemMessage.textContent = `${itemId ? "内容已更新" : "内容已新增"}。${dimensionWarning}${saved.midinsert_note || ""}`;
  } catch (error) { displayItemMessage.textContent = error.message; }
  finally { button.disabled = false; }
});

displayItemTableBody.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-display-item-action]");
  if (!button) return;
  const record = displayItems.find((item) => item.id === Number(button.dataset.displayItemId));
  if (!record) return;
  const action = button.dataset.displayItemAction;
  if (action === "edit") { editDisplayItem(record); return; }
  if (action === "delete" && !window.confirm(`确定删除“${record.name}”吗？删除后两处都不再展示。`)) return;
  try {
    if (action === "preview" || action === "preview-mid") {
      await postJSON(`/api/display-items/${record.id}/${action}`, {});
      displayItemMessage.textContent = `正在${action === "preview-mid" ? "中段" : "全屏"}预览“${record.name}”。完成后请恢复自动运行。`;
    } else if (action === "toggle") {
      await requestJSON(`/api/display-items/${record.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled: !record.enabled }) });
      await loadDisplayItems();
    } else if (action === "delete") {
      await requestJSON(`/api/display-items/${record.id}`, { method: "DELETE" });
      await loadDisplayItems();
      if (String(record.id) === displayItemForm.elements.id.value) resetDisplayItemForm();
      displayItemMessage.textContent = "内容已删除。";
    }
  } catch (error) { displayItemMessage.textContent = error.message; }
});

function updateContentTabs() {
  document.querySelectorAll("[data-content-category]").forEach((button) => {
    const active = button.dataset.contentCategory === activeContentCategory;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

document.querySelectorAll("[data-content-category]").forEach((button) => button.addEventListener("click", () => {
  activeContentCategory = button.dataset.contentCategory;
  updateContentTabs();
  renderDisplayItems();
  if (!displayItemForm.elements.id.value) resetDisplayItemForm();
}));
document.querySelector("#new-display-item").addEventListener("click", () => {
  resetDisplayItemForm();
  displayItemForm.scrollIntoView({ behavior: "smooth", block: "start" });
});
document.querySelector("#cancel-display-item-edit").addEventListener("click", resetDisplayItemForm);
resetDisplayItemForm();

document.querySelector(".transport").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button || !latestState) return;
  const action = button.dataset.action;
  let payload;
  if (action === "toggle") {
    payload = { is_playing: !latestState.track.is_playing };
  } else if (action === "finish") {
    const duration = Number(latestState.track.duration);
    if (!Number.isFinite(duration) || duration <= 0) {
      message.textContent = "当前曲目没有有效总时长，无法模拟自然结束。";
      return;
    }
    try {
      await postJSON("/api/mock/track", {
        position: Math.max(0, duration - 1),
        duration,
        playback_status: "playing",
      });
      playlistIndex = (playlistIndex + 1) % playlist.length;
      const state = await postJSON("/api/mock/track", {
        ...playlist[playlistIndex],
        position: 0,
        playback_status: "playing",
      });
      message.textContent = state.display?.insert_source === "scheduler"
        ? `已触发自动插播：${state.display.display_item_name || "活动／推荐"}。`
        : "已模拟自然结束；当前规则下没有触发插播。";
    } catch (error) {
      message.textContent = error.message;
    }
    return;
  } else {
    playlistIndex += action === "next" ? 1 : -1;
    playlistIndex = (playlistIndex + playlist.length) % playlist.length;
    payload = { ...playlist[playlistIndex], position: 0, playback_status: "playing" };
  }
  try {
    await postJSON("/api/mock/track", payload);
    message.textContent = action === "toggle" ? "播放状态已更新。" : "模拟换曲已完成。";
  } catch (error) {
    message.textContent = error.message;
  }
});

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

loadInitialState().catch((error) => {
  message.textContent = error.message;
  setConnection("offline");
});
loadArtistEvents().catch((error) => {
  eventTableBody.replaceChildren();
  const row = document.createElement("tr");
  const failed = cell(error.message, "empty-cell");
  failed.colSpan = 4;
  row.append(failed);
  eventTableBody.append(row);
});
loadDisplayItems().catch((error) => {
  displayItemTableBody.replaceChildren();
  const row = document.createElement("tr");
  const failed = cell(error.message, "empty-cell");
  failed.colSpan = 5;
  row.append(failed);
  displayItemTableBody.append(row);
});
connectEvents();

