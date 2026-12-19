// ASD-Director desk — sessions, analysis progress and the editing desk (vanilla JS, no build step).
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const app = $("#app");
const api = async (url, opts = {}) => {
  const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
};
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ICON = {
  home: '<svg viewBox="0 0 24 24"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>',
  closeup: '<svg viewBox="0 0 24 24"><circle cx="12" cy="9" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>',
  wide: '<svg viewBox="0 0 24 24"><circle cx="6" cy="10" r="2.5"/><circle cx="12" cy="8.5" r="2.5"/><circle cx="18" cy="10" r="2.5"/><path d="M2 20c1-3 2.5-4.5 4-4.5M8 19c1-3 2.5-5 4-5s3 2 4 5M22 20c-1-3-2.5-4.5-4-4.5"/></svg>',
  two: '<svg viewBox="0 0 24 24"><circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M2 20c1-3.5 3-5 6-5s5 1.5 6 5M14 15.3c.6-.2 1.3-.3 2-.3 3 0 5 1.5 6 5"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.5v15l12-7.5z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M7 4h3.5v16H7zM13.5 4H17v16h-3.5z"/></svg>',
  edl: '<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h10M4 18h13"/></svg>',
  otio: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M9 10v9"/></svg>',
  csv: '<svg viewBox="0 0 24 24"><path d="M6 3h9l4 4v14H6z"/><path d="M9 12h7M9 16h7M9 8h3"/></svg>',
  mic: '<svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
};
const fmt = (sec, fps) => {
  sec = Math.max(0, sec);
  const p2 = x => String(x).padStart(2, "0");
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = Math.floor(sec % 60);
  if (!fps) return h ? `${h}:${p2(m)}:${p2(s)}` : `${p2(m)}:${p2(s)}`;
  return `${p2(h)}:${p2(m)}:${p2(s)}:${p2(Math.floor((sec % 1) * fps + 1e-6))}`;
};
const decodeU8 = b64 => Uint8Array.from(atob(b64), c => c.charCodeAt(0));
const decodeI16 = b64 => new Int16Array(decodeU8(b64).buffer);
const decodeI32 = b64 => new Int32Array(decodeU8(b64).buffer);
const prob = (arr, f) => { const v = arr ? arr[f] : 255; return v === 255 || v === undefined ? NaN : v / 250; };
const toast = msg => { const d = document.createElement("div"); d.className = "bildirim"; d.textContent = msg; document.body.append(d); setTimeout(() => d.remove(), 2600); };

// ------------------------------------------------------------------ router
async function route() {
  const id = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  stopDesk();
  if (!id) return home();
  const meta = await api(`/api/sessions/${id}`);
  if (!meta.analysed) return preparing(meta);
  return desk(meta);
}
window.addEventListener("hashchange", route);

// ------------------------------------------------------------------ home
async function home() {
  const list = await api("/api/sessions");
  app.innerHTML = `
  <div class="ev">
    <div class="ev-ust">
      <div class="marka-blok">
        <div class="logo"><span class="tally-dot"></span><b>ASD-Director</b></div>
        <h1>Sessions</h1>
        <p class="alt">Every camera of a recording, one active speaker detector, one automatic cut. Open a session to watch the
        speaking probabilities, change the director and export the edit to DaVinci Resolve.</p>
      </div>
      <span class="rozet"><span class="nokta" style="color:var(--iyi)"></span>${list.length} session${list.length === 1 ? '' : 's'}</span>
    </div>
    <div class="oturum-izgara">
      ${list.map(s => `
      <div class="kart oturum-kart" data-id="${esc(s.id)}">
        <div class="kapak" data-cover="${esc(s.id)}">${s.duration ? `<span class="sure">${fmt(s.duration)}</span>` : ""}</div>
        <div class="govde">
          <h3>${esc(s.name)}</h3>
          <div class="bilgi">
            <span class="rozet">${s.cameras} cameras</span><span class="rozet">${s.people} people</span>
            ${s.analysed ? '<span class="rozet iyi"><span class="nokta"></span>Analysed</span>' : '<span class="rozet uyari"><span class="nokta"></span>Not analysed</span>'}
            ${s.has_truth ? '<span class="rozet">ground truth</span>' : ""}
          </div>
          ${s.source?.corpus ? `<div class="soluk2" style="font-size:12px">${esc(s.source.corpus)}</div>` : ""}
        </div>
      </div>`).join("")}
    </div>
  </div>`;
  $$(".oturum-kart").forEach(el => el.onclick = () => { location.hash = "#/" + el.dataset.id; });
  for (const s of list) {
    api(`/api/sessions/${s.id}`).then(meta => {
      const cover = $(`[data-cover="${CSS.escape(s.id)}"]`);
      if (!cover) return;
      meta.cameras.slice(0, 6).forEach(c => {
        const v = document.createElement("video");
        v.muted = true; v.preload = "metadata"; v.src = c.url + "#t=30";
        cover.prepend(v);
      });
    }).catch(() => {});
  }
}

