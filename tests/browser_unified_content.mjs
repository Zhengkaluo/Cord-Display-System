import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

const root = resolve(import.meta.dirname, '..');
const base = 'http://127.0.0.1:10003';
const profile = resolve(root, 'data/unified-preview/edge-profile');
const resultsPath = resolve(root, 'data/unified-preview/browser-results.json');
const edgePath = process.env.CORD_TEST_EDGE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const debugBase = 'http://127.0.0.1:9223';
const debugOccupied = await fetch(`${debugBase}/json/version`).then(() => true).catch(() => false);
assert.equal(debugOccupied, false, 'Debug port 9223 is already occupied; no existing browser will be touched.');
await mkdir(profile, { recursive: true });
const edge = spawn(edgePath, ['--headless=new', '--disable-gpu', '--remote-debugging-port=9223', '--remote-debugging-address=127.0.0.1', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
let socket;
let id = 0;
const pending = new Map();
const errors = [];
const checks = [];
let targetId;
let browserSocket;

async function send(method, params = {}) {
  const messageId = ++id;
  return new Promise((resolvePromise, reject) => {
    const timer = setTimeout(() => { pending.delete(messageId); reject(new Error(`CDP timed out: ${method}`)); }, 20000);
    pending.set(messageId, { resolve: resolvePromise, reject, timer });
    socket.send(JSON.stringify({ id: messageId, method, params }));
  });
}
async function evaluate(expression) {
  const reply = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (reply.exceptionDetails) throw new Error(JSON.stringify(reply.exceptionDetails));
  return reply.result?.value;
}
async function until(expression, timeout = 10000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    const result = await evaluate(expression);
    if (result) return result;
    await wait(150);
  }
  throw new Error(`Condition not met: ${expression}`);
}
async function api(path, method = 'GET', data) {
  const response = await fetch(base + path, { method, headers: data ? { 'Content-Type': 'application/json' } : {}, body: data ? JSON.stringify(data) : undefined });
  assert.ok(response.ok, `${method} ${path}: ${response.status}`);
  return response.json();
}

try {
  let tabs;
  for (let attempt = 0; attempt < 80; attempt++) {
    tabs = await fetch(`${debugBase}/json`).then(r => r.json()).catch(() => null);
    if (tabs?.some(tab => tab.type === 'page')) break;
    await wait(150);
  }
  assert.ok(tabs, 'Edge debugger did not become available.');
  const tab = tabs.find(tab => tab.type === 'page');
  targetId = tab.id;
  socket = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((ok, bad) => { socket.addEventListener('open', ok, { once: true }); socket.addEventListener('error', bad, { once: true }); });
  socket.addEventListener('message', (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const request = pending.get(message.id);
      pending.delete(message.id);
      clearTimeout(request.timer);
      if (message.error) request.reject(new Error(JSON.stringify(message.error)));
      else request.resolve(message.result);
    }
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails);
  });
  await send('Runtime.enable');
  await send('Page.enable');
  const items = (await api('/api/display-items')).items;
  for (const item of items) await api(`/api/display-items/${item.id}`, 'PUT', { enabled: false });
  await api('/api/config', 'POST', { auto_insert_enabled: true, midinsert_enabled: true, insert_min_song_seconds: 60, insert_at_percent: 50, insert_min_interval_minutes: 0, non_music_hourly_max_percent: 20 });
  await api('/api/mock/track', 'POST', { title: 'Browser initial', artist: 'X', position: 0, duration: 300, playback_status: 'playing' });
  await send('Page.navigate', { url: base + '/admin' });
  await until('Boolean(document.querySelector("#display-item-form") && document.querySelector("#connection")?.textContent === "LIVE")');
  assert.equal(await evaluate('document.querySelector("#insert-media-form") === null'), true);
  assert.equal(await evaluate('document.querySelector("#artist-event-form [name=priority], #artist-event-form [name=active_from], #artist-event-form [name=active_until]") === null'), true);
  assert.equal(await evaluate('document.querySelector("#display-item-form [name=display_seconds]").value'), '20');
  assert.equal(await evaluate('document.querySelector("[name=midinsert_cooldown_minutes]").value'), '30');
  checks.push('Unified tabs, removed duplicate library, simplified artist form, default duration 20');

  await evaluate(`(async () => {
    const canvas = document.createElement('canvas'); canvas.width = 360; canvas.height = 640;
    const ctx = canvas.getContext('2d');
    const stream = canvas.captureStream(12);
    const recorder = new MediaRecorder(stream, { mimeType: 'video/webm' });
    const parts = [];
    recorder.ondataavailable = event => parts.push(event.data);
    const done = new Promise(resolve => recorder.onstop = resolve);
    recorder.start();
    for (let i = 0; i < 10; i++) { ctx.fillStyle = i % 2 ? '#B03D25' : '#D9C486'; ctx.fillRect(0, 0, 360, 640); await new Promise(resolve => setTimeout(resolve, 90)); }
    recorder.stop(); await done; stream.getTracks().forEach(track => track.stop());
    const file = new File(parts, 'unified-browser-check.webm', { type: 'video/webm' });
    const transfer = new DataTransfer(); transfer.items.add(file);
    const form = document.querySelector('#display-item-form');
    form.elements.media_file.files = transfer.files;
    form.elements.media_file.dispatchEvent(new Event('change', { bubbles: true }));
    form.elements.name.value = 'Browser validation video';
    form.elements.category.value = 'store_event';
    form.elements.display_seconds.value = '20';
    form.elements.midinsert_size.value = 'fill';
    form.elements.midinsert_cooldown_minutes.value = '5';
    form.requestSubmit();
    return true;
  })()`);
  await until('document.querySelector("#display-item-message").textContent.includes("内容已新增")');
  const video = (await api('/api/display-items')).items.find(item => item.name === 'Browser validation video');
  assert.ok(video);
  assert.equal(video.media_type, 'video');
  assert.equal(video.media_width, 360);
  assert.equal(video.media_height, 640);
  assert.equal(video.midinsert_eligible, true);
  assert.equal(video.midinsert_size, 'fill');
  assert.equal(video.midinsert_cooldown_minutes, 5);
  checks.push('Real WebM upload through the unified editor; actual dimensions recognized');

  await send('Page.navigate', { url: base + '/display' });
  await until('Boolean(document.querySelector("[data-scene=now_playing]"))');
  await api(`/api/display-items/${video.id}/preview`, 'POST', {});
  await until('document.querySelector("[data-scene=store_event]")?.classList.contains("is-active") && document.querySelector("[data-scene=store_event] video")?.currentTime > 0.1');
  const playing = await evaluate('({ muted: document.querySelector("[data-scene=store_event] video").muted, paused: document.querySelector("[data-scene=store_event] video").paused, hidden: document.querySelector("[data-scene=store_event] video").hidden })');
  assert.deepEqual(playing, { muted: true, paused: false, hidden: false });
  checks.push('Fullscreen video really decodes and plays muted');
  await api('/api/display', 'POST', { control_mode: 'auto' });
  await until('document.querySelector("[data-scene=store_event] video")?.paused === true');
  checks.push('Leaving fullscreen pauses hidden video');
  await api(`/api/display-items/${video.id}/preview-mid`, 'POST', {});
  await until('document.querySelector("[data-visual-video]")?.currentTime > 0.1 && !document.querySelector("[data-visual-video]")?.paused');
  assert.equal(await evaluate('document.querySelector("[data-scene=now_playing]").dataset.visualSize'), 'fill');
  assert.equal(await evaluate('document.querySelector("[data-visual-video]").muted'), true);
  checks.push('Same video plays in the left midinsert');
  await api(`/api/display-items/${video.id}`, 'PUT', { enabled: false });
  await until('document.querySelector("[data-visual-video]")?.paused === true');
  checks.push('Disabling shared record immediately stops the current video');

  await send('Page.navigate', { url: base + '/admin' });
  await until('Boolean(document.querySelector("#display-item-form"))');
  await evaluate(`(() => { const form = document.querySelector('#display-item-form'); form.elements.name.value = 'Browser horizontal'; form.elements.category.value = 'promotion'; form.elements.media_url.value = '/media/guest-roaster-hao.png'; form.requestSubmit(); })()`);
  await until('document.querySelector("#display-item-message").textContent.includes("内容已新增")');
  const horizontal = (await api('/api/display-items')).items.find(item => item.name === 'Browser horizontal');
  assert.equal(horizontal.midinsert_eligible, false);
  assert.equal(await evaluate(`document.querySelector('button[data-display-item-action="preview-mid"][data-display-item-id="${horizontal.id}"]').disabled`), true);
  checks.push('16:9 image saved through UI; midinsert preview disabled');
  const missing = await api('/api/display-items', 'POST', {
    name: 'Missing fullscreen image', category: 'promotion', media_url: '/media/missing-fullscreen.png',
  });
  await send('Page.navigate', { url: base + '/display' });
  await until('Boolean(document.querySelector("[data-scene=promotion]"))');
  await api(`/api/display-items/${missing.id}/preview`, 'POST', {});
  await until(`(() => {
    const scene = document.querySelector('[data-scene=promotion].is-active');
    const image = scene?.querySelector('[data-fullscreen-image]');
    return image?.getAttribute('src') === '/media/missing-fullscreen.png' &&
      image.complete && image.naturalWidth === 0 && !scene.querySelector('[data-fullscreen-fallback]').hidden;
  })()`);
  await api(`/api/display-items/${horizontal.id}/preview`, 'POST', {});
  await until(`(() => {
    const scene = document.querySelector('[data-scene=promotion].is-active');
    const image = scene?.querySelector('[data-fullscreen-image]');
    return image?.naturalWidth > 0 && scene.querySelector('[data-fullscreen-fallback]').hidden;
  })()`);
  checks.push('Fullscreen fallback remains visible on image failure and clears on the next successful preview');
  for (const filename of ['guest-roaster-hao.png', 'filter-coffee-menu-01-2.png']) {
    const item = await api('/api/display-items', 'POST', {
      name: filename, category: 'promotion', media_url: '/media/' + filename,
    });
    await api(`/api/display-items/${item.id}/preview`, 'POST', {});
    await until(`(() => {
      const scene = document.querySelector('[data-scene=promotion].is-active');
      const img = scene?.querySelector('[data-fullscreen-image]');
      return img?.getAttribute('src') === '/media/${filename}' && img.complete && img.naturalWidth === 7680
        && !img.hidden && scene.querySelector('[data-fullscreen-fallback]').hidden;
    })()`, 30000);
    const screenshot = await send('Page.captureScreenshot', { format: 'png' });
    await writeFile(resolve(root, 'data/unified-preview/' + filename), Buffer.from(screenshot.data, 'base64'));
    checks.push('Actual poster decoded and rendered: ' + filename);
  }
  await api('/api/display', 'POST', { control_mode: 'auto' });
  await api('/api/mock/track', 'POST', { cover_url: '/media/guest-roaster-hao.png' });
  await until('document.querySelector("[data-visual-image]").naturalWidth === 7680');
  const welcome = await api('/api/display-items', 'POST', {
    name: 'Welcome fade test', category: 'store_event', media_url: '/media/' + encodeURIComponent('欢迎-竖版.png'),
    midinsert_size: 'fill',
  });
  await api(`/api/display-items/${welcome.id}/preview-mid`, 'POST', {});
  await until('document.querySelector("[data-visual-image]").naturalWidth === 6144 && document.querySelector("[data-visual-image]").style.visibility !== "hidden"', 30000);
  await until('document.querySelector("[data-outgoing-image]") === null');
  await api('/api/display', 'POST', { control_mode: 'auto' });
  await until('document.querySelector("[data-visual-image]").naturalWidth === 7680 && document.querySelector("[data-visual-image]").style.visibility !== "hidden"');
  checks.push('Actual welcome poster fades in and restores album image; outgoing image is removed');
  assert.equal(errors.length, 0, JSON.stringify(errors));
  await writeFile(resultsPath, JSON.stringify({ ok: true, checks, errors }, null, 2));
  console.log(JSON.stringify({ ok: true, checks }, null, 2));
} finally {
  if (socket?.readyState === WebSocket.OPEN) socket.close();
  for (const request of pending.values()) clearTimeout(request.timer);
  // Close only the isolated test browser using its debugger connection.
  try {
    const version = await fetch(`${debugBase}/json/version`).then(r => r.json());
    browserSocket = new WebSocket(version.webSocketDebuggerUrl);
    await new Promise(ok => browserSocket.addEventListener('open', ok, { once: true }));
    browserSocket.send(JSON.stringify({ id: 1, method: 'Browser.close' }));
    await wait(500);
    browserSocket.close();
  } catch (_) { edge.kill(); }
}