// ------------------------------------------------------------------ preparing (analysis progress)
async function preparing(meta) {
  let job = await api(`/api/jobs/${meta.id}`);
  const draw = () => {
    const step = job.step ?? -1;
    app.innerHTML = `
    <div class="hazirlik"><div class="kart">
      <div class="logo"><span class="tally-dot"></span><b>ASD-Director</b></div>
      <h2>${esc(meta.name)}</h2>
      ${job.state === "none" ? `
        <p class="soluk">This session has not been analysed yet: ${meta.cameras.length} cameras, ${meta.people.length} people.</p>
        <button class="dugme ana" id="baslat">Analyse now</button> <a class="dugme hayalet" href="#/">Back</a>` : `
        ${(job.steps || []).map((s, i) => `<div class="adim-satir ${i < step ? "bitti" : i === step ? "simdi" : ""}">
            <span class="isaret">${i < step ? "✓" : ""}</span>${esc(s)}</div>`).join("")}
        ${job.error ? `<div class="hata-kutu">${esc(job.error)}</div>` : ""}
        <div class="gunluk">${esc((job.log || []).join("\n"))}</div>`}
    </div></div>`;
    const b = $("#baslat");
    if (b) b.onclick = async () => { job = await api(`/api/sessions/${meta.id}/analyse`, { method: "POST" }); draw(); poll(); };
  };
  const poll = async () => {
    while (location.hash.includes(meta.id)) {
      await new Promise(r => setTimeout(r, 1000));
      job = await api(`/api/jobs/${meta.id}`);
      draw();
      if (job.state === "done") { route(); return; }
      if (job.state === "error") return;
    }
  };
  draw();
  if (job.state === "running") poll();
}

// ------------------------------------------------------------------ desk
let D = null; // current desk state
function stopDesk() {
  if (!D) return;
  D.alive = false;
  D.audio?.pause();
  Object.values(D.videos || {}).forEach(v => v.pause());
  window.removeEventListener("keydown", D.onKey);
  window.removeEventListener("resize", D.onResize);
  D = null;
}

async function desk(meta) {
  app.innerHTML = `<div class="yukleniyor"><span><span class="spin"></span> Loading ${esc(meta.name)}…</span></div>`;
  const [series, oracle, ...faces] = await Promise.all([
    api(`/api/sessions/${meta.id}/series`), api(`/api/sessions/${meta.id}/oracle`),
    ...meta.cameras.map(c => api(`/api/sessions/${meta.id}/faces/${encodeURIComponent(c.id)}`)),
  ]);
  const S = {
    meta, fps: meta.fps, n: series.n, alive: true, playing: false, t: 0, view: "switcher", tab: "director",
    people: meta.people, cams: meta.cameras, camById: Object.fromEntries(meta.cameras.map(c => [c.id, c])),
    color: Object.fromEntries(meta.people.map(p => [p.id, p.color])),
    series: { fused: {}, visual: {}, mic: {} }, truth: series.truth, avail: series.avail,
    params: { ...meta.director }, source: meta.all_mics ? "fused" : "visual", visualWeight: meta.visual_weight,
    shots: [], oracle: oracle.shots || null, result: null, bench: null,
    zoom: 1, scroll: 0, faces: {},
  };
  for (const k of ["fused", "visual", "mic"]) for (const [p, b64] of Object.entries(series[k] || {})) S.series[k][p] = decodeU8(b64);
  faces.forEach(f => {
    S.faces[f.camera] = f.tracks.map(t => ({
      person: t.person, f0: t.f0, len: t.len, frames: t.frames ? decodeI32(t.frames) : null,
      boxes: decodeI16(t.boxes), scores: decodeI16(t.scores),
    }));
  });
  D = S;
  buildDesk();
  await redirect();
}

function buildDesk() {
  const S = D, m = S.meta;
  const role = p => p.role ? ` · ${esc(p.role)}` : "";
  app.innerHTML = `
  <div class="ed">
    <header class="kart edbar">
      <a class="ibtn" href="#/" title="Sessions">${ICON.home}</a>
      <div class="logo"><span class="tally-dot"></span></div>
      <div class="edt"><h1>${esc(m.name)}</h1><p>${fmt(S.n / S.fps)} · ${S.cams.length} cameras · ${S.people.length} people · ${esc(prettyModel(m.asd_model))}</p></div>
      <nav class="adimlar">
        ${[["director", "Director"], ["shots", "Shots"], ["metrics", "Metrics"], ["export", "Export"]].map(([k, l], i) =>
          `<button data-tab="${k}"><span class="no">${i + 1}</span>${l}</button>`).join("")}
      </nav>
      <div class="edact">
        <button class="dugme kucuk" id="gorunum">Multiview <span class="kbd">M</span></button>
        <button class="dugme ana kucuk" id="edl-hizli">${ICON.edl} Export EDL</button>
      </div>
    </header>
    <div class="edgrid">
      <aside class="kart edsol">
        <div class="edh">Cameras <small>${S.cams.length}</small></div>
        <div class="liste" id="kameralar">
          ${S.cams.map(c => `
          <div class="oge" data-cam="${esc(c.id)}">
            <div class="ikon" style="color:${c.color}">${c.shot === "closeup" ? ICON.closeup : c.shot === "wide" ? ICON.wide : ICON.two}</div>
            <div><div class="ad">${esc(c.id)}</div><div class="bilgi">${esc(c.shot)} · ${c.people.map(esc).join(" ")}</div></div>
            <span class="mono soluk2" style="font-size:11px" data-screen="${esc(c.id)}"></span>
          </div>`).join("")}
        </div>
        <div class="edh">People <small>${S.people.length}</small></div>
        <div class="liste" id="kisiler">
          ${S.people.map(p => `
          <div class="oge" data-person="${esc(p.id)}">
            <div class="kisi-avatar" style="background:${p.color}">${esc(p.id)}</div>
            <div><div class="ad">Speaker ${esc(p.id)}${role(p)}</div><div class="bilgi">${p.mic ? "mic" : "no mic"} · <span data-pct="${esc(p.id)}">–</span></div></div>
            <div class="metre"><i data-meter="${esc(p.id)}" style="background:${p.color};width:0"></i></div>
          </div>`).join("")}
        </div>
        ${m.source?.corpus ? `<div class="kaynak-not"><b><span class="dot"></span>${esc(m.source.corpus)}</b>
          meeting ${esc(m.source.meeting || "")}, excerpt ${fmt(m.source.start_sec || 0)}–${fmt((m.source.start_sec || 0) + (m.source.duration_sec || 0))}</div>` : ""}
      </aside>
      <section class="kart edorta">
        <div class="sahne-arac">
          <button class="oynat-dugme" id="oynat" title="Play / pause (space)">${ICON.play}</button>
          <span class="zaman-yazi"><b id="tc">00:00:00</b> / ${fmt(S.n / S.fps, S.fps)}</span>
          <span class="bosluk"></span>
          <span id="yayin-rozet"></span>
          <span class="rozet tally"><span class="nokta"></span>PROGRAM</span>
        </div>
        <div class="sahne-alan" id="sahne"></div>
      </section>
      <aside class="kart edsag">
        <div class="yan-sekme">
          ${[["director", "Director"], ["shots", "Shots"], ["metrics", "Metrics"], ["export", "Export"]].map(([k, l]) =>
            `<button data-tab="${k}">${l}${k === "shots" ? ' <span class="say" id="shot-say"></span>' : ""}</button>`).join("")}
        </div>
        <div class="yan-govde" id="panel"></div>
      </aside>
      <div class="cizelge">
        <div class="cizelge-arac">
          <span class="etiket">Timeline</span>
          <span class="lejant">
            <span><i style="background:#fff;opacity:.85"></i>automatic cut</span>
            ${S.oracle ? '<span><i style="background:#6e6e6e"></i>reference cut (true speech)</span>' : ""}
            <span><i style="background:linear-gradient(90deg,#7FB2FF,#46B98C)"></i>speaking probability</span>
            ${Object.keys(S.truth || {}).length ? '<span><i style="background:rgba(255,255,255,.85);height:3px"></i>true speech</span>' : ""}
          </span>
          <span class="bosluk"></span>
          <span class="soluk2" style="font-size:11.5px">wheel: zoom · shift+wheel: scroll · click: seek</span>
          <div class="zoom"><span class="etiket">Zoom</span><input type="range" id="zoom" min="1" max="40" step="0.5" value="1"></div>
        </div>
        <canvas id="cizelge"></canvas>
      </div>
    </div>
  </div>`;

  // media
  S.audio = new Audio(S.meta.master_audio);
  S.audio.preload = "auto";
  S.videos = {};
  for (const c of S.cams) {
    const v = document.createElement("video");
    v.src = c.url; v.muted = true; v.preload = "auto"; v.playsInline = true;
    S.videos[c.id] = v;
  }
  S.audio.addEventListener("ended", () => setPlaying(false));

  // events
  $$("[data-tab]").forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderPanel(); });
  $("#oynat").onclick = () => setPlaying(!S.playing);
  $("#gorunum").onclick = () => setView(S.view === "switcher" ? "multiview" : "switcher");
  $("#edl-hizli").onclick = () => exportFile("edl");
  $$("#kameralar .oge").forEach(el => el.onclick = () => { const sh = S.shots.find(s => s.camera === el.dataset.cam && s.start * 1 >= frameAt()); if (sh) seek(sh.start / S.fps); });
  $("#zoom").oninput = e => { S.zoom = +e.target.value; clampScroll(); };
  S.onKey = e => {
    if (e.target.tagName === "INPUT") return;
    if (e.code === "Space") { e.preventDefault(); setPlaying(!S.playing); }
    else if (e.code === "ArrowRight") seek(S.t + (e.shiftKey ? 1 / S.fps : 1));
    else if (e.code === "ArrowLeft") seek(S.t - (e.shiftKey ? 1 / S.fps : 1));
    else if (e.key === "m" || e.key === "M") setView(S.view === "switcher" ? "multiview" : "switcher");
    else if (e.key >= "1" && e.key <= "4") { S.tab = ["director", "shots", "metrics", "export"][+e.key - 1]; renderPanel(); }
  };
  window.addEventListener("keydown", S.onKey);
  S.onResize = () => { layoutStage(); sizeTimeline(); };
  window.addEventListener("resize", S.onResize);
  setupTimeline();
  setView("switcher");
  renderPanel();
  requestAnimationFrame(loop);
}

// ------------------------------------------------------------------ playback
function prettyModel(s) {
  const [model, variant] = String(s || "").split(/[:_]/).filter(Boolean).reduce((acc, x) => {
    if (!acc.length) return [x]; if (acc.length === 1 && (x === "asd")) return [acc[0] + "_asd"]; return acc.length < 2 ? [...acc, x] : acc; }, []);
  const names = { lr_asd: "LR-ASD", light_asd: "Light-ASD" }, vars = { talkset: "TalkSet", ava: "AVA" };
  return names[model] ? `${names[model]}${vars[variant] ? " · " + vars[variant] : ""}` : s;
}
const frameAt = () => Math.min(D.n - 1, Math.max(0, Math.floor(D.t * D.fps + 1e-6)));
function setPlaying(on) {
  const S = D;
  S.playing = on;
  $("#oynat").innerHTML = on ? ICON.pause : ICON.play;
  if (on) {
    S.audio.currentTime = S.t;
    S.audio.play().catch(() => {});
    for (const c of S.cams) { const v = S.videos[c.id]; v.currentTime = Math.max(0, S.t - c.offset); v.play().catch(() => {}); }
  } else {
    S.audio.pause();
    Object.values(S.videos).forEach(v => v.pause());
  }
}
function seek(t) {
  const S = D;
  S.t = Math.min(S.n / S.fps - 0.01, Math.max(0, t));
  S.audio.currentTime = S.t;
  for (const c of S.cams) S.videos[c.id].currentTime = Math.max(0, S.t - c.offset);
  keepPlayheadVisible();
}
function syncMedia() {
  const S = D;
  if (S.playing) {
    S.t = S.audio.currentTime;
    for (const c of S.cams) {
      const v = S.videos[c.id], target = S.t - c.offset;
      if (v.readyState >= 2 && Math.abs(v.currentTime - target) > 0.15) v.currentTime = Math.max(0, target);
    }
  }
}

function shotAt(f) {
  const sh = D.shots;
  let lo = 0, hi = sh.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (f < sh[mid].start) hi = mid - 1; else if (f >= sh[mid].end) lo = mid + 1; else return mid;
  }
  return -1;
}
function probsAt(f) {
  const out = {};
  const src = D.series[D.source] || D.series.fused;
  for (const p of D.people) out[p.id] = prob(src[p.id] || D.series.fused[p.id], f);
  return out;
}

// ------------------------------------------------------------------ stage
function setView(v) {
  const S = D;
  S.view = v;
  $("#gorunum").innerHTML = v === "switcher" ? 'Multiview <span class="kbd">M</span>' : 'Program <span class="kbd">M</span>';
  const stage = $("#sahne");
  if (v === "switcher") {
    stage.innerHTML = `
      <div class="program-kutu" id="program-kutu">
        <div class="cerceve program" id="program-cerceve">
          <canvas id="program"></canvas>
          <div class="ust-sol" id="program-etiket"></div>
          <div class="alt-yazi" id="alt-yazi"></div>
        </div>
      </div>
      <div class="serit" id="serit"></div>`;
  } else {
    const cols = S.cams.length <= 4 ? 2 : 3;
    stage.innerHTML = `<div class="multiview" id="serit" style="--kol:${cols}"></div>`;
  }
  const strip = $("#serit");
  for (const c of S.cams) {
    const k = document.createElement("div");
    k.className = "karo"; k.dataset.cam = c.id;
    k.append(S.videos[c.id]);
    const cv = document.createElement("canvas");
    k.append(cv);
    const lab = document.createElement("span");
    lab.className = "ad";
    lab.innerHTML = `${esc(c.id)}`;
    k.append(lab);
    k.onclick = () => { const f = frameAt(); const sh = S.shots.find(s => s.camera === c.id && s.end > f); if (sh) seek(sh.start / S.fps); };
    strip.append(k);
  }
  layoutStage();
}
function layoutStage() {
  const S = D;
  if (S.view !== "switcher") return;
  const box = $("#program-kutu"), fr = $("#program-cerceve");
  if (!box) return;
  const cam = S.cams[0], ar = cam.width / cam.height || 4 / 3;
  const w = Math.min(box.clientWidth, box.clientHeight * ar), h = w / ar;
  fr.style.width = `${w}px`; fr.style.height = `${h}px`;
  const cv = $("#program");
  const dpr = devicePixelRatio || 1;
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
}

function drawFaces(cv, cam, f, big) {
  const S = D;
  const dpr = devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const c = cv.getContext("2d");
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.clearRect(0, 0, w, h);
  const vf = f - Math.round(cam.offset * S.fps);
  // object-fit: cover mapping for tiles; the program canvas draws the full frame
  const vw = cam.width, vh = cam.height;
  let sx = w / vw, sy = h / vh, ox = 0, oy = 0;
  if (!big) { const s = Math.max(w / vw, h / vh); sx = sy = s; ox = (w - vw * s) / 2; oy = (h - vh * s) / 2; }
  for (const t of S.faces[cam.id] || []) {
    let k = -1;
    if (!t.frames) { if (f >= t.f0 && f < t.f0 + t.len) k = f - t.f0; }
    else { const i = binarySearch(t.frames, f); if (i >= 0) k = i; }
    if (k < 0) continue;
    const x1 = t.boxes[4 * k] / 1000 * vw, y1 = t.boxes[4 * k + 1] / 1000 * vh, x2 = t.boxes[4 * k + 2] / 1000 * vw, y2 = t.boxes[4 * k + 3] / 1000 * vh;
    const sc = t.scores[k] / 1000, on = sc >= 0.5, col = S.color[t.person] || "#fff";
    const X = ox + x1 * sx, Y = oy + y1 * sy, W = (x2 - x1) * sx, H = (y2 - y1) * sy;
    c.lineWidth = on ? (big ? 3 : 2) : 1;
    c.strokeStyle = on ? col : "rgba(255,255,255,.35)";
    roundRect(c, X, Y, W, H, 4); c.stroke();
    const lab = `${t.person} ${Math.round(sc * 100)}%`;
    c.font = `600 ${big ? 12 : 10}px "Instrument Sans", sans-serif`;
    const tw = c.measureText(lab).width + 10, th = big ? 18 : 15;
    c.fillStyle = on ? col : "rgba(0,0,0,.65)";
    roundRect(c, X, Math.max(0, Y - th - 3), tw, th, 4); c.fill();
    c.fillStyle = on ? "#000" : "#ddd";
    c.fillText(lab, X + 5, Math.max(0, Y - th - 3) + th - (big ? 5 : 4));
  }
}
function binarySearch(a, x) { let lo = 0, hi = a.length - 1; while (lo <= hi) { const m = (lo + hi) >> 1; if (a[m] === x) return m; if (a[m] < x) lo = m + 1; else hi = m - 1; } return -1; }
function roundRect(c, x, y, w, h, r) { c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath(); }

let lastShot = -2, lastSpeakerKey = "";
function drawStage() {
  const S = D, f = frameAt();
  const si = shotAt(f), shot = S.shots[si];
  const camId = shot ? shot.camera : null;
  $$(".karo").forEach(k => k.classList.toggle("yayinda", k.dataset.cam === camId));
  $$("#kameralar .oge").forEach(k => k.classList.toggle("yayinda", k.dataset.cam === camId));
  for (const k of $$(".karo")) drawFaces($("canvas", k), S.camById[k.dataset.cam], f, false);
  if (S.view === "switcher" && camId) {
    const cv = $("#program"), cam = S.camById[camId], v = S.videos[camId];
    const c = cv.getContext("2d");
    if (v.readyState >= 2) c.drawImage(v, 0, 0, cv.width, cv.height);
    const ov = $("#program-cerceve canvas.ov") || (() => { const o = document.createElement("canvas"); o.className = "ov"; o.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none"; $("#program-cerceve").append(o); return o; })();
    drawFaces(ov, cam, f, true);
    if (si !== lastShot) {
      $("#program-etiket").innerHTML = `<span class="rozet tally"><span class="nokta"></span>${esc(camId)}</span><span class="rozet marka">${esc(cam.shot)}</span>`;
      lastShot = si;
    }
  }
  const pr = probsAt(f);
  const speaking = S.people.filter(p => pr[p.id] >= 0.5).sort((a, b) => pr[b.id] - pr[a.id]);
  const key = speaking.map(p => p.id).join(",");
  const lt = $("#alt-yazi");
  if (lt && key !== lastSpeakerKey) {
    lt.style.opacity = speaking.length ? 1 : 0;
    lt.innerHTML = speaking.slice(0, 2).map(p => `<div class="kisi-avatar" style="background:${p.color}">${esc(p.id)}</div>`).join("") +
      (speaking.length ? `<div><b>${speaking.length > 1 ? "Overlap" : "Speaker " + esc(speaking[0].id)}</b><br><span>${speaking.length > 1 ? speaking.map(p => esc(p.id)).join(" + ") + " speaking" : (speaking[0].role ? esc(speaking[0].role) + " · " : "") + "speaking"}</span></div>` : "");
    lastSpeakerKey = key;
  }
  for (const p of S.people) {
    const v = pr[p.id];
    const m = $(`[data-meter="${CSS.escape(p.id)}"]`);
    if (m) m.style.width = `${Math.round((isNaN(v) ? 0 : v) * 100)}%`;
    const t = $(`[data-pct="${CSS.escape(p.id)}"]`);
    if (t) t.textContent = isNaN(v) ? "–" : `${Math.round(v * 100)}%`;
    const av = $(`#kisiler [data-person="${CSS.escape(p.id)}"] .kisi-avatar`);
    if (av) av.classList.toggle("konusuyor", v >= 0.5);
  }
  $("#tc").textContent = fmt(S.t, S.fps);
  const yr = $("#yayin-rozet");
  if (yr) yr.innerHTML = shot ? `<span class="rozet">${esc(shot.reason)}</span>` : "";
  if (S.tab === "shots") {
    const cur = $(`.cekim[data-i="${si}"]`);
    if (cur && !cur.classList.contains("simdi")) { $$(".cekim.simdi").forEach(x => x.classList.remove("simdi")); cur.classList.add("simdi"); if (S.playing) cur.scrollIntoView({ block: "nearest" }); }
  }
}

// ------------------------------------------------------------------ timeline
const LANE = { ruler: 22, cut: 22, gap: 6, person: 30, gutter: 86 };
function setupTimeline() {
  const S = D, cv = $("#cizelge");
  sizeTimeline();
  cv.addEventListener("wheel", e => {
    e.preventDefault();
    const rect = cv.getBoundingClientRect(), x = e.clientX - rect.left - LANE.gutter;
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) { S.scroll += (e.deltaX || e.deltaY) / pxPerSec(); }
    else {
      const tAt = S.scroll + x / pxPerSec();
      S.zoom = Math.min(40, Math.max(1, S.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
      $("#zoom").value = S.zoom;
      S.scroll = tAt - x / pxPerSec();
    }
    clampScroll();
  }, { passive: false });
  let drag = false;
  const toT = e => { const rect = cv.getBoundingClientRect(); return S.scroll + (e.clientX - rect.left - LANE.gutter) / pxPerSec(); };
  cv.addEventListener("mousedown", e => { drag = true; seek(toT(e)); });
  window.addEventListener("mousemove", e => { if (drag && D) seek(toT(e)); });
  window.addEventListener("mouseup", () => { drag = false; });
}
function timelineHeight() { const S = D; return LANE.ruler + LANE.cut * (S.oracle ? 2 : 1) + LANE.gap + S.people.length * LANE.person + 8; }
function sizeTimeline() {
  const cv = $("#cizelge"); if (!cv) return;
  const dpr = devicePixelRatio || 1, h = timelineHeight();
  cv.style.height = `${h}px`;
  cv.width = Math.round(cv.clientWidth * dpr); cv.height = Math.round(h * dpr);
}
const pxPerSec = () => { const cv = $("#cizelge"); return (cv.clientWidth - LANE.gutter) / (D.n / D.fps) * D.zoom; };
function clampScroll() { const S = D, span = (S.n / S.fps) / S.zoom; S.scroll = Math.min(Math.max(0, S.scroll), S.n / S.fps - span); }
function keepPlayheadVisible() {
  const S = D, span = (S.n / S.fps) / S.zoom;
  if (S.t < S.scroll || S.t > S.scroll + span * 0.92) { S.scroll = S.t - span * 0.15; clampScroll(); }
}
function drawTimeline() {
  const S = D, cv = $("#cizelge"); if (!cv) return;
  const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = timelineHeight();
  if (cv.width !== Math.round(W * dpr)) sizeTimeline();
  const c = cv.getContext("2d");
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.fillStyle = "#0c0c0f"; c.fillRect(0, 0, W, H);
  const pps = pxPerSec(), x0 = LANE.gutter, tx = t => x0 + (t - S.scroll) * pps;
  const fps = S.fps, f0 = Math.max(0, Math.floor(S.scroll * fps)), f1 = Math.min(S.n, Math.ceil((S.scroll + (W - x0) / pps) * fps));
  // ruler
  const steps = [1, 2, 5, 10, 15, 30, 60, 120, 300];
  const step = steps.find(s => s * pps > 70) || 600;
  c.font = '500 10px "JetBrains Mono", monospace'; c.textBaseline = "top";
  for (let t = Math.floor(S.scroll / step) * step; t < S.scroll + (W - x0) / pps; t += step) {
    const x = tx(t); if (x < x0) continue;
    c.fillStyle = "#2c2c33"; c.fillRect(x, 0, 1, H);
    c.fillStyle = "#8a8a93"; c.fillText(fmt(t), x + 4, 5);
  }
  let y = LANE.ruler;
  const rowLabel = (txt, yy, hh, col) => { c.fillStyle = col || "#9a9a9a"; c.font = '600 10.5px "Instrument Sans", sans-serif'; c.textBaseline = "middle"; c.fillText(txt, 10, yy + hh / 2); };
  const drawCuts = (shots, yy, hh, alpha) => {
    for (const sh of shots) {
      if (sh.end < f0 || sh.start > f1) continue;
      const a = Math.max(x0, tx(sh.start / fps)), b = tx(sh.end / fps);
      const cam = S.camById[sh.camera], col = cam ? cam.color : "#888";
      c.globalAlpha = alpha; c.fillStyle = col; roundRect(c, a + 0.5, yy + 2, Math.max(1, b - a - 1), hh - 4, 4); c.fill();
      c.globalAlpha = 1;
      if (b - a > 34) { c.fillStyle = "#000"; c.font = '700 10px "Instrument Sans", sans-serif'; c.textBaseline = "middle"; c.fillText(sh.camera, a + 6, yy + hh / 2); }
    }
  };
  rowLabel("AUTO CUT", y, LANE.cut, "#ededed");
  drawCuts(S.shots, y, LANE.cut, 0.95); y += LANE.cut;
  if (S.oracle) { rowLabel("REFERENCE", y, LANE.cut); drawCuts(S.oracle, y, LANE.cut, 0.42); y += LANE.cut; }
  y += LANE.gap;
  // people lanes
  const stepF = Math.max(1, Math.floor(fps / Math.max(1, pps / 3)));
  for (const p of S.people) {
    const hh = LANE.person, top = y + 3, base = y + hh - 7;
    c.fillStyle = "#111115"; c.fillRect(x0, y + 1, W - x0, hh - 2);
    rowLabel(`${p.id}${p.role ? " · " + p.role : ""}`, y, hh, p.color);
    // true speech: faint band over the lane (the solid strip along the bottom is drawn after the area)
    const truthRuns = (S.truth?.[p.id] || []).filter(([s, e]) => !(e < f0 || s > f1));
    for (const [s, e] of truthRuns) {
      const a = Math.max(x0, tx(s / fps)), b = tx(e / fps);
      c.fillStyle = "rgba(255,255,255,.06)"; c.fillRect(a, y + 1, b - a, hh - 2);
    }
    // fused probability area
    const arr = S.series[S.source === "truth" ? "fused" : S.source]?.[p.id] || S.series.fused[p.id];
    c.beginPath(); c.moveTo(Math.max(x0, tx(f0 / fps)), base);
    for (let f = f0; f < f1; f += stepF) { const v = prob(arr, f); c.lineTo(tx(f / fps), base - (isNaN(v) ? 0 : v) * (base - top)); }
    c.lineTo(tx(f1 / fps), base); c.closePath();
    c.globalAlpha = 0.55; c.fillStyle = p.color; c.fill(); c.globalAlpha = 1;
    c.strokeStyle = p.color; c.lineWidth = 1; c.stroke();
    for (const [s, e] of truthRuns) {
      const a = Math.max(x0, tx(s / fps)), b = tx(e / fps);
      c.fillStyle = "rgba(255,255,255,.85)"; c.fillRect(a, y + hh - 5, Math.max(1.5, b - a), 3);
    }
    // threshold line
    const thr = S.params.on_threshold ?? 0.6;
    c.fillStyle = "rgba(255,255,255,.12)"; c.fillRect(x0, base - thr * (base - top), W - x0, 1);
    y += hh;
  }
  // gutter
  c.fillStyle = "rgba(12,12,15,.0)";
  c.fillStyle = "#2a2a30"; c.fillRect(x0 - 1, 0, 1, H);
  // playhead
  const px = tx(S.t);
  if (px >= x0) {
    c.fillStyle = "#F4F4F6"; c.fillRect(px - 0.75, 0, 1.5, H);
    c.beginPath(); c.moveTo(px - 6, 0); c.lineTo(px + 6, 0); c.lineTo(px, 8); c.closePath(); c.fill();
  }
}

// ------------------------------------------------------------------ main loop
function loop() {
  if (!D || !D.alive) return;
  syncMedia();
  if (D.playing) keepPlayheadVisible();
  drawStage();
  drawTimeline();
  requestAnimationFrame(loop);
}

// ------------------------------------------------------------------ director & panels
let redirectTimer = null;
function scheduleRedirect() { clearTimeout(redirectTimer); redirectTimer = setTimeout(redirect, 120); }
async function redirect() {
  const S = D;
  const res = await api(`/api/sessions/${S.meta.id}/direct`, { method: "POST", body: JSON.stringify({ params: S.params, source: S.source, visual_weight: S.visualWeight }) });
  if (!D) return;
  S.result = res; S.shots = res.shots;
  $("#shot-say").textContent = res.shots.length;
  const screen = {};
  for (const sh of S.shots) screen[sh.camera] = (screen[sh.camera] || 0) + (sh.end - sh.start);
  for (const c of S.cams) { const el = $(`[data-screen="${CSS.escape(c.id)}"]`); if (el) el.textContent = `${Math.round(100 * (screen[c.id] || 0) / S.n)}%`; }
  lastShot = -2;
  if (S.tab === "director") updateSummary(); else renderPanel();
}

const SLIDERS = [
  { k: "visual_weight", label: "Face weight in fusion", min: 0, max: 1, step: 0.05, fmt: v => `${Math.round(v * 100)}% face`, help: "0 = microphones only, 1 = faces only.", only: "fused" },
  { k: "on_threshold", label: "Speech starts above", min: 0.3, max: 0.9, step: 0.02, fmt: v => v.toFixed(2), method: "rules" },
  { k: "off_threshold", label: "Speech ends below", min: 0.1, max: 0.7, step: 0.02, fmt: v => v.toFixed(2), method: "rules" },
  { k: "smooth_sec", label: "Smoothing", min: 0, max: 1, step: 0.04, fmt: v => `${v.toFixed(2)} s` },
  { k: "min_turn_sec", label: "Ignore turns shorter than", min: 0, max: 3, step: 0.1, fmt: v => `${v.toFixed(1)} s`, help: "Backchannels (\"yeah\", \"mm-hm\") do not trigger a cut.", method: "rules" },
  { k: "min_shot_sec", label: "Shortest shot", min: 0.5, max: 6, step: 0.1, fmt: v => `${v.toFixed(1)} s` },
  { k: "silence_to_wide_sec", label: "Silence → wide after", min: 0, max: 10, step: 0.5, fmt: v => v > 0 ? `${v.toFixed(1)} s` : "off", method: "rules" },
  { k: "max_closeup_sec", label: "Cutaway after long close-up", min: 0, max: 30, step: 1, fmt: v => v > 0 ? `${v} s` : "off", method: "rules" },
  { k: "switch_cost_sec", label: "Cost of a cut", min: 0, max: 3, step: 0.05, fmt: v => `${v.toFixed(2)} s`, help: "Seconds of confident speech needed to justify a cut.", method: "viterbi" },
  { k: "wide_bias", label: "Wide-shot bias", min: 0, max: 0.4, step: 0.01, fmt: v => v.toFixed(2), method: "viterbi" },
];
function renderPanel() {
  const S = D, el = $("#panel");
  $$("[data-tab]").forEach(b => b.classList.toggle("secili", b.dataset.tab === S.tab));
  if (S.tab === "director") {
    const val = k => k === "visual_weight" ? S.visualWeight : (S.params[k] ?? 0);
    el.innerHTML = `
      <div class="yan-bolum">
        <div class="ozet-satir" id="ozet"></div>
        <div class="ozet-satir" id="ozet2"></div>
      </div>
      <div class="yan-bolum">
        <h4>Evidence</h4>
        <div class="segment genis" id="kaynak">${[["fused", "Faces + mics"], ["visual", "Faces"], ["mic", "Mics"]].map(([k, l]) =>
          `<button data-k="${k}" class="${S.source === k ? "secili" : ""}" ${k !== "visual" && !S.meta.all_mics ? 'disabled title="Needs a headset microphone for every person"' : ""}>${l}</button>`).join("")}</div>
        <h4>Director</h4>
        <div class="segment genis" id="yontem">${[["rules", "Rules"], ["viterbi", "Viterbi (optimal)"]].map(([k, l]) =>
          `<button data-k="${k}" class="${S.params.method === k ? "secili" : ""}">${l}</button>`).join("")}</div>
        <label class="anahtar"><input type="checkbox" id="overlap" ${S.params.overlap_to_wide ? "checked" : ""}> Two people talking → wide shot</label>
      </div>
      <div class="yan-bolum">
        ${SLIDERS.map(s => {
          const off = (s.only && s.only !== S.source) || (s.method && s.method !== S.params.method);
          const v = val(s.k) ?? 0;
          return `<div class="alan ${off ? "pasif" : ""}"><div class="ust"><label>${s.label}</label><span class="deger" data-v="${s.k}">${s.fmt(+v || 0)}</span></div>
            <input type="range" data-k="${s.k}" min="${s.min}" max="${s.max}" step="${s.step}" value="${+v || 0}">
            ${s.help ? `<div class="yardim">${s.help}</div>` : ""}</div>`;
        }).join("")}
        <button class="dugme kucuk" id="sifirla">Reset to defaults</button>
      </div>`;
    $$("#kaynak button").forEach(b => b.onclick = () => { S.source = b.dataset.k; renderPanel(); scheduleRedirect(); });
    $$("#yontem button").forEach(b => b.onclick = () => { S.params.method = b.dataset.k; renderPanel(); scheduleRedirect(); });
    $("#overlap").onchange = e => { S.params.overlap_to_wide = e.target.checked; scheduleRedirect(); };
    $$("input[type=range][data-k]").forEach(r => r.oninput = () => {
      const s = SLIDERS.find(x => x.k === r.dataset.k), v = +r.value;
      if (s.k === "visual_weight") S.visualWeight = v; else S.params[s.k] = v;
      $(`[data-v="${s.k}"]`).textContent = s.fmt(v);
      scheduleRedirect();
    });
    $("#sifirla").onclick = () => { S.params = { ...S.meta.director }; S.visualWeight = S.meta.visual_weight; S.source = S.meta.all_mics ? "fused" : "visual"; renderPanel(); scheduleRedirect(); };
    updateSummary();
  } else if (S.tab === "shots") {
    el.innerHTML = S.shots.map((sh, i) => {
      const cam = S.camById[sh.camera];
      return `<div class="cekim" data-i="${i}"><span class="serit-renk" style="background:${cam?.color || "#888"}"></span>
        <div><div class="ust"><span>${fmt(sh.start / S.fps, S.fps)}</span><span class="rozet">${esc(sh.camera)}</span><span>${esc(cam?.shot || "")}</span></div>
        <div class="neden">${esc(sh.reason)}</div></div><span class="sure">${((sh.end - sh.start) / S.fps).toFixed(1)} s</span></div>`;
    }).join("");
    $$(".cekim").forEach(x => x.onclick = () => seek(S.shots[+x.dataset.i].start / S.fps + 0.001));
  } else if (S.tab === "metrics") {
    const r = S.result || {}, asd = r.asd || {};
    el.innerHTML = `
      <div class="yan-bolum">
        <h4>Active speaker detection</h4>
        <div class="soluk" style="font-size:12px;margin-top:-6px">Average precision of the ${S.source === "fused" ? "fused" : S.source === "visual" ? "face-only" : "microphone-only"} speaking probability against the true speech of every person.</div>
        ${S.people.map(p => { const a = asd[p.id]?.ap; return `<div class="bar-satir"><span><span class="renk-nokta" style="background:${p.color}"></span> ${esc(p.id)}${p.role ? " · " + esc(p.role) : ""}</span>
          <div class="bar"><i style="width:${a ? a * 100 : 0}%;background:${p.color}"></i></div><span class="mono">${a != null ? (a * 100).toFixed(1) : "–"}</span></div>`; }).join("")}
        <div class="bar-satir"><b>Mean AP</b><span></span><b class="mono">${asd.mean_ap != null ? (asd.mean_ap * 100).toFixed(1) : "–"}</b></div>
      </div>
      <div class="yan-bolum">
        <h4>Against the reference cut</h4>
        <div class="ozet-satir" id="ozet2"></div>
        <div class="soluk2" style="font-size:11.5px">Reference cut: the same rules applied to the true speech labels. Cuts match within ±0.5 s.</div>
      </div>
      <div class="yan-bolum">
        <h4>All directors, default settings</h4>
        <div id="kiyas"><span class="soluk"><span class="spin"></span> computing…</span></div>
      </div>`;
    updateSummary();
    (S.bench ? Promise.resolve({ rows: S.bench }) : api(`/api/sessions/${S.meta.id}/benchmark`)).then(b => {
      S.bench = b.rows;
      const best = Math.max(...b.rows.map(r => r.agreement ?? 0));
      $("#kiyas").innerHTML = `<table class="tablo"><tr><th>Evidence</th><th>Director</th><th class="n">Agree</th><th class="n">Cut F1</th><th class="n">Cuts/min</th></tr>
        ${b.rows.map(r => `<tr class="${r.agreement === best ? "en-iyi" : ""} ${r.source === S.source && r.method === S.params.method ? "simdiki" : ""}">
          <td>${esc(r.label)}</td><td>${esc(r.method)}</td><td class="n">${r.agreement != null ? (r.agreement * 100).toFixed(1) : "–"}</td>
          <td class="n">${r.cut_f1 != null ? (r.cut_f1 * 100).toFixed(1) : "–"}</td><td class="n">${r.cuts_per_min}</td></tr>`).join("")}</table>`;
    }).catch(e => { $("#kiyas").textContent = String(e); });
  } else if (S.tab === "export") {
    el.innerHTML = `
      <div class="yan-bolum">
        <h4>Export the current cut</h4>
        <div class="disa-aktar">
          <button data-x="edl"><i>${ICON.edl}</i><div><b>EDL</b><br><span>CMX 3600 — DaVinci Resolve, Premiere, Avid</span></div><span class="kbd">.edl</span></button>
          <button data-x="otio"><i>${ICON.otio}</i><div><b>OpenTimelineIO</b><br><span>Video track + master audio track</span></div><span class="kbd">.otio</span></button>
          <button data-x="csv"><i>${ICON.csv}</i><div><b>Shot list</b><br><span>Camera, in, out and source timecodes</span></div><span class="kbd">.csv</span></button>
        </div>
      </div>
      <div class="yan-bolum soluk" style="font-size:12.5px;line-height:1.55">
        In DaVinci Resolve: import the camera files into the media pool, then <b style="color:var(--metin)">File › Import › Timeline</b> and choose the EDL or OTIO file.
        Every shot links to its camera file at the right source timecode.
      </div>`;
    $$("[data-x]").forEach(b => b.onclick = () => exportFile(b.dataset.x));
  }
}
function updateSummary() {
  const S = D, r = S.result; if (!r) return;
  const o = $("#ozet"), o2 = $("#ozet2"), v = r.vs_oracle;
  if (o) o.innerHTML = `
    <div class="ozet-kutu"><div class="etiket">Shots</div><div class="deger">${r.stats.shots}</div></div>
    <div class="ozet-kutu"><div class="etiket">Cuts/min</div><div class="deger">${r.stats.cuts_per_min}</div></div>
    <div class="ozet-kutu"><div class="etiket">Avg shot</div><div class="deger">${r.stats.mean_shot_sec}<small> s</small></div></div>`;
  if (o2 && v) o2.innerHTML = `
    <div class="ozet-kutu vurgu"><div class="etiket">Agreement</div><div class="deger">${(v.agreement * 100).toFixed(1)}<small>%</small></div></div>
    <div class="ozet-kutu"><div class="etiket">Cut F1</div><div class="deger">${(v.cut_f1 * 100).toFixed(1)}<small>%</small></div></div>
    <div class="ozet-kutu"><div class="etiket">Ref. cuts</div><div class="deger">${v.ref.cuts_per_min}<small> /min</small></div></div>`;
}
async function exportFile(kind) {
  const S = D;
  const r = await fetch(`/api/sessions/${S.meta.id}/export/${kind}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ shots: S.shots }) });
  if (!r.ok) return toast("Export failed");
  const blob = await r.blob(), a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = `${S.meta.id}.${kind === "csv" ? "csv" : kind}`; a.click();
  toast(`${kind.toUpperCase()} exported: ${S.shots.length} shots`);
}

route();
// small hook for automated screenshots / demos
window.ASD = { seek: t => D && seek(t), play: on => D && setPlaying(on), state: () => D, tab: k => { if (D) { D.tab = k; renderPanel(); } }, view: v => D && setView(v) };
