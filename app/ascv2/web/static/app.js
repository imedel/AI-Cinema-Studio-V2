// ASCV2 — interfaz web (español, modo oscuro). Sin dependencias externas.

// 2.2.1: versión de esta interfaz. Si el servidor es de otra versión (el navegador guardó un app.js viejo
// tras actualizar), se recarga una vez para coger la interfaz nueva.
const APP_VERSION = "2.3.2";
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const view = $("#view");
const S = {
  status: null,
  studio: { preset: "draft", engine: "", upload: null, uploadUrl: null, task: null, result: null,
    audio: { on: false, source: "voice", mode: "replace", fit: "extend", volume: 1 }, subs: { on: false, source: "auto", burn: true }, saveTo: null,
    // 2.3 · personaje en la imagen del Estudio (vista previa con FLUX.2) y recomendaciones
    cast: { on: false, items: [], dialogo: [], interaccion: "", voz: "ninguna", identidad: "auto", integrar: false, comprobar: false, topologia: "single", vestuario: true, inicio: "referencia", fuerza: 1.3, vigilar: true },
    compose: { task: null, result: null, original: null, used: false } },
  voices: null,
  flf: { flf: true, preset: "draft", upload: null, uploadUrl: null, endUpload: null, endUrl: null, endStrength: 1.0, task: null, result: null,
    // 2.2 · personajes en la escena
    cast: { on: false, items: [], dialogo: [], interaccion: "", voz: "ltx", identidad: "auto", integrar: false, comprobar: false, topologia: "single", vestuario: true, fuerza: 1.3, vigilar: true } },
  chars: null,
};

// ---------- utilidades ----------
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const gb = (b) => (b ? (b / 1024 ** 3).toFixed(1) + " GB" : "—");
const secs = (s) => { if (s == null) return "—"; s = Math.round(s); if (s < 60) return s + " s"; const m = Math.floor(s / 60); if (m < 60) return `${m} min ${s % 60} s`; return `${Math.floor(m / 60)} h ${m % 60} min`; };
const pressureTxt = { green: "verde", amber: "ámbar", red: "roja", unknown: "—" };
const presetTxt = { draft: "Borrador", final: "Final", smoke: "Prueba" };
const dotHtml = (st) => `<span class="dot ${esc(st)}"></span>`;

async function api(path, { method = "GET", json, form } = {}) {
  const opts = { method, headers: { "X-ASCV2": "1" } };
  if (json !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(json); }
  if (form) opts.body = form;
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { const d = await r.json(); msg = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail); } catch { /* */ }
    throw new Error(msg);
  }
  return r.json();
}

function toast(msg, kind = "") {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast " + kind; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), kind === "err" ? 7000 : 3500);
}

async function guard(fn, btn) {
  if (btn) btn.disabled = true;
  try { return await fn(); } catch (e) { toast(e.message || String(e), "err"); } finally { if (btn) btn.disabled = false; }
}

const pollers = new Map();
function pollTask(id, onUpdate, interval = 1000) {
  stopPoll(id);
  const h = { alive: true, t: null, stop() { this.alive = false; clearTimeout(this.t); } };
  pollers.set(id, h);
  const tick = async () => {
    if (!h.alive) return;
    try {
      const t = await api(`/api/tasks/${id}`);
      if (!h.alive) return;
      onUpdate(t);
      if (["done", "error", "cancelled"].includes(t.state)) { stopPoll(id); refreshIndicator(); return; }
    } catch (e) { /* servidor ocupado: reintentar */ }
    if (h.alive) h.t = setTimeout(tick, interval);
  };
  tick();
}
function stopPoll(id) { const p = pollers.get(id); if (p) { if (p.stop) p.stop(); else clearTimeout(p); pollers.delete(id); } }
function stopAllPolls() { for (const id of [...pollers.keys()]) stopPoll(id); }

// Markdown mínimo y seguro (se escapa todo antes de dar formato): ayuda y skills
function mdInline(t) {
  return esc(t)
    .replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (m, alt, src) => /^(\/|https?:)/.test(src) || /^[\w./-]+$/.test(src) ? `<img class="mdimg" loading="lazy" alt="${alt}" src="${src.startsWith("/") || src.startsWith("http") ? src : "/help/" + src}">` : m)
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, txt, href) => /^(https?:|#)/.test(href) ? `<a href="${href}" ${href.startsWith("#") ? "" : 'target="_blank" rel="noopener"'}>${txt}</a>` : txt)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*\w])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>");
}
function md(src) {
  const lines = String(src || "").replace(/\r/g, "").split("\n");
  const out = []; let i = 0;
  const isTable = (l) => /^\s*\|.*\|\s*$/.test(l);
  while (i < lines.length) {
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    let m;
    if ((m = l.match(/^(#{1,4})\s+(.*)$/))) { const n = Math.min(4, m[1].length + 1); const id = m[2].toLowerCase().normalize("NFD").replace(/[^\w\s-]/g, "").trim().replace(/\s+/g, "-"); out.push(`<h${n} id="h-${id}">${mdInline(m[2])}</h${n}>`); i++; continue; }
    if (/^```/.test(l)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; out.push(`<pre class="log">${esc(buf.join("\n"))}</pre>`); continue; }
    if (/^>\s?/.test(l)) { const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, "")); out.push(`<div class="note small">${mdInline(buf.join(" "))}</div>`); continue; }
    if (isTable(l) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => mdInline(c.trim()));
      const head = cells(l); i += 2; const rows = [];
      while (i < lines.length && isTable(lines[i])) rows.push(cells(lines[i++]));
      out.push(`<div class="table-wrap"><table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`); continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const ordered = /^\s*\d+\./.test(l); const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        let item = lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, "");
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) item += " " + lines[i++].trim();
        items.push(`<li>${mdInline(item)}</li>`);
      }
      out.push(ordered ? `<ol>${items.join("")}</ol>` : `<ul>${items.join("")}</ul>`); continue;
    }
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|>|\s*([-*]|\d+\.)\s+)/.test(lines[i]) && !isTable(lines[i])) buf.push(lines[i++]);
    out.push(`<p>${mdInline(buf.join(" "))}</p>`);
  }
  return out.join("\n");
}
function modal(title, html) {
  const d = document.createElement("dialog"); d.className = "modal";
  d.innerHTML = `<div class="row between"><h2 style="margin:0">${esc(title)}</h2><button class="small ghost" data-close>Cerrar ✕</button></div><div class="mdbody">${html}</div>`;
  document.body.appendChild(d);
  d.addEventListener("close", () => d.remove());
  $("[data-close]", d).onclick = () => d.close();
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  d.showModal();
  return d;
}
async function showSkill(id) {
  const r = await api(`/api/skills/${encodeURIComponent(id)}`);
  modal(`Skill · ${r.nombre}`, `<p class="muted">${esc(r.resumen)}</p>${md(r.markdown)}
    <details><summary>Instrucciones completas que recibe el modelo (ejemplo para un clip de 5 s)</summary><pre class="log">${esc(r.system_prompt)}</pre></details>`);
}

function barHtml(pct, indet = false) { return `<div class="bar ${indet ? "indeterminate" : ""}"><i style="width:${indet ? 35 : Math.max(0, Math.min(100, pct || 0))}%"></i></div>`; }

async function refreshStatus() { S.status = await api("/api/status"); checkVersion(S.status); return S.status; }
function checkVersion(st) {
  if (!st || !st.version || st.version === APP_VERSION) return;
  const k = "ascv2-reload-" + st.version;
  if (sessionStorage.getItem(k)) return;  // como mucho una recarga por versión (evita bucles)
  sessionStorage.setItem(k, "1"); location.reload();
}

async function refreshIndicator() {
  try {
    const st = await api("/api/status");
    S.status = st;
    const el = $("#task-indicator");
    const act = st.active_tasks || [];
    if (act.length) { el.hidden = false; el.textContent = act.length === 1 ? act[0].title : `${act.length} tareas en curso`; }
    else el.hidden = true;
    const q = $("#qcount"); if (q) { q.hidden = !st.queue; q.textContent = st.queue || ""; }
  } catch { /* */ }
}
$("#task-indicator").addEventListener("click", () => (location.hash = "#/cola"));
setInterval(refreshIndicator, 5000);

// ---------- enrutado ----------
const routes = { asistente: renderWizard, estudio: renderStudio, fotogramas: renderFlf, avatares: renderAvatars, cola: renderQueue, proyectos: renderProjects, voces: renderVoices, modelos: renderModels, evaluacion: renderBench, ajustes: renderSettings, ayuda: renderHelp };
async function router() {
  stopAllPolls();
  const st = await refreshStatus().catch(() => null);
  let page = (location.hash.replace(/^#\//, "") || "").split("/")[0];
  if (st && st.first_run && page !== "asistente" && page !== "ayuda") page = "asistente";
  if (!routes[page]) page = st && st.first_run ? "asistente" : "estudio";
  $("#tabs").classList.toggle("hidden", page === "asistente" && st?.first_run);
  $$("#tabs a").forEach((a) => a.classList.toggle("active", a.dataset.tab === page));
  view.innerHTML = '<div class="loading">Cargando…</div>';
  try { await routes[page](); } catch (e) { view.innerHTML = `<div class="card note err">Error: ${esc(e.message)}</div>`; }
  view.focus({ preventScroll: true });
  refreshIndicator();
}
window.addEventListener("hashchange", router);

// =====================================================================
// ASISTENTE DE PRIMER ARRANQUE (apartado 6.4)
// =====================================================================
const W = { step: 1, checks: null, package: null, withLlm: false, net: null };

async function renderWizard() {
  const cfg = S.status.config;
  W.step = cfg.wizard.step || 1;
  W.package = W.package || cfg.package || "recomendado";
  W.withLlm = cfg.prompt_enhance || W.withLlm;
  drawWizard();
}
async function setStep(n) {
  W.step = n;
  await api("/api/wizard", { method: "POST", json: { step: n } }).catch(() => {});
  drawWizard();
}
function wizardFrame(title, lead, body, { back = true, next = null, nextLabel = "Siguiente", nextDisabled = false } = {}) {
  const steps = Array.from({ length: 7 }, (_, i) => `<span class="${i + 1 < W.step ? "done" : i + 1 === W.step ? "now" : ""}"></span>`).join("");
  view.innerHTML = `<div class="wizard">
    <div class="row between small muted"><span>Paso ${W.step} de 7</span><span>Puedes cerrar en cualquier momento: seguirá donde lo dejaste.</span></div>
    <div class="steps">${steps}</div>
    <div class="card"><h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}<div id="wbody">${body}</div>
    <div class="wizard-nav">${back && W.step > 1 ? '<button class="big ghost" id="wback">← Atrás</button>' : "<span></span>"}
    ${next ? `<button class="big primary" id="wnext" ${nextDisabled ? "disabled" : ""}>${nextLabel}</button>` : ""}</div></div></div>`;
  $("#wback")?.addEventListener("click", () => setStep(W.step - 1));
  if (next) $("#wnext").addEventListener("click", next);
}
function drawWizard() { ({ 1: wStep1, 2: wStep2, 3: wStep3, 4: wStep4, 5: wStep5, 6: wStep6, 7: wStep7 }[W.step] || wStep1)(); }

// Paso 1 — Bienvenida y comprobación del equipo
function wStep1() {
  wizardFrame("Te damos la bienvenida a AI Studio Cinema",
    "Vamos a comprobar que tu Mac y tu disco están listos. Solo tienes que pulsar los botones grandes.",
    `<div id="checks"><button class="big primary" id="runchecks">Comprobar mi equipo</button>
     <p class="small muted" style="margin-top:12px">Tarda unos segundos: mira el chip, la memoria, el disco y su velocidad.</p></div>
     <details style="margin-top:18px"><summary>¿Cómo se abre ASCV2 la próxima vez?</summary>
       <p>Doble clic en <b>«Abrir ASCV2»</b> (en la carpeta ASCV2 de tu disco). Se abre una ventana de <b>Terminal</b> que arranca ASCV2 y,
       a los pocos segundos, el navegador. <b>Deja esa ventana abierta</b> mientras trabajas (puedes minimizarla con ⌘M).
       Si macOS pregunta por acceso a <b>«Volúmenes extraíbles»</b>, pulsa <b>Permitir</b>: ASCV2 vive en tu disco externo.</p></details>`,
    { back: false, next: () => setStep(2), nextLabel: "Siguiente →", nextDisabled: true });
  $("#runchecks").addEventListener("click", (ev) => guard(async () => {
    ev.target.textContent = "Comprobando…";
    W.checks = await api(`/api/system/checks`, { method: "POST", json: {} });
    await api("/api/wizard", { method: "POST", json: { checks: { overall: W.checks.overall, at: Date.now() } } });
    drawChecks();
  }, ev.target));
  if (W.checks) drawChecks();
}
function drawChecks() {
  const c = W.checks;
  const msg = { green: "Todo en verde: tu equipo está listo.", amber: "Se puede usar, pero hay cosas que mejorar (en ámbar).", red: "Hay algo en rojo que impide usar ASCV2 tal como está." }[c.overall];
  const actions = { gpu_limit: '<button class="small" data-act="gpu">Ajustar</button>', index: '<button class="small" data-act="disk">Preparar disco</button>' };
  $("#checks").innerHTML = `<div class="traffic">${dotHtml(c.overall)}<b>${msg}</b></div>
    <ul class="checks">${c.checks.map((k) => `<li>${dotHtml(k.status)}<div><b>${esc(k.title)}</b> · <span class="muted">${esc(k.value)}</span>
      ${k.advice ? `<div class="small muted">${esc(k.advice)}</div>` : ""}</div><div>${k.status !== "green" && actions[k.id] ? actions[k.id] : ""}</div></li>`).join("")}</ul>
    <div class="row" style="margin-top:12px"><button class="small ghost" id="recheck">Volver a comprobar</button></div>`;
  $("#recheck").onclick = () => { W.checks = null; wStep1(); $("#runchecks").click(); };
  $$("[data-act=gpu]").forEach((b) => (b.onclick = () => guard(async () => { const r = await api("/api/admin/gpu-limit", { method: "POST", json: {} }); toast(`Memoria para la GPU: ${(r.mb / 1024).toFixed(0)} GB`, "ok"); $("#recheck").click(); }, b)));
  $$("[data-act=disk]").forEach((b) => (b.onclick = () => guard(async () => { await api("/api/admin/prepare-disk", { method: "POST" }); toast("Disco preparado", "ok"); $("#recheck").click(); }, b)));
  const chip = c.checks.find((k) => k.id === "chip");
  $("#wnext").disabled = !(chip && chip.status !== "red") && !S.status.dev;
}

// Paso 2 — Paquete de modelos
async function wStep2() {
  const pk = await api("/api/packages");
  const card = (id, p) => `<button class="choice ${W.package === id ? "on" : ""}" data-pkg="${id}">
      <div class="row between"><h3 style="margin:0">${esc(p.label)}</h3>${id === "recomendado" ? '<span class="pill accent">Recomendado</span>' : ""}</div>
      <div class="size">${p.size_gb.toFixed(0)} GB</div><div class="small muted" data-eta="${id}">Tiempo de descarga: pulsa «Medir conexión»</div>
      <p class="small" style="margin:8px 0 6px">${esc(p.purpose)}</p>
      <div class="small muted">${p.models.map((m) => esc(m.label)).join(" · ")}</div></button>`;
  wizardFrame("Elige un paquete de modelos", "Puedes cambiarlo más tarde desde el Gestor de modelos.",
    `<div class="grid three">${Object.entries(pk).map(([id, p]) => card(id, p)).join("")}</div>
     <label class="check" style="margin-top:16px"><input type="checkbox" id="withllm" ${W.withLlm ? "checked" : ""}>
       <span>Incluir la <b>mejora automática del texto</b> (modelo de visión local Qwen3-VL, +3,1 GB). Mira tu foto y convierte «ella sonríe» en la descripción que mejor entiende cada motor (Wan o LTX).</span></label>
     <div class="row" style="margin-top:14px"><button id="net">Medir conexión</button><span id="netres" class="small muted"></span></div>
     <div id="space" style="margin-top:14px"></div>`,
    { next: async () => { await api("/api/wizard", { method: "POST", json: { package: W.package, with_llm: W.withLlm } }); setStep(3); } });
  const updEta = () => { if (!W.net) return; for (const [id, p] of Object.entries(W.net.packages)) { const el = $(`[data-eta=${id}]`); if (el) el.textContent = p.eta_min != null ? `Descarga estimada: ${secs(p.eta_min * 60)}` : "No se pudo medir"; } };
  const checkSpace = async () => {
    const r = await api(`/api/system/checks?package=${W.package}&with_llm=${W.withLlm}`);
    const sp = r.checks.find((k) => k.id === "space");
    $("#space").innerHTML = sp ? `<div class="traffic">${dotHtml(sp.status)}<div><b>${esc(sp.value)}</b>${sp.advice ? `<div class="small muted">${esc(sp.advice)}</div>` : ""}</div></div>` : "";
    $("#wnext").disabled = sp && sp.status === "red";
  };
  $$("[data-pkg]").forEach((b) => (b.onclick = () => { W.package = b.dataset.pkg; $$("[data-pkg]").forEach((x) => x.classList.toggle("on", x === b)); checkSpace(); }));
  $("#withllm").onchange = (e) => { W.withLlm = e.target.checked; checkSpace(); };
  $("#net").onclick = (ev) => guard(async () => { $("#netres").textContent = "Midiendo…"; W.net = await api("/api/system/netspeed", { method: "POST" }); $("#netres").textContent = W.net.mb_s ? `${W.net.mb_s} MB/s` : "No se pudo medir"; updEta(); }, ev.target);
  updEta(); checkSpace();
}

// Paso 3 — Licencias
async function wStep3() {
  const L = await api(`/api/licenses?package=${W.package}&with_llm=${W.withLlm}`);
  const accepted = new Set(L.licenses.filter((l) => l.accepted).map((l) => l.id));
  wizardFrame("Licencias de los modelos", "Resumen en lenguaje claro. Marca cada casilla para aceptarla.",
    `<div class="stack">${L.licenses.map((l) => `<div class="card flat"><label class="check"><input type="checkbox" data-lic="${esc(l.id)}" ${l.accepted ? "checked" : ""}>
        <span><b>${esc(l.name)}</b> <span class="muted small">· ${esc(l.models.join(", "))}</span><br>${esc(l.summary || "")}
        ${l.url ? `<br><a href="${esc(l.url)}" target="_blank" rel="noopener">Leer la licencia completa</a>` : ""}</span></label></div>`).join("")}</div>
     ${L.gated.length ? `<hr><h3>Cuenta de Hugging Face</h3>
       <p>${L.gated.map((g) => esc(g.label)).join(", ")} exige aceptar la licencia con tu cuenta. Es gratis:</p>
       <ol class="small"><li>Crea una cuenta en <a href="https://huggingface.co/join" target="_blank" rel="noopener">huggingface.co/join</a>.</li>
       ${L.gated.map((g) => `<li>Abre <a href="https://huggingface.co/${esc(g.repo)}" target="_blank" rel="noopener">${esc(g.repo)}</a> y pulsa <b>«Agree and access repository»</b>.</li>`).join("")}
       <li>Ve a <a href="https://huggingface.co/settings/tokens" target="_blank" rel="noopener">Settings → Access Tokens</a>, pulsa <b>«Create new token»</b>, tipo <b>«Read»</b>, y copia el código (empieza por <code>hf_</code>).</li>
       <li>Pégalo aquí. Se guarda en el <b>llavero de macOS</b>, nunca en un archivo de texto.</li></ol>
       <div class="row"><input type="password" id="tok" placeholder="hf_…" style="max-width:360px" autocomplete="off"><button id="savetok">Guardar token</button>
       <span id="tokst" class="pill ${L.has_token ? "ok" : ""}">${L.has_token ? "Token guardado ✓" : "Sin token"}</span></div>` : ""}`,
    {
      next: async () => { await api("/api/licenses/accept", { method: "POST", json: { licenses: [...accepted] } }); setStep(4); },
      nextDisabled: true,
    });
  let hasTok = L.has_token;
  const upd = () => { $("#wnext").disabled = !(L.licenses.every((l) => accepted.has(l.id)) && (!L.gated.length || hasTok)); };
  $$("[data-lic]").forEach((c) => (c.onchange = () => { c.checked ? accepted.add(c.dataset.lic) : accepted.delete(c.dataset.lic); upd(); }));
  $("#savetok")?.addEventListener("click", (ev) => guard(async () => { await api("/api/token", { method: "POST", json: { token: $("#tok").value } }); $("#tok").value = ""; hasTok = true; $("#tokst").textContent = "Token guardado ✓"; $("#tokst").className = "pill ok"; upd(); }, ev.target));
  upd();
}

// Paso 4 — Descarga
async function wStep4() {
  const cfg = (await refreshStatus()).config;
  const ids = cfg.selected_models;
  wizardFrame("Descargando los modelos", "Cada archivo se comprueba con su huella SHA-256. Si se corta internet, se reanuda donde lo dejó.",
    `<div id="dl"><button class="big primary" id="startdl">Empezar la descarga</button></div>`,
    { next: () => setStep(5), nextDisabled: true });
  const draw = (t) => {
    const models = t.progress.models || {};
    $("#dl").innerHTML = `<div class="stack">${ids.map((m) => { const p = models[m] || { state: "pending", percent: 0 };
      const st = { pending: "En cola", listing: "Consultando…", downloading: "Descargando", verifying: "Verificando", done: "Listo ✓", error: "Error", cancelled: "En pausa" }[p.state] || p.state;
      return `<div><div class="row between small"><b>${esc(m)}</b><span class="muted">${esc(st)} · ${(p.percent || 0).toFixed(1)} %
        ${p.state === "downloading" && p.speed_bps ? ` · ${(p.speed_bps / 1e6).toFixed(1)} MB/s · quedan ${secs(p.eta_s)}` : ""}</span></div>
        ${barHtml(p.percent, p.state === "listing" || p.state === "verifying")}${p.message ? `<div class="small muted">${esc(p.message)}</div>` : ""}</div>`; }).join("")}</div>
      ${t.state === "error" ? `<div class="note err" style="margin-top:12px">${esc(t.error)}</div>` : ""}
      <div class="row" style="margin-top:14px">${t.state === "running" || t.state === "queued" ? '<button id="pausedl">Pausar</button>' : '<button id="startdl" class="primary">Reanudar / reintentar</button>'}</div>`;
    $("#pausedl")?.addEventListener("click", () => api(`/api/tasks/${t.id}/cancel`, { method: "POST" }));
    $("#startdl")?.addEventListener("click", start);
    $("#wnext").disabled = t.state !== "done";
  };
  const start = () => guard(async () => { const t = await api("/api/models/download", { method: "POST", json: { ids } }); pollTask(t.id, draw); });
  $("#startdl").onclick = start;
  const active = (await api("/api/tasks?kind=download")).find((t) => ["queued", "running"].includes(t.state));
  if (active) pollTask(active.id, draw);
  else if ((await api("/api/models")).filter((m) => ids.includes(m.id)).every((m) => m.installed)) {
    $("#dl").innerHTML = '<div class="note">Todos los modelos de este paquete ya están descargados y verificados.</div>'; $("#wnext").disabled = false;
  }
}

// Paso 5 — Preparación
async function wStep5() {
  wizardFrame("Preparando los motores", "Se instala el entorno de cada motor (versiones fijadas) y, si hace falta, se convierten los modelos a MLX.",
    `<div id="prep"><button class="big primary" id="startprep">Preparar</button></div>`, { next: () => setStep(6), nextDisabled: true });
  const draw = (t) => {
    $("#prep").innerHTML = `${barHtml(100, t.state === "running" || t.state === "queued")}<p class="small muted" style="margin-top:8px">${esc(t.message || (t.state === "done" ? "Listo" : "Trabajando…"))}</p>
      <div class="log" id="preplog">${esc((t.log || []).join("\n"))}</div>
      ${t.state === "error" ? `<div class="note err" style="margin-top:10px">${esc(t.error)}</div><button class="primary" id="startprep" style="margin-top:10px">Reintentar</button>` : ""}
      ${t.state === "done" ? '<div class="note" style="margin-top:10px">Motores preparados ✓</div>' : ""}`;
    const lg = $("#preplog"); lg.scrollTop = lg.scrollHeight;
    $("#startprep")?.addEventListener("click", start);
    $("#wnext").disabled = t.state !== "done";
  };
  const start = () => guard(async () => { const t = await api("/api/prepare", { method: "POST", json: {} }); pollTask(t.id, draw); });
  $("#startprep").onclick = start;
  const active = (await api("/api/tasks?kind=prepare"))[0];
  if (active) pollTask(active.id, draw);
}

// Paso 6 — Prueba automática
async function wStep6() {
  const st = await refreshStatus();
  const engines = Object.entries(st.engines).filter(([k, e]) => e.available && k !== "demo");
  wizardFrame("Prueba automática", "Generamos un clip de 1–2 segundos a baja resolución con cada motor instalado para medir el tiempo y la memoria.",
    `<div id="smk"><p>Motores a probar: ${engines.map(([, e]) => `<span class="pill">${esc(e.label)}</span>`).join(" ") || "ninguno"}</p>
     <button class="big primary" id="startsmk">Empezar la prueba</button></div>`,
    { next: () => setStep(7), nextDisabled: true });
  const draw = (t) => {
    const res = t.progress.results || t.result || {};
    const rows = engines.map(([k, e]) => { const r = res[k];
      let s = '<span class="pill">Pendiente</span>';
      if (r && r.ok) s = `<span class="pill ok">OK · ${secs(r.time_s)} · ${gb(r.peak_memory_bytes)} · presión ${pressureTxt[r.pressure_max] || "—"}</span>`;
      else if (r) s = `<span class="pill err">Falló</span><div class="small muted">${esc(r.error)}</div><div class="small">→ ${esc(r.hint || "")}</div>
        <div class="row" style="margin-top:6px"><button class="small" data-retry="${k}">Reintentar</button><button class="small ghost" data-disable="${k}">Desactivar este motor</button></div>`;
      else if (t.progress.engine === k && t.state === "running") s = `<span class="pill accent">Probando…</span>${barHtml(t.progress.total ? 100 * t.progress.step / t.progress.total : 0, !t.progress.total)}`;
      return `<li>${dotHtml(r ? (r.ok ? "green" : "red") : "unknown")}<div><b>${esc(e.label)}</b><div>${s}</div></div><div></div></li>`; }).join("");
    $("#smk").innerHTML = `<ul class="checks">${rows}</ul>${t.state === "error" ? `<div class="note err">${esc(t.error)}</div>` : ""}`;
    $$("[data-retry]").forEach((b) => (b.onclick = () => guard(async () => { const t2 = await api("/api/smoke", { method: "POST", json: { engines: [b.dataset.retry] } }); pollTask(t2.id, (x) => { Object.assign(res, x.progress.results || {}); draw({ ...x, progress: { ...x.progress, results: res } }); }); })));
    $$("[data-disable]").forEach((b) => (b.onclick = () => guard(async () => { await api("/api/config", { method: "POST", json: { engines: { [b.dataset.disable]: { enabled: false } } } }); res[b.dataset.disable] = { ...res[b.dataset.disable], disabled: true, ok: false }; toast("Motor desactivado"); draw(t); })));
    const anyOk = Object.values(res).some((r) => r && r.ok);
    $("#wnext").disabled = !(t.state === "done" && anyOk);
  };
  $("#startsmk").onclick = (ev) => guard(async () => { const t = await api("/api/smoke", { method: "POST", json: {} }); pollTask(t.id, draw, 1500); }, ev.target);
  const active = (await api("/api/tasks?kind=smoke"))[0];
  if (active) pollTask(active.id, draw, 1500);
}

// Paso 7 — Listo
async function wStep7() {
  const st = await refreshStatus();
  const ok = Object.entries(st.engines).filter(([, e]) => e.smoke_test && e.smoke_test.ok);
  wizardFrame("¡Todo listo!", "Ya puedes animar tus imágenes. El asistente seguirá disponible como «Gestor de modelos».",
    `<div class="stack"><p>Motores funcionando: ${ok.map(([, e]) => `<span class="pill ok">${esc(e.label)}</span>`).join(" ") || "—"}</p>
     <div class="note">Cómo funciona: <b>1)</b> sube una foto, <b>2)</b> escribe qué debe pasar (p. ej. «la cámara se acerca lentamente mientras ella sonríe»),
     <b>3)</b> pulsa <b>Generar</b>. Usa <b>Borrador</b> para probar ideas rápido y <b>Final</b> para la versión buena.
     En <b>Fotograma a fotograma</b> puedes crear un vídeo que vaya de una imagen inicial a una final.</div>
     <div class="note warn">Antes de desconectar el disco: cierra ASCV2 (Ayuda → Cerrar ASCV2) y <b>expulsa</b> el disco desde el Finder.</div></div>`,
    { next: async () => { await api("/api/wizard", { method: "POST", json: { completed: true } }); S.studio.openSmoke = ok.length ? ok[0][1].smoke_test.job : null; location.hash = "#/estudio"; router(); }, nextLabel: "Ir al estudio →" });
}

// =====================================================================
// ESTUDIO (imagen + texto → vídeo) y FOTOGRAMA A FOTOGRAMA (Fase 2)
// =====================================================================
const PROMPT_CHIPS = [
  ["Acercarse", "la cámara se acerca lentamente"], ["Alejarse", "la cámara se aleja despacio"],
  ["Paneo", "paneo suave a la derecha"], ["Órbita", "la cámara gira alrededor del sujeto"],
  ["Sonrisa", "sonríe y parpadea con naturalidad"], ["Viento", "el viento mueve el pelo y la ropa"],
  ["Agua", "el agua se mueve con olas suaves"], ["Fija", "cámara fija, movimiento sutil del sujeto"],
];
const FLF_CHIPS = [
  ["Giro", "la persona gira poco a poco hasta quedar como en la segunda foto"],
  ["Acercarse", "la cámara se acerca suavemente hasta el encuadre final"],
  ["Paso del tiempo", "la luz cambia lentamente del día al atardecer"],
  ["Transformación", "el objeto se transforma de forma continua y natural"],
  ["Caminar", "camina desde su posición inicial hasta la posición final"],
];
const NEG_SUGGEST = "borroso, deformado, manos deformes, parpadeo, saltos, baja calidad, texto, marca de agua";
const FMT = { data: null };
async function formatsCatalog() { if (!FMT.data) FMT.data = await api("/api/formats"); return FMT.data; }
const fmtNum = (v, d = 1) => Number(v).toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const resLabel = { smoke: "Baja", draft: "Media", final: "Alta", personaje: "Personaje" };
const LTX_MODES = [
  ["", "Destilado (rápido, recomendado)", "8 + 3 pasos fijos. El único modo de LTX-2.3 int4 y el más rápido en 24 GB."],
  ["two-stage", "Dos etapas", "Genera a media resolución y la sube. Algo más de detalle; tarda bastante más."],
  ["one-stage", "Una etapa", "Una sola pasada a la resolución final; permite elegir los pasos."],
  ["two-stages-hq", "Dos etapas HQ", "La máxima calidad de LTX. Muy lento y con más memoria."],
];

function engineKey(ss) { return ss.flf ? (ss.flfEngine || "ltx") : (ss.engine || S.status.config.defaults[ss.preset]); }

// 2.3.1 · Motores de «Fotograma a fotograma»: los que admiten fotograma final («flf»).
const FLF_ENGINE_NOTES = {
  ltx: "Recomendado: con sonido, personajes y hoja de referencia; de 5 a 20 s.",
  wan14b: "Experimental: sin sonido ni personajes, 16 fps y 5 s. Wan2.2 A14B no se entrenó para el fotograma final (la plantilla oficial de ComfyUI lo usa así); el final puede no coincidir del todo.",
  demo: "Solo para probar la app (sin IA).",
};
function flfEngineHtml(ss) {
  const st = S.status; const cur = ss.flfEngine || "ltx";
  const opts = Object.entries(st.engines).map(([k, e]) => {
    const can = (e.capabilities || []).includes("flf");
    const ok = can && e.available && e.enabled !== false;
    const why = !can ? " — no admite fotograma final" : !e.available ? " — no instalado (Gestor de modelos)" : "";
    const star = k === "ltx" ? " ★ recomendado" : k === "wan14b" && !/experimental/i.test(e.label) ? " · experimental" : "";
    return `<option value="${k}" ${cur === k ? "selected" : ""} ${ok ? "" : "disabled"}>${esc(e.label)}${e.model && ok ? " · " + esc(e.model) : ""}${star}${why}</option>`;
  }).join("");
  return `<div><label for="flfengine">Motor de vídeo</label><select id="flfengine">${opts}</select>
    <p class="help">${esc(FLF_ENGINE_NOTES[cur] || "")}</p></div>`;
}

// Bloque «Formato y duración» + opciones avanzadas, común al Estudio y a Fotograma a fotograma.
function settingsHtml(ss, cat) {
  const st = S.status; const ek = engineKey(ss); const e = st.engines[ek];
  if (!e) return `<div class="note warn">Motor no disponible.</div>`;
  const ctr = e.controls; const lim = ss.flf ? ctr.frames_flf : ctr.frames;
  const preset = e.presets[ss.preset] || e.presets.draft;
  const frames = framesFor(ss, e, lim);
  const nvals = (lim.max_frames - lim.min_frames) / lim.step;
  const idx = Math.round((frames - lim.min_frames) / lim.step);
  const aspects = Object.entries(cat.aspects);
  const asp = cat.aspects[ss.aspect || "auto"] || cat.aspects.auto;
  const stepsC = ctr.steps && (!ctr.steps.modes || ctr.steps.modes.includes(ss.mode || preset.mode || "")) ? ctr.steps : null;
  const recSteps = preset.steps; const recGuide = typeof preset.guide_scale === "string" ? parseFloat(preset.guide_scale) : preset.guide_scale;
  const guideC = ctr.guide_scale;
  const exportsSel = new Set(ss.exports || st.config.default_exports || []);
  const resKeys = ["smoke", "draft", "final"].concat(castActive(ss) || ss.resolution === "personaje" ? ["personaje"] : []);
  const resOpts = resKeys.filter((k) => e.presets[k]).map((k) => {
    const p = e.presets[k]; const rec = k === ss.preset;
    const txt = k === "personaje" ? `Personaje · ${p.width}×${p.height} (el de Ingredients)` : `${resLabel[k]} · área de ${p.width}×${p.height}${rec ? " (recomendado para este modo)" : ""}`;
    return `<option value="${k}" data-base="${esc(txt)}" ${(ss.resolution || ss.preset) === k ? "selected" : ""}>${esc(txt)}</option>`;
  }).join("");
  return `
    <h2>4 · Formato y duración</h2>
    <div><label>Proporción del vídeo</label>
      <div class="aspects" role="radiogroup">${aspects.map(([k, a]) => `<button type="button" class="aspect ${ (ss.aspect || "auto") === k ? "on" : ""}" data-aspect="${esc(k)}" title="${esc(a.help)}">
        <span class="ar" style="${a.ratio ? `aspect-ratio:${a.ratio[0]}/${a.ratio[1]}` : ""}"></span><b>${esc(a.label)}</b></button>`).join("")}</div>
      <p class="small muted" style="margin:6px 0 0">${esc(asp.help)}${asp.networks.length ? `<br><b>Encaja en:</b> ${asp.networks.map(esc).join(" · ")}` : ""}</p></div>
    <div><label for="dur">Duración: <b id="durval">${fmtNum(frames / lim.fps)} s</b> <span class="faint">(${frames} fotogramas a ${lim.fps} fps)</span></label>
      <input type="range" id="dur" min="0" max="${nvals}" step="1" value="${idx}">
      <div class="row between small faint"><span>${fmtNum(lim.min_seconds)} s</span><span id="durrec"></span><span>máximo del modelo: ${fmtNum(lim.max_seconds)} s</span></div>
      <p class="small muted" style="margin:4px 0 0">${ss.flf ? (lim.min_frames === lim.max_frames ? `Este motor hace siempre ${fmtNum(lim.max_seconds)} s.` : "Mínimo 5 s para que la transición entre los dos fotogramas sea natural.") : "Desde 3 s."} ${esc(ctr.limits_source || "")}</p>
      ${castActive(ss) && ["ltx", "demo"].includes(ek) && ss.cast.identidad !== "anclas" && ss.cast.voz !== "guardada" && frames > 121 && (S.chars?.models?.ingredients) ? `<div class="note small" style="margin-top:6px"><b>Más de 5 s con la hoja de referencia:</b> se generará en <b>${Math.min(4, Math.ceil((frames - 1) / 120))} tramos de 5 s</b> encadenados, cada uno con la hoja (así no se pierde la identidad), y se unirán (${fmtNum((1 + 120 * Math.min(4, Math.ceil((frames - 1) / 120))) / lim.fps)} s). Tarda unas ${Math.min(4, Math.ceil((frames - 1) / 120))} veces lo de un tramo; en las uniones puede notarse un leve cambio de luz.</div>` : ""}
      <div id="risk"></div></div>
    <div><label>Formatos de salida <span class="faint">(el MP4 original siempre se guarda)</span></label>
      <div class="exports">${cat.exports.map((x) => `<label class="check exp ${x.available ? "" : "off"}"><input type="checkbox" data-export="${esc(x.id)}" ${exportsSel.has(x.id) ? "checked" : ""} ${x.available ? "" : "disabled"}>
        <span><b>${esc(x.label)}</b>${x.recommended ? ' <span class="pill accent">redes sociales</span>' : ""}<br><span class="small muted">${esc(x.networks.join(" · "))}</span>
        ${x.available ? "" : '<br><span class="small faint">No disponible con el ffmpeg de este Mac</span>'}</span></label>`).join("")}</div></div>
    <p class="small" id="summary"></p>
    <details id="adv" ${ss.advOpen ? "open" : ""}><summary>Opciones avanzadas <span class="faint small">— todas tienen un valor recomendado; si no las tocas, se usa ese</span></summary>
      <div class="adv stack">
        <div class="opt"><label>Semilla (el «azar» de la generación)</label>
          <div class="row"><label class="check" style="margin:0"><input type="radio" name="seedmode" value="random" ${seedModeOf(ss) !== "fixed" ? "checked" : ""}> Aleatoria</label>
            <label class="check" style="margin:0"><input type="radio" name="seedmode" value="fixed" ${seedModeOf(ss) === "fixed" ? "checked" : ""}> Fija:</label>
            <input type="number" id="seed" min="0" max="2147483647" style="max-width:160px" value="${esc(ss.seed ?? st.config.fixed_seed ?? 42)}" ${seedModeOf(ss) === "fixed" ? "" : "disabled"}></div>
          <p class="help">Con la misma foto, el mismo texto, los mismos ajustes y la <b>misma semilla</b> sale el mismo vídeo. Aleatoria = cada vídeo distinto. Fíjala cuando un movimiento te guste y quieras repetirlo en calidad Final.</p></div>
        <div class="opt"><label for="res">Resolución</label><select id="res">${resOpts}</select>
          <p class="help">El área en píxeles; el ancho y el alto se calculan para la proporción elegida (y el múltiplo de ${e.res_multiple} que exige el modelo). Más resolución = más detalle, más tiempo y más memoria.</p></div>
        ${stepsC ? `<div class="opt"><label for="steps">Pasos de difusión: <b id="stepsval">${ss.steps ?? recSteps}</b> <span class="faint">(recomendado ${recSteps})</span></label>
          <input type="range" id="steps" min="${stepsC.min}" max="${stepsC.max}" step="${stepsC.step}" value="${ss.steps ?? recSteps}">
          <div class="row between small faint"><span>${stepsC.min} · rápido, menos detalle</span><span>${stepsC.max} · lento, más detalle</span></div>
          <p class="help">Cuántas veces el modelo refina el vídeo partiendo de ruido. Por encima del recomendado la mejora es pequeña y el tiempo crece en proporción; por debajo aparecen manchas y falta de detalle.</p></div>`
        : `<div class="opt"><label>Pasos de difusión</label><p class="help">${ek === "fastwan" ? "FastWan está destilado para dar el vídeo en <b>3 pasos</b> fijos." : ek === "ltx" ? "El modo destilado de LTX usa <b>8 + 3 pasos</b> fijos. Elige «Una etapa» en Modo LTX para poder cambiarlos." : "Este motor fija los pasos."}</p></div>`}
        ${guideC ? `<div class="opt"><label for="guide">Guía del texto (CFG): <b id="guideval">${fmtNum(ss.guide ?? recGuide)}</b> <span class="faint">(recomendado ${fmtNum(recGuide)})</span></label>
          <input type="range" id="guide" min="${guideC.min}" max="${guideC.max}" step="${guideC.step}" value="${ss.guide ?? recGuide}">
          <div class="row between small faint"><span>${guideC.min} · más libre y natural</span><span>${guideC.max} · más literal</span></div>
          <p class="help">Cuánto obedece el modelo a tu texto frente a lo que «cree» natural. Valores altos siguen el texto al pie de la letra pero pueden saturar colores o crear artefactos; bajos dan movimiento más suave pero pueden ignorar parte del texto.</p></div>`
        : `<div class="opt"><label>Guía del texto (CFG)</label><p class="help">${ek === "fastwan" ? "FastWan funciona sin guía (destilado)." : ek === "ltx" ? "LTX gestiona la guía internamente en cada modo." : "Este motor no tiene guía ajustable."}</p></div>`}
        <div class="opt"><label for="fit">Si la foto no tiene la proporción elegida</label>
          <select id="fit"><option value="auto" ${ss.fit === "auto" || !ss.fit ? "selected" : ""}>Automático (recomendado)</option><option value="crop" ${ss.fit === "crop" ? "selected" : ""}>Recortar los bordes</option><option value="pad" ${ss.fit === "pad" ? "selected" : ""}>Rellenar con la propia foto desenfocada</option></select>
          <p class="help">Automático recorta si la diferencia es pequeña (≤ 20 %) y rellena si es grande, para no cortar cabezas ni sujetos.</p></div>
        ${ek === "ltx" ? `<div class="opt"><label for="ltxmode">Modo LTX</label><select id="ltxmode">${LTX_MODES.map(([v, l]) => `<option value="${v}" data-base="${esc(l)}" ${(ss.mode || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select>
          <p class="help" id="ltxhelp">${esc((LTX_MODES.find((m) => m[0] === (ss.mode || "")) || LTX_MODES[0])[2])}</p>
          <label class="check" style="margin-top:6px"><input type="checkbox" id="lowram" ${ss.lowRam !== false ? "checked" : ""}> <span>Ahorro de memoria (recomendado en 24 GB): lee el modelo del disco por partes. Más lento, pero evita quedarse sin memoria.</span></label></div>` : ""}
        <div class="opt"><label for="neg">Texto negativo (lo que NO quieres ver)</label>
          <textarea id="neg" rows="2" placeholder="Vacío = el del modelo">${esc(ss.neg || "")}</textarea>
          <div class="row"><button type="button" class="small ghost" id="negsug">Usar sugerencia</button></div>
          <p class="help">${ek === "ltx" ? "En LTX solo se usa en los modos que no son «Destilado»." : "Si lo dejas vacío, Wan usa su texto negativo oficial (colores saturados, borroso, manos deformes, fondo estático…). Si escribes uno, lo sustituye."}</p></div>
        <button type="button" class="ghost" id="resetadv">↺ Restablecer valores recomendados</button>
      </div></details>`;
}

function framesFor(ss, e, lim) {
  const preset = e.presets[ss.preset] || e.presets.draft;
  const want = ss.sec != null ? Math.ceil(ss.sec * lim.fps - 1e-6) : preset.frames;
  let f = lim.min_frames + Math.ceil(Math.max(want - lim.min_frames, 0) / lim.step) * lim.step;
  return Math.min(Math.max(f, lim.min_frames), lim.max_frames);
}

function wireSettings(ss, rerender) {
  const st = S.status; const ek = engineKey(ss); const e = st.engines[ek]; if (!e) return;
  const lim = ss.flf ? e.controls.frames_flf : e.controls.frames;
  $$("[data-aspect]").forEach((b) => (b.onclick = () => { ss.aspect = b.dataset.aspect; rerender(); }));
  $("#dur").oninput = () => { const f = lim.min_frames + (+$("#dur").value) * lim.step; ss.sec = f / lim.fps; $("#durval").textContent = `${fmtNum(f / lim.fps)} s`; $("#durval").nextElementSibling.textContent = `(${f} fotogramas a ${lim.fps} fps)`; estimate(ss); if (castActive(ss)) drawRecs(ss); };
  $$("[data-export]").forEach((c) => (c.onchange = () => { ss.exports = $$("[data-export]").filter((x) => x.checked).map((x) => x.dataset.export); }));
  $("#adv").ontoggle = () => (ss.advOpen = $("#adv").open);
  $$("[name=seedmode]").forEach((r) => (r.onchange = () => { ss.seedMode = r.value; $("#seed").disabled = r.value !== "fixed"; }));
  $("#seed").oninput = () => (ss.seed = $("#seed").value);
  $("#res").onchange = () => { ss.resolution = $("#res").value === ss.preset ? null : $("#res").value; estimate(ss); if (castActive(ss)) drawRecs(ss); };
  $("#steps")?.addEventListener("input", () => { ss.steps = +$("#steps").value; $("#stepsval").textContent = ss.steps; });
  $("#guide")?.addEventListener("input", () => { ss.guide = +$("#guide").value; $("#guideval").textContent = fmtNum(ss.guide); });
  $("#fit").onchange = () => { ss.fit = $("#fit").value; };
  $("#ltxmode")?.addEventListener("change", () => { ss.mode = $("#ltxmode").value; ss.steps = null; rerender(); });
  if (castActive(ss)) markStars(ss);
  $("#lowram")?.addEventListener("change", () => { ss.lowRam = $("#lowram").checked; });
  $("#neg").oninput = () => (ss.neg = $("#neg").value);
  $("#negsug").onclick = () => { $("#neg").value = NEG_SUGGEST; ss.neg = NEG_SUGGEST; };
  $("#resetadv").onclick = () => { Object.assign(ss, { seedMode: null, resolution: null, steps: null, guide: null, fit: "auto", mode: "", lowRam: true, neg: "" }); rerender(); toast("Valores recomendados restablecidos", "ok"); };
  estimate(ss);
}

// Semilla por defecto: la política global (Ayuda → semilla fija/aleatoria) hasta que el usuario elija.
function seedModeOf(ss) {
  return ss.seedMode || (S.status.config.seed_policy === "fixed" ? "fixed" : "random");
}

function settingsBody(ss) {
  const ek = engineKey(ss); const e = S.status.engines[ek] || {}; const ctr = e.controls || {};
  const lim = ss.flf ? ctr.frames_flf : ctr.frames;
  const body = {
    upload: ss.upload, prompt: ss.prompt || "", preset: ss.preset, engine: ss.flf ? (ss.flfEngine || "ltx") : ss.engine,
    aspect: ss.aspect || "auto", resolution: ss.resolution || null, fit_mode: ss.fit || "auto",
    frames: lim && e.presets ? framesFor(ss, e, lim) : null, exports: ss.exports || S.status.config.default_exports || [],
    // -1 = aleatoria explícita (null dejaría que la política global «semilla fija» la sustituyera)
    seed: seedModeOf(ss) === "fixed" ? ss.seed ?? S.status.config.fixed_seed : -1,
    steps: ss.steps ?? null, guide_scale: ss.guide ?? null, negative_prompt: ss.neg || null,
    mode: ek === "ltx" ? ss.mode || null : null, low_ram: ek === "ltx" ? ss.lowRam !== false : null,
    enhance: !!(ss.enhance ?? S.status.config.prompt_enhance), enhance_lang: enhLang(ss),
  };
  if (ss.flf) Object.assign(body, { workflow: "flf", end_upload: ss.endUpload, end_strength: ek === "ltx" ? ss.endStrength || 1.0 : 1.0 });
  if (castActive(ss)) body.characters = castBody(ss);
  if (ss.saveTo) body.save_to = ss.saveTo;
  if (!ss.flf && ss.audio && ss.audio.on) {
    const a = ss.audio;
    body.audio = a.source === "file" ? { source: "file", file: a.file, name: a.fileName, mode: a.mode, fit: a.fit, volume: a.volume, lang: a.lang || "es" }
      : { source: "voice", voice: a.voice, text: a.text || "", mode: a.mode, fit: a.fit, volume: a.volume };
  }
  if (!ss.flf && ss.subs && ss.subs.on) body.subtitles = { source: ss.subs.source, text: ss.subs.text || "", burn: !!ss.subs.burn, lang: ss.audio && ss.audio.on && ss.audio.source === "file" ? (ss.audio.lang || "es") : null };
  return body;
}

let _estT = null;
function estimate(ss) {
  clearTimeout(_estT);
  _estT = setTimeout(async () => {
    const sum = $("#summary"), risk = $("#risk"); if (!sum) return;
    if (!ss.upload) { sum.innerHTML = '<span class="muted">Sube una imagen para ver el tamaño exacto del vídeo.</span>'; risk.innerHTML = ""; return; }
    try {
      const r = await api("/api/estimate", { method: "POST", json: settingsBody(ss) });
      sum.innerHTML = `<b>Se generará:</b> ${r.width}×${r.height} px · ${r.frames} fotogramas · ${fmtNum(r.duration_s)} s a ${r.fps} fps`;
      const m = r.memory_risk;
      risk.innerHTML = m.level === "ok" ? "" : `<div class="note ${m.level === "high" ? "err" : "warn"} small">${m.level === "high" ? "⚠ " : ""}${esc(m.message)} <span class="faint">(carga estimada ×${fmtNum(m.ratio)} respecto a lo probado)</span></div>`;
    } catch (e) { sum.innerHTML = `<span class="muted">${esc(e.message)}</span>`; }
  }, 250);
}

// Bloque del texto + mejora (Estudio y Fotograma a fotograma)
function promptHtml(ss, chips, n) {
  const en = S.status.enhance || {};
  const backendTxt = { vlm: "mira tu foto · Qwen3-VL", llm: "LLM de texto · Qwen3", plantilla: "plantilla sin IA" }[en.best] || "plantilla";
  return `<h2>${n} · ${ss.flf ? "¿Qué debe pasar entre los dos fotogramas?" : "¿Qué debe pasar?"}</h2>
    <textarea id="prompt" placeholder="${ss.flf ? "Ej.: ella se gira despacio hacia la cámara y sonríe" : "Ej.: la cámara se acerca lentamente mientras ella sonríe"}">${esc(ss.prompt || "")}</textarea>
    <div class="chips">${chips.map(([l, t]) => `<span class="chip" data-chip="${esc(t)}">+ ${esc(l)}</span>`).join("")}</div>
    <div class="row"><label class="check" style="margin:0"><input type="checkbox" id="enh" ${ss.enhance ?? S.status.config.prompt_enhance ? "checked" : ""}>
      <span>Mejorar el texto al generar <span class="pill ${en.best === "plantilla" ? "" : "ok"}">${esc(backendTxt)}</span></span></label>
      <span class="spacer"></span><button class="small" id="preview-enh">✨ Mejorar ahora y revisar</button></div>
    <div class="row small"><span class="muted">Idioma del texto mejorado:</span>
      <div class="seg" role="radiogroup" aria-label="Idioma del texto mejorado"><button type="button" data-elang="en" class="${enhLang(ss) === "en" ? "on" : ""}">Inglés <span class="faint">(recomendado)</span></button><button type="button" data-elang="es" class="${enhLang(ss) === "es" ? "on" : ""}">Español</button></div></div>
    <p class="help">Inglés rinde mejor: los modelos de vídeo se entrenaron con descripciones en inglés. Español es útil para leer y retocar el texto con comodidad (los modelos lo entienden, aunque pueden seguirlo algo peor). Lo que pongas entre comillas como diálogo se queda en su idioma.</p>
    <p class="small muted" id="enhstyle"></p>
    ${en.vlm_installed ? "" : `<div class="note small">Para que la mejora <b>mire tu foto</b> (como los mejoradores oficiales de Wan y LTX), instala el modelo de visión Qwen3-VL-4B (3,1 GB, una vez). <button class="small" id="dl-vlm">Descargar ahora</button></div>`}
    <div id="enhout"></div>`;
}

function enhLang(ss) { return ss.enhLang || S.status.config.enhance_lang || "en"; }

function wirePrompt(ss) {
  const en = S.status.enhance || {};
  $$("[data-elang]").forEach((b) => (b.onclick = () => { ss.enhLang = b.dataset.elang; $$("[data-elang]").forEach((x) => x.classList.toggle("on", x === b)); if (ss.cast && ss.cast.on && $("#castbox")) drawCast(ss); }));
  const updStyle = () => {
    const ek = engineKey(ss);
    const sid = ss.flf ? "flf" : ek === "ltx" ? ((S.status.engines.ltx?.model || "").startsWith("ltx25") ? "ltx25" : "ltx23") : ["fastwan", "wan14b"].includes(ek) ? ek : "wan5b";
    const sk = (en.skills || []).find((x) => x.id === sid);
    $("#enhstyle").innerHTML = sk ? `Skill del motor: <b>${esc(sk.nombre)}</b> — ${esc(sk.resumen)} <button class="small ghost" data-skill="${esc(sid)}">Ver skill</button>` : "";
    $("[data-skill]")?.addEventListener("click", (ev) => guard(() => showSkill(ev.target.dataset.skill), ev.target));
  };
  $("#prompt").oninput = () => { ss.prompt = $("#prompt").value; updStyle(); };
  $("#enh").onchange = () => (ss.enhance = $("#enh").checked);
  $$("[data-chip]").forEach((c) => (c.onclick = () => { const t = $("#prompt"); t.value = (t.value.trim() ? t.value.trim().replace(/[.,;]$/, "") + ", " : "") + c.dataset.chip; ss.prompt = t.value; t.focus(); updStyle(); }));
  $("#dl-vlm")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: ["prompt-vlm"] } }); toast("Descarga del modelo de visión iniciada (Gestor de modelos)", "ok"); ev.target.disabled = true; }, ev.target));
  $("#preview-enh").onclick = (ev) => guard(async () => {
    if (!ss.upload) throw new Error(ss.flf ? "Primero elige los dos fotogramas" : "Primero elige una imagen");
    $("#enhout").innerHTML = '<div class="note small">Mejorando… (la primera vez el modelo tarda en cargar)</div>';
    const est = await api("/api/estimate", { method: "POST", json: settingsBody(ss) }).catch(() => null);
    const r = await api("/api/enhance", { method: "POST", json: { prompt: $("#prompt").value, engine: engineKey(ss), preset: ss.preset, workflow: ss.flf ? "flf" : "i2v", upload: ss.upload, end_upload: ss.flf ? ss.endUpload : null,
      duration_s: est ? est.duration_s : null, external_audio: !!(ss.audio && ss.audio.on) || castActive(ss), lang: enhLang(ss) } });
    const how = { vlm: "mirando la foto", llm: "LLM de texto (sin ver la foto)", plantilla: "plantilla" }[r.info.backend] || r.info.backend;
    $("#enhout").innerHTML = `<div class="note small"><b>Texto mejorado</b> <span class="faint">(${esc(how)} · skill ${esc(r.info.skill_name || r.info.skill || "")}${r.info.duration_s ? ` · ${fmtNum(r.info.duration_s)} s` : ""})</span><br><span id="enhtext">${esc(r.prompt)}</span>
      <div class="row" style="margin-top:8px"><button class="small primary" id="useenh">Usar este texto</button><span class="faint">Lo pondrá en la casilla para que puedas retocarlo; se enviará tal cual.</span></div></div>`;
    $("#useenh").onclick = () => { $("#prompt").value = r.prompt; ss.prompt = r.prompt; $("#enh").checked = false; ss.enhance = false; $("#enhout").innerHTML = ""; toast("Texto mejorado listo para generar", "ok"); };
  }, ev.target);
  updStyle();
}

function wireDrop(dropEl, fileEl, onFile) {
  dropEl.onclick = () => fileEl.click();
  dropEl.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") fileEl.click(); };
  fileEl.onchange = () => onFile(fileEl.files[0]);
  dropEl.ondragover = (e) => { e.preventDefault(); dropEl.classList.add("over"); };
  dropEl.ondragleave = () => dropEl.classList.remove("over");
  dropEl.ondrop = (e) => { e.preventDefault(); dropEl.classList.remove("over"); onFile(e.dataTransfer.files[0]); };
}
async function uploadImage(file) {
  if (!file) return null;
  const fd = new FormData(); fd.append("file", file);
  return api("/api/upload", { method: "POST", form: fd });
}


// ---------- 2.1 · Audio, narración y subtítulos del Estudio ----------
async function voicesData(force = false) { if (!S.voices || force) S.voices = await api("/api/voices"); return S.voices; }

function audioHtml(ss, vd) {
  const a = ss.audio, sb = ss.subs;
  const saved = (vd.voices || []).filter((v) => !v.draft);
  const ttsOk = vd.models["tts-clone"], sttOk = vd.models["stt-whisper"];
  return `<h2>5 · Audio y subtítulos <span class="faint small">(opcional)</span></h2>
    <details class="audiobox" ${a.on || sb.on ? "open" : ""}><summary><b>🔊 Añadir voz, música o subtítulos</b>
      ${a.on ? '<span class="pill ok">audio</span>' : ""}${sb.on ? ' <span class="pill ok">subtítulos</span>' : ""}</summary>
    <div class="stack" style="margin-top:10px">
      <label class="check"><input type="checkbox" id="aon" ${a.on ? "checked" : ""}> <span><b>Añadir audio al vídeo</b> — se monta al terminar la generación, cuando el motor ya ha liberado la memoria.</span></label>
      <div id="abody" ${a.on ? "" : "hidden"} class="stack">
        <div class="seg"><button data-asrc="voice" class="${a.source === "voice" ? "on" : ""}">🗣 Narración con una voz</button><button data-asrc="file" class="${a.source === "file" ? "on" : ""}">🎵 Subir un audio</button></div>
        ${a.source === "voice" ? `
          ${ttsOk ? "" : '<div class="note warn small">Para narrar hace falta el modelo de voz Qwen3-TTS (≈3 GB). Descárgalo en la pestaña <a href="#/voces">Voces</a>.</div>'}
          <div><label for="avoice">Voz</label><select id="avoice">${saved.length ? saved.map((v) => `<option value="${esc(v.id)}" ${a.voice === v.id ? "selected" : ""}>${esc(v.name)} · ${v.lang === "es" ? "español" : "inglés"} · ${esc(v.kind)}</option>`).join("") : '<option value="">— No tienes voces guardadas —</option>'}</select>
            <p class="help">Crea o clona voces en la pestaña <a href="#/voces">Voces</a>: quedan guardadas para todos tus proyectos.</p></div>
          <div><label for="atext">Texto que leerá la voz</label><textarea id="atext" placeholder="Ej.: Bienvenidos a nuestra clínica. Hoy os enseñamos el resultado de un tratamiento facial, paso a paso.">${esc(a.text || "")}</textarea>
            <p class="help" id="atextinfo"></p></div>` : `
          <div class="drop small" id="adrop" tabindex="0" role="button" aria-label="Elegir audio">${a.file ? `<div><b>🎵 ${esc(a.fileName || a.file)}</b><div class="small muted">${fmtNum(a.duration || 0)} s · haz clic para cambiarlo</div><audio controls src="${esc(a.fileUrl)}" style="margin-top:8px;width:100%"></audio></div>` : '<div><b>Arrastra un audio aquí</b><div class="small muted">WAV, MP3, M4A, AAC, FLAC, OGG o AIFF · voz en español o inglés, música…</div></div>'}</div>
          <input type="file" id="afile" accept="audio/*,.m4a,.aiff,.aif,.caf" hidden>
          <div><label>Idioma de la voz del audio</label><div class="seg"><button data-alang="es" class="${(a.lang || "es") === "es" ? "on" : ""}">Español</button><button data-alang="en" class="${a.lang === "en" ? "on" : ""}">Inglés</button></div>
            <p class="help">Solo se usa para transcribir los subtítulos automáticos.</p></div>`}
        <div class="grid pair">
          <div><label>Sonido original del vídeo</label><div class="seg"><button data-amode="replace" class="${a.mode === "replace" ? "on" : ""}">Sustituir</button><button data-amode="mix" class="${a.mode === "mix" ? "on" : ""}">Mezclar</button></div>
            <p class="help">Solo LTX genera sonido. <b>Mezclar</b> lo conserva por debajo y lo baja automáticamente cuando suena tu audio.</p></div>
          <div><label>Si el audio dura más que el vídeo</label><div class="seg"><button data-afit="extend" class="${a.fit === "extend" ? "on" : ""}">Alargar vídeo</button><button data-afit="cut" class="${a.fit === "cut" ? "on" : ""}">Recortar audio</button></div>
            <p class="help"><b>Alargar</b> congela el último fotograma hasta que acaba el audio (máx. +60 s). <b>Recortar</b> lo corta con un fundido suave.</p></div></div>
        <div><label for="avol">Volumen del audio añadido: <b id="avolv">${Math.round((a.volume || 1) * 100)} %</b></label><input type="range" id="avol" min="0.2" max="2" step="0.05" value="${a.volume || 1}">
          <p class="help">Se normaliza antes a −16 LUFS (nivel habitual en redes y móviles); 100 % = ese nivel.</p></div>
      </div>
      <hr style="margin:6px 0">
      <label class="check"><input type="checkbox" id="son" ${sb.on ? "checked" : ""}> <span><b>Añadir subtítulos</b> — siempre se guarda también el fichero <code>.srt</code>.</span></label>
      <div id="sbody" ${sb.on ? "" : "hidden"} class="stack">
        <div class="seg"><button data-ssrc="auto" class="${sb.source === "auto" ? "on" : ""}">Automáticos (del audio)</button><button data-ssrc="text" class="${sb.source === "text" ? "on" : ""}">Escribirlos yo</button></div>
        ${sb.source === "auto" ? `<p class="help">Se transcribe el audio con marcas de tiempo (Whisper large-v3-turbo${sttOk ? ", instalado ✓" : ", <b>no instalado</b>: descárgalo en <a href=\"#/voces\">Voces</a>"}). Si narras con una voz y no tienes Whisper, se reparte el texto de la narración.</p>`
          : `<textarea id="stext" placeholder="Escribe el texto; ASCV2 lo divide en líneas de hasta 42 caracteres y lo reparte a lo largo del audio (o del vídeo si no hay audio).">${esc(sb.text || "")}</textarea>`}
        <label class="check"><input type="checkbox" id="sburn" ${sb.burn ? "checked" : ""}> <span><b>Grabarlos en la imagen</b> (recomendado para Instagram, TikTok, YouTube Shorts: las redes no muestran pistas de subtítulos). Desmarcado: van como pista que se activa en el reproductor.</span></label>
        <div class="subprev">Así se verán los subtítulos</div>
      </div>
    </div></details>`;
}

function wireAudio(ss, rerender) {
  const a = ss.audio, sb = ss.subs;
  $("#aon").onchange = () => { a.on = $("#aon").checked; $("#abody").hidden = !a.on; };
  $("#son").onchange = () => { sb.on = $("#son").checked; $("#sbody").hidden = !sb.on; };
  $$("[data-asrc]").forEach((b) => (b.onclick = () => { a.source = b.dataset.asrc; rerender(); }));
  $$("[data-amode]").forEach((b) => (b.onclick = () => { a.mode = b.dataset.amode; $$("[data-amode]").forEach((x) => x.classList.toggle("on", x === b)); }));
  $$("[data-afit]").forEach((b) => (b.onclick = () => { a.fit = b.dataset.afit; $$("[data-afit]").forEach((x) => x.classList.toggle("on", x === b)); }));
  $$("[data-alang]").forEach((b) => (b.onclick = () => { a.lang = b.dataset.alang; $$("[data-alang]").forEach((x) => x.classList.toggle("on", x === b)); }));
  $$("[data-ssrc]").forEach((b) => (b.onclick = () => { sb.source = b.dataset.ssrc; rerender(); }));
  $("#avol").oninput = () => { a.volume = +$("#avol").value; $("#avolv").textContent = Math.round(a.volume * 100) + " %"; };
  $("#sburn").onchange = () => (sb.burn = $("#sburn").checked);
  $("#stext")?.addEventListener("input", () => (sb.text = $("#stext").value));
  const vsel = $("#avoice");
  if (vsel) { if (!a.voice && vsel.value) a.voice = vsel.value; vsel.onchange = () => (a.voice = vsel.value); }
  const at = $("#atext");
  if (at) {
    const info = () => { const w = at.value.trim().split(/\s+/).filter(Boolean).length; $("#atextinfo").textContent = w ? `${w} palabras ≈ ${fmtNum(w / 2.5, 0)} s de narración (a ≈150 palabras por minuto).` : ""; };
    at.oninput = () => { a.text = at.value; info(); }; info();
  }
  if ($("#adrop")) wireDrop($("#adrop"), $("#afile"), (f) => guard(async () => {
    if (!f) return; const fd = new FormData(); fd.append("file", f);
    const r = await api("/api/upload-audio", { method: "POST", form: fd });
    Object.assign(a, { file: r.audio, fileName: r.name, fileUrl: r.url, duration: r.duration_s }); rerender();
  }));
}

function saveToHtml(ss) {
  const pd = S.status.projects_dirs || {};
  if (!pd.custom) return "";
  const cur = ss.saveTo || pd.location;
  return `<div><label>Guardar este proyecto en</label><div class="seg"><button data-saveto="predeterminada" class="${cur === "predeterminada" ? "on" : ""}">Carpeta predeterminada</button>
    <button data-saveto="propia" class="${cur === "propia" ? "on" : ""}" ${pd.custom_available ? "" : "disabled"}>Mi carpeta</button></div>
    <p class="help mono">${esc(cur === "propia" ? pd.custom : pd.default)}${pd.custom_available ? "" : " · tu carpeta propia no está disponible ahora (¿disco desconectado?)"}</p></div>`;
}

async function renderStudio() {
  const st = S.status; const ss = S.studio;
  const engs = Object.entries(st.engines).filter(([, e]) => e.available && e.enabled !== false);
  const def = st.config.defaults;
  if (!engs.length) {
    view.innerHTML = `<div class="card empty"><div class="big-ico">🎞️</div><h2>No hay motores instalados</h2>
      <p>Instala un paquete de modelos desde el <a href="#/modelos">Gestor de modelos</a>.</p></div>`; return;
  }
  if (ss.aspect == null) ss.aspect = st.config.default_aspect || "auto";
  const [cat, vd] = await Promise.all([formatsCatalog(), voicesData(true).catch(() => ({ voices: [], models: {} }))]);
  const engOpts = `<option value="">Automático (${esc(st.engines[def[ss.preset]]?.label || def[ss.preset])})</option>` +
    engs.map(([k, e]) => `<option value="${k}" ${ss.engine === k ? "selected" : ""}>${esc(e.label)}${e.model ? " · " + esc(e.model) : ""}</option>`).join("");
  view.innerHTML = `<div class="grid two">
    <section class="card stack">
      <h2>1 · Imagen</h2>
      <div class="drop" id="drop" tabindex="0" role="button" aria-label="Elegir imagen">${ss.uploadUrl ? `<img src="${esc(ss.uploadUrl)}" alt="Imagen de entrada">` : '<div><div class="big-ico">🖼️</div><b>Arrastra una foto aquí</b><div class="small muted">o haz clic para elegirla (JPG, PNG, HEIC…)</div></div>'}</div>
      <input type="file" id="file" accept="image/*" hidden>
      ${ss.compose.used ? `<div class="row small"><span class="pill accent">🎭 imagen con personaje (FLUX.2)</span><button class="small ghost" id="restoreimg">↩ Volver a la imagen original</button></div>` : ""}
      <div id="castbox" class="stack"></div>
      <div id="recbox"></div>
      ${promptHtml(ss, PROMPT_CHIPS, 2)}
      <h2>3 · Calidad y motor</h2>
      <div class="row"><div class="seg" role="radiogroup">
        <button data-preset="draft" class="${ss.preset === "draft" ? "on" : ""}">⚡ Borrador</button>
        <button data-preset="final" class="${ss.preset === "final" ? "on" : ""}">🎬 Final</button></div>
        <span class="small muted">${esc(st.presets[ss.preset]?.description || "")}</span></div>
      <div><label for="engine">Motor</label><select id="engine">${engOpts}</select><p class="small muted" id="engineinfo" style="margin:6px 0 0"></p></div>
      ${settingsHtml(ss, cat)}
      ${audioHtml(ss, vd)}
      ${saveToHtml(ss)}
      <div class="row"><button class="big primary" id="go" style="flex:1">🎬 Generar vídeo</button>
        <button class="big" id="enqueue" title="Lo pone en la cola y deja el Estudio libre para preparar el siguiente proyecto">＋ Añadir a la cola</button></div>
      <p class="help">Los vídeos se crean de uno en uno (comparten la memoria del Mac). Entre uno y otro ASCV2 libera la memoria. Sigue la cola en la pestaña <a href="#/cola">Cola</a>${S.status.queue ? ` · <b>${S.status.queue} en espera</b>` : ""}.</p>
    </section>
    <section class="card stack" id="out"></section></div>`;

  wireDrop($("#drop"), $("#file"), (f) => guard(async () => { const r = await uploadImage(f); if (r) { ss.upload = r.upload; ss.uploadUrl = r.url; Object.assign(ss.compose, { result: null, original: null, used: false }); renderStudio(); } }));
  $("#restoreimg")?.addEventListener("click", () => { const o = ss.compose.original; if (o) { ss.upload = o.upload; ss.uploadUrl = o.url; } ss.compose.used = false; renderStudio(); });
  wirePrompt(ss);
  $$("[data-preset]").forEach((b) => (b.onclick = () => { ss.preset = b.dataset.preset; ss.resolution = null; ss.steps = null; ss.guide = null; renderStudio(); }));
  $("#engine").onchange = () => { ss.engine = $("#engine").value; ss.steps = null; ss.guide = null; ss.mode = ""; renderStudio(); };
  $$("#engine option").forEach((o) => (o.dataset.base = o.textContent));
  const e = st.engines[engineKey(ss)];
  if (e) $("#engineinfo").textContent = `${e.label}${e.model ? " · " + e.model : ""} · ${e.fps} fps · hasta ${fmtNum(e.controls.frames.max_seconds)} s` +
    ((e.capabilities || []).includes("audio") ? " · con sonido" : "") + ".";
  wireSettings(ss, renderStudio);
  wireAudio(ss, renderStudio);
  drawCast(ss);
  $$("[data-saveto]").forEach((b) => (b.onclick = () => { ss.saveTo = b.dataset.saveto; renderStudio(); }));
  const check = () => {
    ss.prompt = $("#prompt").value;
    if (!ss.upload) throw new Error("Primero elige una imagen");
    if (!ss.prompt.trim() && !castActive(ss)) throw new Error("Escribe qué debe pasar en el vídeo");
    if (ss.audio.on && ss.audio.source === "voice" && (!ss.audio.voice || !(ss.audio.text || "").trim())) throw new Error("Elige una voz y escribe el texto de la narración (o desmarca «Añadir audio»)");
    if (ss.audio.on && ss.audio.source === "file" && !ss.audio.file) throw new Error("Sube el audio (o desmarca «Añadir audio»)");
    if (ss.subs.on && ss.subs.source === "text" && !(ss.subs.text || "").trim()) throw new Error("Escribe el texto de los subtítulos");
  };
  $("#go").onclick = (ev) => guard(async () => {
    check();
    const t = await api("/api/generate", { method: "POST", json: settingsBody(ss) });
    ss.task = t.id; ss.result = null; drawOut(ss);
  }, ev.target);
  $("#enqueue").onclick = (ev) => guard(async () => {
    check();
    const t = await api("/api/generate", { method: "POST", json: settingsBody(ss) });
    const q = await api("/api/queue");
    const pos = q.waiting.findIndex((x) => x.id === t.id) + 1;
    toast(pos ? `Añadido a la cola (posición ${pos}). Prepara el siguiente proyecto.` : "Añadido: empieza ahora mismo.", "ok");
    // Estudio libre: misma configuración, nueva imagen y nuevo texto
    Object.assign(ss, { upload: null, uploadUrl: null, prompt: "" });
    Object.assign(ss.compose, { result: null, original: null, used: false, task: null });
    if (ss.audio) ss.audio.text = "";
    if (ss.subs) ss.subs.text = "";
    refreshIndicator(); renderStudio();
  }, ev.target);
  drawOut(ss);
}

// ---------- Fase 2: Fotograma a fotograma ----------
async function renderFlf() {
  const st = S.status; const ss = S.flf;
  const ek = ss.flfEngine || "ltx";
  const e = st.engines[ek]; const ready = e && e.available && e.enabled !== false && (e.capabilities || []).includes("flf");
  if (ss.aspect == null) ss.aspect = "auto";
  const cat = await formatsCatalog();
  const drop = (id, url, title, hint) => `<div><label>${title}</label><div class="drop" id="${id}" tabindex="0" role="button" aria-label="${esc(title)}">${url ? `<img src="${esc(url)}" alt="${esc(title)}">` : `<div><div class="big-ico">🖼️</div><b>${hint}</b><div class="small muted">arrastra o haz clic</div></div>`}</div><input type="file" id="${id}-f" accept="image/*" hidden></div>`;
  view.innerHTML = `<div class="grid two">
    <section class="card stack">
      <h1 style="margin-bottom:4px">Fotograma a fotograma</h1>
      <p class="muted" style="margin-top:0">Sube la imagen con la que empieza el vídeo y la imagen con la que termina, describe qué pasa entre medias y ASCV2 crea el vídeo que va de una a otra (LTX-2.5: de 5 a 20 s, con sonido y personajes; Wan2.2 A14B: 5 s, experimental).</p>
      ${ready || ek !== "ltx" ? "" : `<div class="note warn"><b>Necesitas el motor LTX.</b> Es el que sabe ir de un fotograma inicial a uno final. Elige una opción (se descarga una vez y queda en tu disco):
        <div class="row" style="margin-top:8px"><button class="primary" id="dl-ltx23">LTX-2.3 int4 · ≈29 GB · sin cuenta</button>
        <button id="dl-ltx25">LTX-2.5 q8 · ≈75 GB · requiere cuenta de Hugging Face</button></div>
        <p class="small" style="margin:8px 0 0">LTX-2.5 necesita aceptar su licencia en Hugging Face y guardar tu token en el <a href="#/modelos">Gestor de modelos</a>. Cuando termine la descarga, vuelve a esta pestaña.</p></div>`}
      <h2>1 · Los dos fotogramas</h2>
      <div class="grid pair">${drop("d1", ss.uploadUrl, "Fotograma 1 · inicio", "Imagen inicial")}${drop("d2", ss.endUrl, "Fotograma 2 · final", "Imagen final")}</div>
      <div class="row"><button class="small ghost" id="swap" ${ss.upload && ss.endUpload ? "" : "disabled"}>⇄ Intercambiar</button>
        <span class="small muted">Funciona mejor si las dos fotos son de la misma escena o del mismo sujeto. Si tienen distinta proporción, el final se ajusta a la del inicio.</span></div>
      ${promptHtml(ss, FLF_CHIPS, 2)}
      <div id="castbox" class="stack"></div>
      <div id="recbox"></div>
      <h2>3 · Motor, calidad y fidelidad</h2>
      ${flfEngineHtml(ss)}
      ${ek !== "ltx" && castActive(ss) ? `<div class="note warn small">Los personajes necesitan LTX-2.5: con este motor no se usarán. Cambia a LTX o desmarca «Usar personajes».</div>` : ""}
      ${ready || ek === "ltx" ? "" : `<div class="note warn small">Este motor no está instalado: descárgalo en el <a href="#/modelos">Gestor de modelos</a>.</div>`}
      <div class="row"><div class="seg" role="radiogroup">
        <button data-preset="draft" class="${ss.preset === "draft" ? "on" : ""}">⚡ Borrador</button>
        <button data-preset="final" class="${ss.preset === "final" ? "on" : ""}">🎬 Final</button></div></div>
      ${ek !== "ltx" ? "" : `<div><label>¿Cuánto debe parecerse el último fotograma a tu imagen final?</label>
        <div class="seg"><button data-str="1" class="${(ss.endStrength || 1) === 1 ? "on" : ""}">Alta (1,0)</button><button data-str="0.7" class="${ss.endStrength === 0.7 ? "on" : ""}">Media (0,7)</button></div>
        <p class="help">Alta: termina lo más cerca posible de tu imagen final (recomendado). Media: deja al modelo más libertad para que el movimiento sea natural (es el valor que usa Lightricks para inicio/final); el final se parecerá, pero no será idéntico.</p></div>`}
      ${ready ? settingsHtml(ss, cat) : ""}
      <button class="big primary" id="go" ${ready ? "" : "disabled"}>🎬 Crear vídeo entre los dos fotogramas</button>
    </section>
    <section class="card stack" id="out"></section></div>`;
  const set = (isEnd) => (f) => guard(async () => { const r = await uploadImage(f); if (!r) return; if (isEnd) { ss.endUpload = r.upload; ss.endUrl = r.url; } else { ss.upload = r.upload; ss.uploadUrl = r.url; } renderFlf(); });
  wireDrop($("#d1"), $("#d1-f"), set(false));
  wireDrop($("#d2"), $("#d2-f"), set(true));
  $("#swap").onclick = () => { [ss.upload, ss.endUpload] = [ss.endUpload, ss.upload]; [ss.uploadUrl, ss.endUrl] = [ss.endUrl, ss.uploadUrl]; renderFlf(); };
  $("#dl-ltx23")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: ["ltx23-q4"] } }); toast("Descarga de LTX-2.3 iniciada. Puedes seguirla en el Gestor de modelos.", "ok"); ev.target.disabled = true; }, ev.target));
  $("#dl-ltx25")?.addEventListener("click", () => { location.hash = "#/modelos"; toast("Busca «LTX-2.5 MLX q8» y pulsa Descargar (antes guarda tu token).", ""); });
  wirePrompt(ss);
  $$("[data-preset]").forEach((b) => (b.onclick = () => { ss.preset = b.dataset.preset; ss.resolution = null; ss.steps = null; renderFlf(); }));
  $$("[data-str]").forEach((b) => (b.onclick = () => { ss.endStrength = +b.dataset.str; $$("[data-str]").forEach((x) => x.classList.toggle("on", x === b)); }));
  $("#flfengine").onchange = () => { ss.flfEngine = $("#flfengine").value; ss.steps = null; ss.guide = null; ss.mode = ""; ss.sec = null; ss.resolution = null; renderFlf(); };
  if (ready) wireSettings(ss, renderFlf);
  drawCast(ss);
  $("#go").onclick = (ev) => guard(async () => {
    ss.prompt = $("#prompt").value;
    if (!ss.upload || !ss.endUpload) throw new Error("Sube los dos fotogramas: el inicial y el final");
    if (!ss.prompt.trim() && !castActive(ss)) throw new Error("Describe qué pasa entre los dos fotogramas");
    const t = await api("/api/generate", { method: "POST", json: settingsBody(ss) });
    ss.task = t.id; ss.result = null; drawOut(ss);
  }, ev.target);
  drawOut(ss);
}

async function drawOut(ss) {
  const out = $("#out"); if (!out) return;
  if (!ss.task) {
    // Solo las tareas de esta pestaña (Estudio = i2v, Fotograma a fotograma = flf)
    const wf = ss.flf ? "flf" : "i2v";
    const active = (await api("/api/tasks?kind=generate")).find((t) => ["queued", "running"].includes(t.state) && ((t.meta || {}).workflow || "i2v") === wf);
    if (active) ss.task = active.id;
  }
  if (ss.task) {
    pollTask(ss.task, (t) => {
      if (!$("#out")) return;
      if (t.state === "done" && t.result) { ss.result = t.result; ss.task = null; drawResult(ss); return; }
      const p = t.progress || {};
      const pct = p.total ? (100 * p.step) / p.total : 0;
      const el = t.started_at ? (Date.now() / 1000 - t.started_at) : 0;
      const phase = { env: "Preparando entorno", preprocess: "Preparando imagen", enhance: "Mejorando texto", compose: "Colocando personajes", plan: "Planificando la escena", voices: "Voces de los personajes", check: "Comprobando coherencia", generate: "Generando", audio: "Audio y subtítulos", export: "Exportando formatos", release: "Liberando memoria", done: "Terminado" }[p.phase] || "En cola";
      $("#out").innerHTML = `<h2>${t.state === "error" ? "No se pudo generar" : t.state === "cancelled" ? "Cancelado" : "Generando tu vídeo…"}</h2>
        ${t.state === "error" ? `<div class="note err">${esc(t.error)}</div><div class="log">${esc((t.log || []).slice(-15).join("\n"))}</div>` :
        t.state === "cancelled" ? '<p class="muted">Se ha detenido la generación.</p>' :
        `<div class="row between small"><span>${esc(phase)}${p.total ? ` · paso ${p.step}/${p.total}` : ""}</span><span class="muted">${secs(el)}</span></div>
         ${barHtml(pct, !p.total)}<p class="small muted mono">${esc(p.line || p.message || t.message || "")}</p>
         <p class="small muted">Puedes seguir usando el Mac. Mientras genera, ASCV2 lo mantiene despierto. Los modelos grandes pueden tardar de minutos a más de una hora.</p>
         <button class="danger" id="cancel">Cancelar</button>`}
        ${["error", "cancelled"].includes(t.state) ? '<button id="dismiss">Cerrar</button>' : ""}`;
      $("#cancel")?.addEventListener("click", () => api(`/api/tasks/${t.id}/cancel`, { method: "POST" }));
      $("#dismiss")?.addEventListener("click", () => { ss.task = null; drawOut(ss); });
    }, 1000);
    return;
  }
  if (ss.result) return drawResult(ss);
  out.innerHTML = `<div class="empty"><div class="big-ico">🎬</div><h2>Tu vídeo aparecerá aquí</h2>
    <p>${ss.flf ? "Sube los dos fotogramas, describe la transición y pulsa <b>Crear vídeo</b>." : "Sube una imagen, describe el movimiento y pulsa <b>Generar</b>."}</p>
    <p class="small muted">Cada vídeo se guarda en <code>ASCV2/projects/</code> con un JSON de trazabilidad (modelo, semilla, pasos, tiempo y memoria) para poder repetirlo idéntico.</p></div>`;
}

function exportsHtml(job, aspect, exportsDone, cat) {
  const done = new Map((exportsDone || []).map((x) => [x.id, x]));
  const aspects = Object.entries(cat.aspects);
  return `<details class="exportbox"><summary><b>⇪ Exportar para redes sociales u otros formatos</b>${done.size ? ` <span class="pill ok">${done.size} hecho${done.size > 1 ? "s" : ""}</span>` : ""}</summary>
    <div class="stack" style="margin-top:10px">
      ${done.size ? `<div class="row">${[...done.values()].map((x) => `<a class="btn small" href="/files/${esc(job)}/${esc(x.file)}" download>⬇ ${esc(x.id)} · ${x.width}×${x.height}</a>`).join("")}</div>` : ""}
      <div><label>Proporción final</label><select data-exp-aspect>${aspects.map(([k, a]) => `<option value="${esc(k)}" ${(aspect || "auto") === k ? "selected" : ""}>${esc(a.label)}${a.networks.length ? " — " + esc(a.networks.slice(0, 3).join(", ")) : ""}</option>`).join("")}</select>
        <p class="help">Si eliges una proporción distinta a la del vídeo se recorta al centro.</p></div>
      <div class="exports">${cat.exports.map((x) => `<label class="check exp ${x.available ? "" : "off"}"><input type="checkbox" data-exp-id="${esc(x.id)}" ${x.available ? "" : "disabled"}>
        <span><b>${esc(x.label)}</b>${done.has(x.id) ? ' <span class="pill ok">hecho</span>' : ""}<br><span class="small muted">${esc(x.networks.join(" · "))}</span></span></label>`).join("")}</div>
      <div class="row"><button class="primary small" data-exp-go="${esc(job)}">Exportar</button><span class="small muted" data-exp-msg></span></div></div></details>`;
}

function wireExports(root, onDone) {
  $$("[data-exp-go]", root).forEach((b) => (b.onclick = () => guard(async () => {
    const box = b.closest(".exportbox");
    const ids = $$("[data-exp-id]", box).filter((x) => x.checked).map((x) => x.dataset.expId);
    if (!ids.length) throw new Error("Marca al menos un formato");
    const t = await api("/api/export", { method: "POST", json: { job: b.dataset.expGo, formats: ids, aspect: $("[data-exp-aspect]", box).value } });
    const msg = $("[data-exp-msg]", box);
    pollTask(t.id, (x) => {
      msg.textContent = x.state === "error" ? `Error: ${x.error}` : x.message || x.state;
      if (x.state === "done") { toast("Exportación terminada", "ok"); onDone(); }
    }, 1000);
  }, b)));
}

function resultHtml(t, cat, { compact = false } = {}) {
  const job = t.job; const fin = t.final && t.final.file ? t.final : null;
  const v = `/files/${job}/${fin ? fin.file : t.output.file}`;
  const mem = t.memory || {}; const pr = t.params || {};
  const enh = (t.prompt || {}).enhancer || {};
  const enhTxt = { vlm: "mejorado mirando la foto", llm: "mejorado con LLM de texto", plantilla: "mejorado con plantilla" }[enh.backend];
  return `<video class="player" src="${esc(v)}" controls autoplay loop playsinline></video>
    <div class="row"><a class="btn primary" href="${esc(v)}" download>⬇ Descargar MP4</a>
      <a class="btn" href="/files/${esc(job)}/video.json" target="_blank">JSON</a>
      <button data-cont="${esc(job)}">↪ Continuar desde el último fotograma</button>
      <button data-tofl="${esc(job)}" class="ghost">⇢ Usar como fotograma 1</button>
      <button data-regen="${esc(job)}" class="ghost">Regenerar idéntico</button>
      ${S.status.is_mac ? `<button data-reveal="${esc(job)}" class="ghost">Mostrar en Finder</button>` : ""}</div>
    ${fin ? `<div class="note small">🔊 ${fin.audio ? (fin.audio.source === "voice" ? `Narración con la voz <b>${esc(fin.audio.voice_name)}</b> (voz sintética)` : `Audio: <b>${esc(fin.audio.name || fin.audio.file)}</b>`) + ` · ${fin.audio.mode === "mix" ? "mezclado" : "sustituye al original"}${fin.audio.video_extended_s ? ` · vídeo alargado ${fmtNum(fin.audio.video_extended_s)} s` : ""}` : ""}
      ${fin.subtitles ? `${fin.audio ? "<br>" : ""}💬 Subtítulos ${fin.subtitles.burned ? "grabados en la imagen" : "como pista"} · ${fin.subtitles.cues} bloques · <a href="/files/${esc(job)}/${esc(fin.subtitles.file)}" download>⬇ .srt</a> <span class="faint">(${esc(fin.subtitles.method)})</span>` : ""}
      <br><a href="/files/${esc(job)}/${esc(t.output.file)}" target="_blank">Ver el vídeo original del motor</a></div>` : ""}
    ${t.final && t.final.error ? `<div class="note warn small">El vídeo está bien, pero no se pudo añadir el audio o los subtítulos: ${esc(t.final.error)}</div>` : ""}
    ${exportsHtml(job, pr.aspect, t.exports, cat)}
    ${(t.export_errors || []).length ? `<div class="note warn small">No se pudieron crear: ${t.export_errors.map((x) => esc(x.id)).join(", ")}.</div>` : ""}
    ${compact ? "" : `<dl class="kv">
      <dt>Tipo</dt><dd>${t.workflow === "flf" ? `Fotograma a fotograma (fidelidad final ${fmtNum(pr.end_strength ?? 1)})` : "Imagen a vídeo"}</dd>
      <dt>Motor</dt><dd>${esc(t.engine_label)} ${t.model ? `· ${esc(t.model.id)} <span class="faint mono">${esc((t.model.revision_commit || "").slice(0, 10))}</span>` : ""}</dd>
      <dt>Formato</dt><dd>${pr.width}×${pr.height} · ${pr.frames} fotogramas · ${pr.fps} fps · ${fmtNum(t.output.duration_s ?? pr.frames / pr.fps)} s${pr.aspect && pr.aspect !== "auto" ? ` · ${esc(pr.aspect)}` : ""}${t.output.has_audio ? " · con audio" : ""}</dd>
      <dt>Semilla · pasos</dt><dd>${pr.seed} · ${esc(pr.steps ?? "—")}${pr.guide_scale != null ? ` · guía ${esc(pr.guide_scale)}` : ""}</dd>
      <dt>Tiempo</dt><dd>${secs(t.timing.total_s)}${t.timing.per_step_s ? ` · ${t.timing.per_step_s.toFixed(1)} s/paso` : ""}</dd>
      <dt>Memoria</dt><dd>pico ${gb(mem.peak_footprint_bytes || mem.max_rss_bytes)} · presión ${dotHtml(mem.pressure_max || "unknown")} ${pressureTxt[mem.pressure_max] || "—"} · swap +${gb(mem.swap_increase_bytes || 0)}</dd>
      <dt>Texto usado</dt><dd class="small">${esc(t.prompt.used)}${enhTxt ? ` <span class="pill">${esc(enhTxt)}</span>` : ""}</dd>
      ${t.characters ? castResultHtml(t) : ""}
      ${t.comparison_with_original ? `<dt>Comparación</dt><dd>${t.comparison_with_original.identical_bytes ? "Idéntico bit a bit ✓" : t.comparison_with_original.identical_pixels ? "Píxeles idénticos ✓" : `PSNR ${t.comparison_with_original.psnr_db} dB`}</dd>` : ""}
    </dl>${(mem.flags || []).length ? `<div class="note warn">Aviso de memoria: ${esc(mem.flags.join(", "))}. Prueba una resolución menor, menos duración o un modelo q4.</div>` : ""}`}`;
}

function wireResultButtons(root, refresh) {
  $$("[data-cont]", root).forEach((b) => (b.onclick = () => guard(async () => {
    const r = await api("/api/projects/lastframe", { method: "POST", json: { job: b.dataset.cont } });
    Object.assign(S.studio, { upload: r.upload, uploadUrl: r.url, prompt: "", result: null });
    if (location.hash === "#/estudio") router(); else location.hash = "#/estudio";
    toast("Último fotograma cargado como nueva imagen de entrada", "ok");
  }, b)));
  $$("[data-tofl]", root).forEach((b) => (b.onclick = () => guard(async () => {
    const r = await api("/api/projects/lastframe", { method: "POST", json: { job: b.dataset.tofl } });
    Object.assign(S.flf, { upload: r.upload, uploadUrl: r.url, result: null });
    if (location.hash === "#/fotogramas") router(); else location.hash = "#/fotogramas";
    toast("Último fotograma cargado como fotograma 1: elige ahora el final", "ok");
  }, b)));
  $$("[data-regen]", root).forEach((b) => (b.onclick = () => guard(async () => {
    const t = await api("/api/projects/regenerate", { method: "POST", json: { job: b.dataset.regen } });
    S.studio.task = t.id; S.studio.result = null; if (location.hash === "#/estudio") router(); else location.hash = "#/estudio";
  }, b)));
  $$("[data-reveal]", root).forEach((b) => (b.onclick = () => guard(() => api("/api/admin/reveal", { method: "POST", json: { job: b.dataset.reveal } }), b)));
  wireExports(root, refresh);
}

async function drawResult(ss) {
  const t = ss.result; const out = $("#out"); if (!out) return;
  const cat = await formatsCatalog();
  out.innerHTML = `<div class="row between"><h2 style="margin:0">Vídeo listo ✓</h2><button class="small ghost" id="newv">Nuevo</button></div>${resultHtml(t, cat)}`;
  $("#newv").onclick = () => { ss.result = null; drawOut(ss); };
  wireResultButtons(out, async () => {
    const fresh = await fetch(`/files/${t.job}/video.json`, { cache: "no-store" }).then((r) => r.json()).catch(() => null);
    if (fresh) { ss.result = fresh; drawResult(ss); }
  });
}

// =====================================================================
// 2.2 · PERSONAJES (Fotograma a fotograma)
// =====================================================================
async function charsData(force = false) { if (!S.chars || force) S.chars = await api("/api/characters"); return S.chars; }
const lvlPill = { ok: "ok", warn: "warn", err: "err" };
function castActive(ss) { return !!(ss && ss.cast && ss.cast.on && ss.cast.items.length); }
function castBody(ss) {
  const c = ss.cast; const ids = new Set(c.items.map((x) => x.id));
  return { cast: c.items.map((x) => ({ id: x.id, entrada: ss.flf ? x.entrada || "ambos" : "ambos", accion: x.accion || "" })),
    dialogo: c.dialogo.filter((d) => ids.has(d.id) && (d.texto || "").trim()), interaccion: c.interaccion || "",
    voz: c.voz, identidad: c.identidad, integrar: !!c.integrar && !(ss.compose && ss.compose.used), comprobar: !!c.comprobar,
    topologia: c.topologia || "single", vestuario: c.vestuario !== false, lang: enhLang(ss),
    muestreador: c.muestreador || "cfgpp", reintentar: c.reintentar !== false,
    inicio: ss.flf ? "imagen" : c.inicio || "referencia", fuerza: c.fuerza ?? 1.3, vigilar: !!c.vigilar };
}
function charThumb(ch, size = 56) {
  const r = (ch.refs || []).find((x) => x.view === "frontal") || (ch.refs || [])[0];
  return r ? `<img src="${esc(r.url)}" alt="" style="width:${size}px;height:${size}px;object-fit:cover;border-radius:10px">`
    : `<div style="width:${size}px;height:${size}px;border-radius:10px;display:grid;place-items:center;background:var(--bg-2);border:1px dashed var(--border-2)">🎭</div>`;
}

async function drawCast(ss) {
  const box = $("#castbox"); if (!box) return;
  const c = ss.cast;
  let cd;
  try { cd = await charsData(); } catch (e) { box.innerHTML = `<div class="note err small">${esc(e.message)}</div>`; return; }
  const all = cd.characters; const byId = Object.fromEntries(all.map((x) => [x.id, x]));
  c.items = c.items.filter((x) => byId[x.id]);
  const inScene = (id) => c.items.some((x) => x.id === id);
  const m = cd.models; const ltx25 = (S.status.engines.ltx?.model || "").startsWith("ltx25");
  const lib = all.map((ch) => `<div class="slot" style="display:flex;gap:10px;align-items:center">
      ${charThumb(ch)}<div style="flex:1;min-width:0"><b>${esc(ch.name)}</b>${ch.rol ? ` <span class="faint">· ${esc(ch.rol)}</span>` : ""}
        <div><span class="pill ${lvlPill[ch.advice.level]}" title="${esc(ch.advice.summary)}">${ch.advice.have}/${ch.advice.recommended} imágenes</span>${ch.voice_id ? ' <span class="pill">🗣 voz</span>' : ""}</div>
        <div class="row" style="margin-top:6px;gap:6px"><label class="check small" style="margin:0"><input type="checkbox" data-incast="${esc(ch.id)}" ${inScene(ch.id) ? "checked" : ""}> ${ss.flf ? "En la escena" : "Usar"}</label>
          <button class="small ghost" data-editch="${esc(ch.id)}">Editar</button></div></div></div>`).join("");
  const items = c.items.map((it) => { const ch = byId[it.id]; return `<div class="row" style="align-items:flex-start">
      <div style="width:150px" class="row">${charThumb(ch, 36)}<b>${esc(ch.name)}</b></div>
      ${!ss.flf ? "" : `<div><label class="small">¿Cuándo aparece?</label><select data-entrada="${esc(it.id)}">${Object.entries(cd.entradas).map(([k, v]) => `<option value="${k}" ${it.entrada === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`}
      <div style="flex:1;min-width:200px"><label class="small">${ss.flf ? "Qué hace (opcional)" : "Dónde está y qué hace (opcional)"}</label><input data-accion="${esc(it.id)}" value="${esc(it.accion || "")}" placeholder="${ss.flf ? (enhLang(ss) === "es" ? "Ej.: se acerca a Luis y le da la mano" : "Ej.: walks up to Luis and shakes his hand") : (enhLang(ss) === "es" ? "Ej.: sentada en el sofá de la izquierda, mira a cámara y sonríe" : "Ej.: sitting on the left sofa, looks at the camera and smiles")}"></div></div>`; }).join("");
  const opts = (sel) => c.items.map((it) => `<option value="${esc(it.id)}" ${sel === it.id ? "selected" : ""}>${esc(byId[it.id].name)}</option>`).join("");
  const dlg = c.dialogo.map((d, i) => `<div class="row"><select data-dlgid="${i}" style="max-width:170px">${opts(d.id)}</select>
      <input data-dlgtxt="${i}" value="${esc(d.texto || "")}" placeholder="Lo que dice (≈2,5 palabras por segundo)" style="flex:1;min-width:220px" maxlength="300">
      <button class="small ghost" data-dlgdel="${i}" aria-label="Quitar frase">✕</button></div>`).join("");
  const seg = (name, obj, cur, disabled = {}) => `<div class="seg" role="radiogroup">${Object.entries(obj).map(([k, v]) => `<button type="button" data-${name}="${k}" class="${cur === k ? "on" : ""}" ${disabled[k] ? "disabled" : ""}>${esc(v)}</button>`).join("")}</div>`;
  const sheetOk = !!(m.ingredients && ltx25);
  box.innerHTML = ss.flf ? `<h2>🎭 Personajes <span class="faint small">(opcional)</span></h2>
    ${cd.folder_error ? `<div class="note err small">${esc(cd.folder_error)}</div>` : ""}
    <label class="check"><input type="checkbox" id="cast-on" ${c.on ? "checked" : ""}> <span>Añadir personajes con nombre que aparecen en el vídeo, se mueven, interactúan e incluso hablan con la boca sincronizada</span></label>` : `<h2>🎭 Personaje en la imagen <span class="faint small">(opcional)</span></h2>
    ${cd.folder_error ? `<div class="note err small">${esc(cd.folder_error)}</div>` : ""}
    <label class="check"><input type="checkbox" id="cast-on" ${c.on ? "checked" : ""}> <span>Añadir uno de mis avatares a esta imagen y que sea él durante todo el vídeo (misma cara, pelo y ropa)</span></label>`;
  box.innerHTML += `
    ${c.on ? "" : `<div class="row"><button id="newch0">＋ Crear avatar ahora</button><a href="#/avatares" class="small">Ver todos los avatares (${all.length})</a>
      <span class="small faint">Se guardan en tu carpeta de avatares y sirven para todos los proyectos.</span></div>`}
    ${!c.on ? "" : `
    <p class="small muted" style="margin:0">Crea un personaje una vez (nombre, aspecto y unas fotos de referencia) y queda guardado para otros vídeos. Marca <b>${ss.flf ? "En la escena" : "Usar"}</b> los que quieras (hasta ${cd.catalog.max_cast}). Las relaciones se guardan <b>por nombre</b> y deciden cómo interactúan.</p>
    <div class="slots">${lib}<button class="slot" id="newch" style="min-height:90px;cursor:pointer">＋ Crear avatar</button></div>
    <p class="small faint" style="margin:0">Carpeta de avatares: <code>${esc(cd.folder.current)}</code> · <a href="#/avatares">gestionar en la pestaña Avatares</a></p>
    ${c.items.length ? `<div class="stack"><h3 style="margin:8px 0 0">En la escena</h3>${items}
      <h3 style="margin:8px 0 0">Diálogo <span class="faint small">(en orden de turno)</span></h3>${dlg || '<p class="small faint" style="margin:0">Sin frases: los personajes solo actúan.</p>'}
      <div class="row"><button class="small" id="dlgadd">＋ Añadir frase</button></div>
      <div><label>¿Cómo interactúan? <span class="faint">(opcional, puedes usar los nombres)</span></label>
        <textarea id="castint" rows="2" placeholder="${enhLang(ss) === "es" ? "Ej.: Luis entra, saluda a Ana y ella le enseña el resultado en el espejo" : "Ej.: Luis comes in, greets Ana and she shows him the result in the mirror"}">${esc(c.interaccion || "")}</textarea>
        <p class="help">Escribe las acciones y la interacción en el idioma del texto (${enhLang(ss) === "es" ? "español" : "inglés"}, lo eliges en «Mejorar el texto»): se copian tal cual dentro del texto del modelo. Si no escribes nada, ASCV2 decide la interacción por las relaciones de cada personaje (amigos, pareja, profesional y cliente…) y por su papel (quien presenta o atiende lleva la conversación).</p></div>
      <div><label>Voz</label>${seg("voz", cd.voice_modes, c.voz)}
        <p class="help">${c.voz === "guardada" ? "Cada frase se dice con la voz asignada en la ficha del personaje (pestaña Voces). El vídeo se genera guiado por ese audio, así la boca se mueve sincronizada. Con varios personajes, el modelo no garantiza que mueva solo la boca correcta: funciona mejor con quien habla de cara a cámara." : c.voz === "ltx" ? "LTX genera la voz y la boca a la vez a partir de la frase entre comillas (sincronía nativa). Suena mejor en inglés; para una voz fiel en español usa «Voces guardadas»." : "Sin audio de diálogo: solo gestos."}</p></div>
      <div><label>Coherencia de los personajes</label>${seg("ident", cd.identity_modes, c.identidad, { ingredients: !sheetOk })}
        ${sheetOk && c.identidad !== "anclas" && c.voz !== "guardada" ? `<label class="small" style="margin-top:8px">Refinado con la hoja</label>${seg("topo", cd.topologies || {}, c.topologia || "single")}
        <p class="help">${(c.topologia || "single") === "single" ? "Una pasada a resolución completa con la hoja en todos los pasos: la topología del flujo oficial de Lightricks para Ingredients. Tarda en torno al doble." : c.topologia === "stage2" ? "Dos etapas, y el refinado final también consulta la hoja (como el código de referencia de Lightricks). Algo más de memoria." : "Dos etapas; el refinado final no ve la hoja. Lo más rápido, pero la cara puede cambiar en el último paso y es más fácil que la hoja aparezca dentro del vídeo."}</p>
        ${(c.topologia || "single") === "single" ? `<label class="small" style="margin-top:8px">Muestreador</label>${seg("samp", cd.samplers || {}, c.muestreador || "cfgpp")}
        <p class="help">${(c.muestreador || "cfgpp") === "cfgpp" ? "El del flujo oficial: aplica en cada paso un texto negativo («reference sheet, collage, split screen…») que ayuda a que la hoja no aparezca dentro del vídeo. Hace dos pasadas por paso (≈2× tiempo)." : "Más rápido, sin texto negativo: es más fácil que la hoja se vea en el vídeo."}</p>` : ""}
        <label class="check" style="margin-top:6px"><input type="checkbox" id="castretry" ${c.reintentar !== false ? "checked" : ""}> <span>Si la hoja aparece dentro del vídeo${c.vigilar ? " o la cara se aleja del personaje" : ""}, repetir una vez con otra semilla <span class="faint">(se queda el mejor intento)</span></span></label>
        ${ss.flf ? "" : `<label class="small" style="margin-top:8px">Cómo empieza el vídeo</label>${seg("inicio", cd.starts || {}, c.inicio || "referencia")}
        <p class="help">${(c.inicio || "referencia") === "referencia" ? "Tu imagen entra en la hoja como <b>escenario</b> y nada fija el primer fotograma: es como se entrenó Ingredients y como lo usa el flujo oficial de Lightricks, y la cara se mantiene mejor. El vídeo ocurre en ese lugar, pero el primer fotograma no es idéntico a tu foto. Mejor una foto del lugar sin personas." : "El vídeo empieza exactamente en tu imagen. Ingredients se entrenó sin fijar el primer fotograma: si la cara de tu imagen no coincide con la de la hoja, el modelo las mezcla y la persona puede cambiar."}</p>`}
        <label class="small" style="margin-top:8px" for="castforce">Fuerza de la hoja (IC-LoRA): <b id="castforcev">${fmtNum(c.fuerza ?? 1.3)}</b></label>
        <input type="range" id="castforce" min="${(cd.strength || {}).min ?? 0.8}" max="${(cd.strength || {}).max ?? 1.6}" step="0.1" value="${c.fuerza ?? 1.3}">
        <p class="help">1,3 es la del flujo oficial de Lightricks; la ficha sugiere empezar en 1,0. Más fuerza pega más cara, pelo y ropa a la hoja; si la hoja aparece en el vídeo o los colores se saturan, baja a 1,1–1,2.</p>
        <label class="check" style="margin-top:6px"><input type="checkbox" id="castwatch" ${c.vigilar && m.faceid ? "checked" : ""} ${m.faceid ? "" : "disabled"}> <span>Vigilar la cara en cada tramo <span class="faint">(SFace mide si sigue siendo la misma persona; repite el tramo que se aleja y hace el relevo entre tramos en el fotograma más parecido)</span>${m.faceid ? "" : ' · <button class="small" id="dlface">Descargar Identidad facial · 39 MB</button>'}</span></label>` : ""}
        <p class="help">${m.ingredients && ltx25 ? "Hoja de referencia: une las fotos de todos los personajes en una lámina y el modelo la consulta durante todo el vídeo (IC-LoRA «Ingredients» de Lightricks). Es lo que mejor mantiene cara, pelo y ropa." : `Para la hoja de referencia instala LTX-2.5 q8 y la IC-LoRA «Ingredients» (1,3 GB) en el <a href="#/modelos">Gestor de modelos</a>. Sin ella, la identidad se mantiene con los dos fotogramas y la descripción del aspecto (mejor si los personajes ya están en los fotogramas).`}</p></div>
      ${ss.flf ? `<label class="check"><input type="checkbox" id="castcomp" ${c.integrar ? "checked" : ""} ${m.flux ? "" : "disabled"}> <span>Colocar a los personajes en los fotogramas con FLUX.2 <span class="faint">(si tus fotos no los incluyen; se compone a ≈1 megapíxel con 3 vistas de cada uno)</span>${m.flux ? "" : ' · <button class="small" id="dlflux">Descargar FLUX.2 [klein] 4B · 16 GB</button>'}</span></label>
      ${c.integrar ? `<label class="check" style="margin-left:26px"><input type="checkbox" id="castvest" ${c.vestuario !== false ? "checked" : ""}> <span>Vestuario fijo: el fotograma final se compone mirando también el inicial, para que no cambien la ropa ni el peinado</span></label>` : ""}`
      : `<div class="compose stack" id="composebox"></div>`}
      <label class="check"><input type="checkbox" id="castchk" ${c.comprobar ? "checked" : ""} ${m.dino ? "" : "disabled"}> <span>Comprobar la coherencia al terminar <span class="faint">(parecido con las referencias a lo largo del vídeo${m.dino ? "" : "; necesita DINOv2"})</span>${m.dino ? "" : ' · <button class="small" id="dldino">Descargar DINOv2-small · 0,1 GB</button>'}</span></label>
      <div class="row"><button id="planbtn">🗺 Ver el plan de la escena</button><span class="small faint">Tramos, tiempos y cómo interactúan, sin generar.</span></div>
      <div id="planout"></div></div>` : '<p class="small faint">Marca al menos un personaje «En la escena».</p>'}`}`;
  $("#cast-on").onchange = () => { c.on = $("#cast-on").checked; ss.flf ? drawCast(ss) : renderStudio(); };
  $("#newch0")?.addEventListener("click", () => newCharacter(ss, true));
  if (castActive(ss)) drawRecs(ss); else { const rb = $("#recbox"); if (rb) rb.innerHTML = ""; }
  if (!c.on) return;
  $("#newch").onclick = () => newCharacter(ss, true);
  $$("[data-editch]").forEach((b) => (b.onclick = () => openCharEditor(b.dataset.editch, ss)));
  $$("[data-incast]").forEach((b) => (b.onchange = () => {
    const id = b.dataset.incast;
    if (b.checked) { if (c.items.length >= cd.catalog.max_cast) { b.checked = false; return toast(`Como máximo ${cd.catalog.max_cast} personajes por vídeo`, "err"); } c.items.push({ id, entrada: "ambos", accion: "" }); }
    else { c.items = c.items.filter((x) => x.id !== id); c.dialogo = c.dialogo.filter((d) => d.id !== id); }
    ss.flf ? drawCast(ss) : renderStudio();
  }));
  $$("[data-entrada]").forEach((el) => (el.onchange = () => { c.items.find((x) => x.id === el.dataset.entrada).entrada = el.value; }));
  $$("[data-accion]").forEach((el) => (el.oninput = () => { c.items.find((x) => x.id === el.dataset.accion).accion = el.value; }));
  $$("[data-dlgid]").forEach((el) => (el.onchange = () => { c.dialogo[+el.dataset.dlgid].id = el.value; }));
  $$("[data-dlgtxt]").forEach((el) => (el.oninput = () => { c.dialogo[+el.dataset.dlgtxt].texto = el.value; }));
  $$("[data-dlgdel]").forEach((el) => (el.onclick = () => { c.dialogo.splice(+el.dataset.dlgdel, 1); drawCast(ss); }));
  $("#dlgadd")?.addEventListener("click", () => {
    const last = c.dialogo[c.dialogo.length - 1]; const ids = c.items.map((x) => x.id);
    const next = last ? ids[(ids.indexOf(last.id) + 1) % ids.length] : ids[0];  // alterna turnos
    c.dialogo.push({ id: next, texto: "" }); drawCast(ss);
  });
  $("#castint")?.addEventListener("input", (e) => (c.interaccion = e.target.value));
  $$("[data-voz]").forEach((b) => (b.onclick = () => { c.voz = b.dataset.voz; drawCast(ss); }));
  $$("[data-ident]").forEach((b) => (b.onclick = () => { c.identidad = b.dataset.ident; drawCast(ss); }));
  $("#castcomp")?.addEventListener("change", (e) => { c.integrar = e.target.checked; drawCast(ss); });
  $("#castvest")?.addEventListener("change", (e) => { c.vestuario = e.target.checked; drawRecs(ss); });
  $$("[data-topo]").forEach((b) => (b.onclick = () => { c.topologia = b.dataset.topo; drawCast(ss); }));
  $$("[data-samp]").forEach((b) => (b.onclick = () => { c.muestreador = b.dataset.samp; drawCast(ss); }));
  $("#castretry")?.addEventListener("change", (e) => { c.reintentar = e.target.checked; drawRecs(ss); });
  $$("[data-inicio]").forEach((b) => (b.onclick = () => { c.inicio = b.dataset.inicio; renderStudio(); }));
  $("#castforce")?.addEventListener("input", (e) => { c.fuerza = +e.target.value; $("#castforcev").textContent = fmtNum(c.fuerza); });
  $("#castforce")?.addEventListener("change", () => drawRecs(ss));
  $("#castwatch")?.addEventListener("change", (e) => { c.vigilar = e.target.checked; drawCast(ss); });
  $("#dlface")?.addEventListener("click", (ev) => guard(async () => {
    ev.preventDefault(); await api("/api/models/download", { method: "POST", json: { ids: ["face-sface"] } });
    toast("Descarga de «Identidad facial» iniciada (Gestor de modelos, 39 MB)", "ok"); ev.target.disabled = true;
    const wait = async () => {
      if (!$("#castbox")) return;
      const cd = await charsData(true).catch(() => null);
      if (cd && cd.models.faceid) { toast("Identidad facial instalada", "ok"); c.vigilar = true; return drawCast(ss); }
      pollers.set("faceid", setTimeout(wait, 4000));
    };
    wait();
  }, ev.target));
  if (!ss.flf) drawCompose(ss, m);
  $("#castchk")?.addEventListener("change", (e) => { c.comprobar = e.target.checked; drawRecs(ss); });
  $("#dldino")?.addEventListener("click", (ev) => guard(async () => {
    ev.preventDefault(); await api("/api/models/download", { method: "POST", json: { ids: ["eval-dinov2"] } });
    toast("Descarga de DINOv2 iniciada (Gestor de modelos). Al terminar podrás marcar la casilla.", "ok"); ev.target.disabled = true;
    const wait = async () => {  // al terminar la descarga, se activa la casilla sin recargar
      if (!$("#castbox")) return;
      const cd = await charsData(true).catch(() => null);
      if (cd && cd.models.dino) { toast("DINOv2 instalado", "ok"); return drawCast(ss); }
      pollers.set("dino", setTimeout(wait, 4000));
    };
    wait();
  }, ev.target));
  $("#dlflux")?.addEventListener("click", (ev) => guard(async () => { ev.preventDefault(); await api("/api/models/download", { method: "POST", json: { ids: ["flux2-klein-4b"] } }); toast("Descarga de FLUX.2 iniciada (Gestor de modelos)", "ok"); ev.target.disabled = true; }, ev.target));
  $("#planbtn")?.addEventListener("click", (ev) => guard(async () => {
    if (!ss.upload || (ss.flf && !ss.endUpload)) throw new Error(ss.flf ? "Sube primero los dos fotogramas" : "Sube primero la imagen");
    ss.prompt = $("#prompt").value;
    const r = await api("/api/characters/plan", { method: "POST", json: { ...settingsBody(ss), workflow: ss.flf ? "flf" : "i2v", characters: castBody(ss) } });
    drawPlan(ss, r);
  }, ev.target));
}

// ---------- 2.3 · Estudio: añadir el personaje a la imagen (FLUX.2, vista previa) ----------
function drawCompose(ss, models) {
  const box = $("#composebox"); if (!box) return;
  const c = ss.cast; const cp = ss.compose; const r = cp.result;
  const running = cp.task && !r;
  const sim = r && r.similarity ? Object.entries(r.similarity).map(([n, v]) => `<span class="pill ${v >= 0.6 ? "ok" : v >= 0.45 ? "warn" : "err"}" title="Parecido DINOv2 con sus fotos de referencia (coseno, 1 = idéntico). Compara versiones: la más alta suele ser la más fiel.">${esc(n)}: parecido ${fmtNum(v, 2)}</span>`).join(" ") : "";
  const fromSheet = (c.inicio || "referencia") === "referencia" && c.identidad !== "anclas" && c.voz !== "guardada" && models.ingredients;
  box.innerHTML = `<h3 style="margin:8px 0 0">Colocar en la imagen ${fromSheet ? '<span class="faint small">(opcional: con «Desde la hoja» no hace falta)</span>' : '<span class="rec" title="Recomendado para un personaje fiel">★ Recomendado</span>'}</h3>
    ${fromSheet ? '<p class="help" style="margin:0">Con «Cómo empieza el vídeo: desde la hoja» el personaje sale de la hoja y tu imagen es el escenario: no hace falta añadirlo a la imagen. Úsalo solo si eliges «Exactamente tu imagen».</p>' : ""}
    <p class="help" style="margin:0">FLUX.2 [klein] coloca al personaje en tu imagen a ≈1 megapíxel usando 3 vistas suyas (frontal, cuerpo entero y tres cuartos) y conserva el resto de la escena. Revisa la cara <b>antes</b> de crear el vídeo: si no es él, pide otra versión.</p>
    ${models.flux ? "" : `<div class="note warn small">Hace falta FLUX.2 [klein] 4B (16 GB, sin cuenta). <button class="small" id="dlflux2">Descargar</button></div>`}
    <div class="row"><button class="primary" id="compgo" ${models.flux && ss.upload && c.items.length && !running ? "" : "disabled"}>✨ ${r ? "Otra versión" : "Añadir a la imagen (vista previa)"}</button>
      ${running ? `<span class="small muted" id="compmsg">Componiendo…</span>` : !ss.upload ? '<span class="small faint">Sube primero la imagen (paso 1).</span>' : ""}</div>
    ${running ? `<div id="compbar">${barHtml(0, true)}</div>` : ""}
    ${r ? `<div class="grid pair"><figure style="margin:0"><img src="${esc((cp.original || {}).url || ss.uploadUrl)}" alt="Original" style="width:100%;border-radius:10px"><figcaption class="small faint">Original</figcaption></figure>
      <figure style="margin:0"><a href="${esc(r.url)}" target="_blank"><img src="${esc(r.url)}" alt="Con el personaje" style="width:100%;border-radius:10px"></a><figcaption class="small faint">Con ${esc(Object.keys(r.refs || {}).join(", "))} · ${r.width}×${r.height} · semilla ${r.seed}</figcaption></figure></div>
      ${sim ? `<div class="row small">${sim}</div>` : models.dino ? "" : '<p class="small faint" style="margin:0">Con DINOv2 instalado verías aquí cuánto se parece a sus fotos.</p>'}
      <div class="row">${cp.used && ss.upload === r.upload ? '<span class="pill ok">✓ Es la imagen del vídeo</span>' : `<button class="primary" id="compuse">✓ Usar esta imagen para el vídeo</button>`}
        <span class="small faint">Si la cara no se parece, pulsa «Otra versión» (cambia la semilla) o añade vistas al avatar.</span></div>` : ""}
    ${!r && !cp.used ? `<label class="check small"><input type="checkbox" id="castcomp2" ${c.integrar ? "checked" : ""} ${models.flux ? "" : "disabled"}> <span>O colocarlo automáticamente al generar, sin vista previa</span></label>` : ""}`;
  $("#dlflux2")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: ["flux2-klein-4b"] } }); toast("Descarga de FLUX.2 iniciada (Gestor de modelos)", "ok"); ev.target.disabled = true; }, ev.target));
  $("#castcomp2")?.addEventListener("change", (e) => { c.integrar = e.target.checked; drawRecs(ss); });
  $("#compgo")?.addEventListener("click", (ev) => guard(async () => {
    const src = cp.original || { upload: ss.upload, url: ss.uploadUrl };
    const t = await api("/api/characters/compose", { method: "POST", json: {
      upload: src.upload, cast: c.items.map((x) => ({ id: x.id, accion: x.accion || "" })), engine: ss.engine || "ltx",
      preset: ss.preset, aspect: ss.aspect || "auto", resolution: ss.resolution || null, fit_mode: ss.fit || "auto" } });
    cp.original = src; cp.task = t.id; cp.result = null; drawCompose(ss, models);
    pollTask(t.id, (tk) => {
      const msg = $("#compmsg"); if (msg && tk.message) msg.textContent = tk.message;
      if (tk.state === "done") { cp.result = tk.result; cp.task = null; drawCompose(ss, models); drawRecs(ss); }
      else if (["error", "cancelled"].includes(tk.state)) { cp.task = null; toast(tk.error || "No se pudo componer", "err"); drawCompose(ss, models); }
    }, 1500);
  }, ev.target));
  $("#compuse")?.addEventListener("click", () => {
    if (!cp.original) cp.original = { upload: ss.upload, url: ss.uploadUrl };
    ss.upload = r.upload; ss.uploadUrl = r.url; cp.used = true; c.integrar = false;
    toast("Imagen con el personaje lista: ya puedes crear el vídeo", "ok"); renderStudio();
  });
}

// ---------- 2.3 · Opciones recomendadas para un personaje fiel ----------
const REC_ICON = { ok: ["✓", "ok"], todo: ["★", "accent"], warn: ["⚠", "warn"], unavailable: ["⬇", ""] };
let _recT = null;
function drawRecs(ss) {
  clearTimeout(_recT);
  _recT = setTimeout(async () => {
    const box = $("#recbox"); if (!box) return;
    if (!castActive(ss)) { box.innerHTML = ""; return; }
    if (!ss.upload) { box.innerHTML = `<div class="note small">★ Sube la imagen para ver las opciones recomendadas para tu personaje.</div>`; return; }
    let r;
    try { r = await api("/api/characters/recommend", { method: "POST", json: { ...settingsBody(ss), workflow: ss.flf ? "flf" : "i2v", characters: castBody(ss), composed: !!(ss.compose && ss.compose.used) } }); }
    catch (e) { box.innerHTML = `<div class="note warn small">${esc(e.message)}</div>`; return; }
    ss.rec = r;
    const src = (it) => it.sources.map((k) => r.sources[k] ? `<a href="${esc(r.sources[k].url)}" target="_blank" title="${esc(r.sources[k].label)}">${esc(k)}</a>` : "").join(" · ");
    const act = (it) => !it.action ? "" : it.action === "modelos" ? '<a href="#/modelos" class="small">Gestor de modelos</a>'
      : it.action === "flux" ? '<button class="small" data-recdl="flux2-klein-4b">Descargar FLUX.2</button>' : it.action === "dino" ? '<button class="small" data-recdl="eval-dinov2">Descargar DINOv2</button>'
      : it.action === "componer" ? '<button class="small" data-recgo="compose">Ir a «Añadir a la imagen»</button>'
      : it.action === "faceid" ? '<button class="small" data-recdl="face-sface">Descargar Identidad facial (39 MB)</button>'
      : it.action.startsWith("kit:") ? `<button class="small" data-reckit="${esc(it.action.slice(4))}">✨ Completar kit</button>`
      : it.action.startsWith("caras:") ? `<button class="small" data-recfaces="${esc(it.action.slice(6))}">Analizar caras</button>`
      : it.action.startsWith("editar:") ? `<button class="small" data-recedit="${esc(it.action.slice(7))}">Editar avatar</button>` : "";
    const hasPatch = Object.keys(r.patch).length > 0;
    box.innerHTML = `<div class="recs"><div class="row between"><h3 style="margin:0">★ Opciones recomendadas para un personaje fiel</h3><span class="pill ${r.pending ? "accent" : "ok"}">${esc(r.summary)}</span></div>
      <p class="small muted" style="margin:4px 0 8px">Marcadas con <span class="rec">★</span> en cada control. Son las que mejor mantienen la cara y la ropa según la documentación de cada modelo; puedes elegir otras.</p>
      <ul class="reclist">${r.items.map((it) => { const [ic, cl] = REC_ICON[it.state] || ["•", ""]; return `<li class="rec-${it.state}"><span class="pill ${cl}">${ic}</span>
        <div><b>${esc(it.title)}</b> ${act(it)}<div class="small muted">${esc(it.why)}</div>${it.sources.length ? `<div class="small faint">Fuente: ${src(it)}</div>` : ""}</div></li>`; }).join("")}</ul>
      <div class="row"><button class="primary" id="recapply" ${hasPatch ? "" : "disabled"}>★ Aplicar recomendaciones</button>
        <span class="small faint">${hasPatch ? "Cambia solo lo marcado con ★ pendiente; después puedes tocar lo que quieras." : "Ya usas todas las opciones recomendadas disponibles."}</span></div></div>`;
    $("#recapply")?.addEventListener("click", () => applyRecs(ss, r.patch));
    $$("[data-recdl]", box).forEach((b) => (b.onclick = (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: [b.dataset.recdl] } }); toast("Descarga iniciada (Gestor de modelos)", "ok"); b.disabled = true; }, ev.target)));
    $$("[data-recedit]", box).forEach((b) => (b.onclick = () => openCharEditor(b.dataset.recedit, ss)));
    $$("[data-reckit]", box).forEach((b) => (b.onclick = (ev) => charTask(b.dataset.reckit, "kit", ev.target, ss)));
    $$("[data-recfaces]", box).forEach((b) => (b.onclick = (ev) => charTask(b.dataset.recfaces, "faces", ev.target, ss)));
    $$("[data-recgo]", box).forEach((b) => (b.onclick = () => $("#composebox")?.scrollIntoView({ behavior: "smooth", block: "center" })));
    markStars(ss);
  }, 300);
}

function applyRecs(ss, patch) {
  const c = ss.cast;
  for (const [k, v] of Object.entries(patch)) {
    if (k === "engine") { if (ss.flf) ss.flfEngine = v; else ss.engine = v; }
    else if (k === "mode") { ss.mode = v; ss.steps = null; }
    else if (k === "resolution") ss.resolution = v;
    else if (k === "sec") ss.sec = v;
    else if (["identidad", "topologia", "integrar", "comprobar", "vestuario", "muestreador", "reintentar", "inicio", "fuerza", "vigilar"].includes(k)) c[k] = v;
  }
  if (patch.mode || patch.resolution || patch.sec) ss.advOpen = true;
  toast("Recomendaciones aplicadas: revisa los ★ y cambia lo que quieras", "ok");
  (ss.flf ? renderFlf : renderStudio)();
}

// ★ junto a la opción recomendada de cada control (sin repintar la vista)
function markStars(ss) {
  const b = (ss.rec && ss.rec.best) || {};
  const tag = " ★ recomendado con personaje";
  const opt = (sel, want) => $$(`${sel} option`).forEach((o) => { const base = o.dataset.base || o.textContent; o.dataset.base = base; o.textContent = base + (want != null && o.value === want ? tag : ""); });
  opt("#res", b.resolution); opt("#ltxmode", b.mode === undefined ? (b.resolution === "personaje" ? null : "") : b.mode);
  if (!ss.flf) opt("#engine", b.engine); else opt("#flfengine", b.engine);
  const dr = $("#durrec"); if (dr) dr.innerHTML = b.sec ? `<span class="rec">★ ${fmtNum(b.sec)} s recomendado con personaje</span>` : "";
  const star = (sel, want) => $$(sel).forEach((el) => { el.querySelector(".rec")?.remove(); const key = Object.values(el.dataset)[0]; if (want != null && String(key) === String(want)) el.insertAdjacentHTML("beforeend", ' <span class="rec">★</span>'); });
  star("[data-ident]", b.identidad); star("[data-topo]", b.topologia); star("[data-samp]", b.muestreador); star("[data-inicio]", b.inicio);
  const fl = $("label[for=castforce]"); if (fl) { fl.querySelector(".rec")?.remove(); if (b.fuerza != null) fl.insertAdjacentHTML("beforeend", ` <span class="rec">★ ${fmtNum(b.fuerza)}</span>`); }
  for (const [id, k] of [["#castcomp", "integrar"], ["#castvest", "vestuario"], ["#castchk", "comprobar"], ["#castretry", "reintentar"], ["#castwatch", "vigilar"]]) {
    const el = $(id); if (!el) continue; const lab = el.closest("label"); lab.querySelector(".rec")?.remove();
    if (b[k]) lab.insertAdjacentHTML("beforeend", ' <span class="rec">★</span>');
  }
}

function drawPlan(ss, r) {
  const pl = r.plan; const out = $("#planout"); if (!out) return;
  const via = { generate: "Prompt Relay por tramos (generate)", "ic-lora": "Hoja de referencia (IC-LoRA Ingredients)", a2v: "Guiado por el audio del diálogo (a2v, sincronía labial)" }[pl.pipeline] || pl.pipeline;
  out.innerHTML = `<div class="note small"><b>Plan de la escena</b> · ${esc(via)}<br><span class="muted">${esc(pl.pipeline_why)}</span>
    ${pl.styles.length ? `<br>Interacción: ${pl.styles.map((s) => `<b>${esc(s.between.join(" ↔ "))}</b>: ${esc(s.relation_label)} (lleva la conversación ${esc(s.leads)})`).join(" · ")}` : ""}
    <div class="table-wrap"><table style="margin-top:8px"><thead><tr><th>Tiempo</th><th>Quién</th><th>Lo que recibe el modelo</th></tr></thead><tbody>
    ${pl.segments.map((s) => `<tr><td class="mono">${fmtNum(s.start_s)}–${fmtNum(s.end_s)} s</td><td>${esc(s.speaker || "—")}</td><td class="small">${esc(s.text)}</td></tr>`).join("")}</tbody></table></div>
    <p class="small faint" style="margin:6px 0 0">Los nombres se sustituyen por el aspecto: el modelo no sabe quién es «${esc(pl.cast[0].name)}», pero sí cómo es. Texto global: ${esc(pl.global_prompt)}</p>
    ${pl.warnings.map((w) => `<div class="note warn small" style="margin-top:6px">${esc(w)}</div>`).join("")}
    ${pl.suggested_duration_s ? `<div class="row" style="margin-top:6px"><button class="small primary" id="usedur">Usar ${pl.suggested_duration_s} s</button></div>` : ""}</div>`;
  $("#usedur")?.addEventListener("click", () => { ss.sec = pl.suggested_duration_s; (ss.flf ? renderFlf : renderStudio)(); toast(`Duración: ${pl.suggested_duration_s} s`, "ok"); });
}

// 2.3.1 · ¿Se vio la hoja de referencia dentro del vídeo? ¿Se hizo en tramos?
function sheetCheckHtml(t) {
  const ch = t.characters || {}; const chain = t.chain;
  const checks = chain ? chain.segments.map((s, i) => [i + 1, s.sheet_check]) : [[0, ch.sheet_check]];
  const one = ([n, sc]) => {
    if (!sc) return "";
    const where = n ? `Tramo ${n}: ` : "";
    if (sc.error) return `${where}no se pudo comprobar (${esc(sc.error)})`;
    const byLeak = !sc.reason || sc.reason.includes("hoja");
    if (sc.retried && !byLeak) return `${where}la cara se alejaba del personaje y se repitió con otra semilla (se quedó el ${sc.kept === "reintento" ? "segundo" : "primer"} intento, el más parecido)${sc.leak ? `; <b>la hoja aparece</b> en ${sc.frames} fotogramas` : "; la hoja no aparece ✓"}`;
    if (sc.retried && sc.kept === "reintento" && !sc.leak) return `${where}la hoja apareció (${sc.first.frames} fotogramas) y se repitió con otra semilla: el vídeo final no la muestra ✓`;
    if (sc.retried) return `${where}<b>la hoja aparece</b> (${sc.frames} fotogramas, también tras repetir). Prueba otra semilla, un plano más cercano o menos movimiento de cámara.`;
    if (sc.leak) return `${where}<b>la hoja aparece</b> en ${sc.frames} fotogramas (desde el segundo ${fmtNum(sc.seconds[0][0])}). Activa «repetir si la hoja aparece» o prueba otra semilla.`;
    return `${where}la hoja no aparece en el vídeo ✓`;
  };
  const rows = checks.map(one).filter(Boolean);
  const cut = chain ? chain.segments.filter((s) => s.handoff_frame != null && s.handoff_frame < 120).length : 0;
  return (chain ? `<dt>Tramos</dt><dd class="small">${chain.segments.length} tramos de 5 s con la hoja, unidos (${chain.joined.frames} fotogramas)${cut ? ` · relevo en el fotograma con la cara más parecida en ${cut} ${cut === 1 ? "unión" : "uniones"}` : ""}</dd>` : "") +
    (rows.length ? `<dt>Hoja en el vídeo</dt><dd class="small">${rows.join("<br>")}</dd>` : "") + identityHtml(t);
}

// 2.3.2 · ¿Sigue siendo la misma cara? (SFace: misma persona si el coseno ≥ 0,363)
function identityHtml(t) {
  const id = (t.characters || {}).identity; if (!id) return "";
  if (id.error) return `<dt>Identidad facial</dt><dd class="small">No se pudo medir: ${esc(id.error)}</dd>`;
  const rows = Object.entries(id.characters || {}).map(([n, c]) => {
    if (!c.with_face) return `«${esc(n)}»: no se ve su cara en el vídeo`;
    const th = id.threshold || 0.363; const ok = c.median >= th;
    const pts = (c.curve || []).filter((p) => p[1] != null);
    const spark = pts.length > 1 ? `<svg viewBox="0 0 120 28" width="120" height="28" style="vertical-align:middle" aria-label="Parecido a lo largo del vídeo"><line x1="0" x2="120" y1="${28 - th * 28}" y2="${28 - th * 28}" stroke="currentColor" stroke-dasharray="2 2" opacity=".4"/><polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${pts.map((p, i) => `${(i / (pts.length - 1)) * 120},${(28 - Math.max(0, Math.min(1, p[1])) * 28).toFixed(1)}`).join(" ")}"/></svg>` : "";
    return `«${esc(n)}»: ${ok ? "✓ misma persona" : "⚠ <b>no parece la misma persona</b>"} (parecido mediano ${fmtNum(c.median)}, umbral ${fmtNum(th)}) ${spark} · cara de ≈${fmtNum(Math.round(c.face_h_median || 0))} px${(c.face_h_median || 0) < 96 ? " <b>(pequeña: acerca la cámara)</b>" : ""}`;
  });
  return rows.length ? `<dt>Identidad facial</dt><dd class="small">${rows.join("<br>")}</dd>` : "";
}

// 2.3.2 · Tareas de un avatar: analizar caras («faces») o completar el kit de identidad («kit»)
async function charTask(cid, kind, btn, ss, onDone) {
  return guard(async () => {
    const t = await api(`/api/characters/${encodeURIComponent(cid)}/${kind}`, { method: "POST", json: {} });
    toast(kind === "kit" ? "Completando el kit de identidad (cola de la GPU)…" : "Analizando las caras…", "ok");
    if (btn) btn.disabled = true;
    pollTask(t.id, async (tk) => {
      if (tk.state === "done") {
        await charsData(true); charsChanged(ss);
        const r = (tk.result || {}).result || {}; const picks = ((tk.result || {}).character || {}).picks || [];
        toast(kind === "kit" ? `Kit listo${picks.length ? `: ${picks.map((p) => `${p.view} (${p.why})`).join(", ")}` : ""}` : `Caras analizadas: ${r.text || "listo"}`, r.level === "warn" ? "err" : "ok");
        if (onDone) onDone(tk); else if (ss) drawRecs(ss);
      } else if (tk.state === "error") { toast(tk.error || "Error", "err"); if (btn) btn.disabled = false; }
    });
  }, btn);
}

function castResultHtml(t) {
  const ch = t.characters; const pl = ch.plan || {}; const chk = ch.check;
  const via = { generate: "Prompt Relay por tramos", "ic-lora": "hoja de referencia (Ingredients)", a2v: "guiado por el audio (sincronía labial)" }[ch.pipeline] || ch.pipeline;
  return `<dt>Personajes</dt><dd>${(pl.cast || []).map((c) => esc(c.name)).join(", ")} · ${esc(via)}${ch.sheet ? ` · <a href="/files/${esc(t.job)}/${esc(ch.sheet.file)}" target="_blank">hoja de referencia</a>` : ""}${ch.dialogue_audio ? ` · <a href="/files/${esc(t.job)}/${esc(ch.dialogue_audio.file)}" target="_blank">pista de diálogo</a>` : ""}${ch.composed ? ` · <span class="pill">colocados con FLUX.2</span>` : ""}</dd>
    ${sheetCheckHtml(t)}
    ${chk ? `<dt>Coherencia</dt><dd class="small">${chk.skipped ? esc(chk.skipped) : chk.error ? `No se pudo comprobar: ${esc(chk.error)}` : (chk.advice || []).map(esc).join("<br>")}</dd>` : ""}`;
}

// =====================================================================
// AVATARES (2.2.1): biblioteca común a todos los proyectos, en una carpeta fija
// =====================================================================
async function renderAvatars() {
  view.innerHTML = `<h1>Avatares</h1>
    <p class="muted">Tus personajes (avatares) con nombre, aspecto, fotos de referencia, papel, relaciones y voz. Se guardan en <b>una carpeta fija</b>, fuera de los proyectos, así que <b>cualquier proyecto</b> puede usarlos. Los pones en un vídeo desde <a href="#/fotogramas">Fotograma a fotograma</a> (también puedes crearlos allí en el momento).</p>
    <div class="card" id="avfolder"></div>
    <div class="card"><div class="row between"><h2 style="margin:0">Biblioteca</h2><button class="primary" id="avnew">＋ Crear avatar</button></div><div id="avgrid" style="margin-top:12px"></div></div>`;
  $("#avnew").onclick = () => newCharacter(null);
  await drawAvatars();
}

async function drawAvatars() {
  const grid = $("#avgrid"); if (!grid) return;
  let cd;
  try { cd = await charsData(true); } catch (e) { grid.innerHTML = `<div class="note err small">${esc(e.message)}</div>`; return; }
  drawAvatarFolder(cd);
  const inScene = (id) => S.flf.cast.items.some((x) => x.id === id);
  grid.innerHTML = cd.folder_error ? `<div class="note err small">${esc(cd.folder_error)}</div>`
    : !cd.characters.length ? '<p class="muted">Aún no tienes avatares. Pulsa <b>＋ Crear avatar</b>: nombre, aspecto y unas fotos (o créalas con FLUX.2 desde el aspecto).</p>'
    : `<div class="slots wide">${cd.characters.map((ch) => `<div class="slot" style="display:flex;gap:10px;align-items:center">
      ${charThumb(ch, 72)}<div style="flex:1;min-width:0"><b>${esc(ch.name)}</b>${ch.rol ? ` <span class="faint">· ${esc(ch.rol)}</span>` : ""}
        <div><span class="pill ${lvlPill[ch.advice.level]}" title="${esc(ch.advice.summary)}">${ch.advice.have}/${ch.advice.recommended} imágenes</span>${ch.voice_id ? ' <span class="pill">🗣 voz</span>' : ""}${inScene(ch.id) ? ' <span class="pill accent">en la escena</span>' : ""}${ch.face ? ` <span class="pill ${ch.face.level === "ok" && ch.face.kit.complete ? "ok" : "warn"}" title="${esc(ch.face.text)}">${ch.face.kit.complete ? "kit completo" : `kit ${5 - ch.face.kit.missing.length}/5`}${ch.face.level === "ok" ? " · caras ✓" : ""}</span>` : ""}</div>
        <div class="row" style="margin-top:6px;gap:6px"><button class="small" data-avuse="${esc(ch.id)}" ${inScene(ch.id) ? "disabled" : ""}>Usar en Fotograma a fotograma</button>
          <button class="small ghost" data-avedit="${esc(ch.id)}">Editar</button><button class="small ghost danger" data-avdel="${esc(ch.id)}">Borrar</button></div></div></div>`).join("")}</div>`;
  $$("[data-avedit]").forEach((b) => (b.onclick = () => openCharEditor(b.dataset.avedit, null)));
  $$("[data-avdel]").forEach((b) => (b.onclick = (ev) => guard(async () => {
    const ch = cd.characters.find((x) => x.id === b.dataset.avdel);
    if (!confirm(`¿Borrar «${ch.name}» y sus imágenes? No se puede deshacer.`)) return;
    await api(`/api/characters/${encodeURIComponent(ch.id)}`, { method: "DELETE" });
    const c = S.flf.cast; c.items = c.items.filter((x) => x.id !== ch.id); c.dialogo = c.dialogo.filter((d) => d.id !== ch.id);
    toast("Avatar borrado", "ok"); drawAvatars();
  }, ev.target)));
  $$("[data-avuse]").forEach((b) => (b.onclick = () => {
    const c = S.flf.cast;
    if (c.items.length >= cd.catalog.max_cast) return toast(`Como máximo ${cd.catalog.max_cast} personajes por vídeo: quita alguno en Fotograma a fotograma`, "err");
    c.on = true; c.items.push({ id: b.dataset.avuse, entrada: "ambos", accion: "" });
    toast("Añadido a la escena de Fotograma a fotograma", "ok"); location.hash = "#/fotogramas";
  }));
}

function drawAvatarFolder(cd) {
  const box = $("#avfolder"); if (!box) return;
  const f = cd.folder; const mac = S.status?.is_mac;
  box.innerHTML = `<h2>📁 Carpeta de avatares</h2>
    <p class="small muted" style="margin-top:0">Todos los avatares que crees se guardan aquí y los ven todos los proyectos. Puedes usar una carpeta propia (por ejemplo en tu disco externo o en una carpeta sincronizada) para tenerlos siempre en el mismo sitio.</p>
    <div class="row"><span class="pill ${f.available ? "ok" : "err"}">${f.location === "propia" ? "Carpeta propia" : "Predeterminada"}</span><code style="word-break:break-all">${esc(f.current)}</code>
      <span class="small faint">${f.available ? `${f.count} avatar${f.count === 1 ? "" : "es"}` : "no disponible"}</span>${mac && f.available ? '<button class="small ghost" id="avopen">Abrir en el Finder</button>' : ""}</div>
    ${f.available ? "" : '<div class="note warn small">No encuentro la carpeta: conecta el disco donde está o vuelve a la predeterminada. Tus avatares no se han borrado.</div>'}
    <div class="row" style="margin-top:10px">${mac ? '<button id="avpick">Elegir carpeta…</button>' : ""}<input id="avpath" placeholder="/Volumes/DiscoExterno/Avatares" style="max-width:340px" value="${esc(f.custom || "")}"><button id="avsave">Usar esta carpeta</button>
      ${f.custom ? '<button class="ghost" id="avdefault">Volver a la predeterminada</button>' : ""}</div>
    <label class="check small"><input type="checkbox" id="avcopy" checked> <span>Copiar a la carpeta nueva los avatares que ya tengo <span class="faint">(los originales no se borran; si ya hay uno con el mismo nombre, se conserva el de la carpeta nueva)</span></span></label>
    <p class="help">Predeterminada: <code>${esc(f.default)}</code>. La carpeta no puede estar dentro de la de proyectos ni de la predeterminada.</p>`;
  const setFolder = (custom) => guard(async () => {
    const r = await api("/api/characters/folder", { method: "POST", json: { custom, copy: $("#avcopy").checked } });
    const extra = r.copied?.length ? ` · copiados: ${r.copied.length}` : "";
    const sk = r.skipped?.length ? ` · ya estaban: ${r.skipped.join(", ")}` : "";
    toast(`Carpeta de avatares: ${r.current}${extra}${sk}`, "ok");
    S.chars = null; drawAvatars();
  });
  $("#avsave").onclick = () => { const v = $("#avpath").value.trim(); if (!v) return toast("Escribe la ruta o pulsa «Elegir carpeta…»", "err"); setFolder(v); };
  $("#avdefault")?.addEventListener("click", () => setFolder(""));
  $("#avopen")?.addEventListener("click", (ev) => guard(() => api("/api/characters/folder/open", { method: "POST" }), ev.target));
  $("#avpick")?.addEventListener("click", (ev) => guard(async () => {
    const r = await api("/api/settings/choose-folder", { method: "POST", json: { para: "avatares" } });
    if (r.path) { $("#avpath").value = r.path; setFolder(r.path); }
  }, ev.target));
}

function charsChanged(ss) {  // 2.2.1: refresca la vista abierta (escena o pestaña Avatares)
  if ($("#castbox")) drawCast(ss && ss.cast ? ss : (location.hash.includes("estudio") ? S.studio : S.flf));
  if ($("#avgrid")) drawAvatars();
}
async function newCharacter(ss, toScene = false) {
  const d = modal("Crear avatar", `<div class="stack"><div><label>Nombre</label><input id="nchname" maxlength="40" placeholder="Ej.: Ana"></div>
    <p class="small muted">El nombre lo identifica en los diálogos y en las relaciones (debe ser único). Después añadirás su aspecto y sus fotos.</p>
    <button class="primary" id="nchgo">Crear y continuar</button></div>`);
  $("#nchname", d).focus();
  $("#nchgo", d).onclick = (ev) => guard(async () => {
    const ch = await api("/api/characters", { method: "POST", json: { name: $("#nchname", d).value } });
    d.close(); const cd = await charsData(true);
    if (toScene && ss && ss.cast) {  // creado desde «Fotograma a fotograma»: entra directamente en la escena
      const c = ss.cast; c.on = true;
      if (!c.items.some((x) => x.id === ch.id) && c.items.length < cd.catalog.max_cast) c.items.push({ id: ch.id, entrada: "ambos", accion: "" });
    }
    charsChanged(ss); openCharEditor(ch.id, ss);
  }, ev.target);
}

// 2.3.2 · Kit de identidad para vídeo (ficha de Ingredients: primer plano de la cara + giro) y caras verificadas
function faceKitHtml(ch, cd) {
  const f = ch.face || {}; const kit = f.kit || { missing: [], labels: {} }; const m = cd.models;
  const lvl = f.level === "ok" && kit.complete ? "" : "warn";
  return `<div class="note small ${lvl}"><b>🎭 Kit de identidad para vídeo</b> <span class="faint">(lo que pide la hoja de Ingredients: la cara en grande y su giro)</span>
    <div class="row" style="gap:10px;align-items:flex-start;margin-top:6px">${f.panel_url ? `<img src="${esc(f.panel_url)}" alt="Cara recortada para la hoja" style="width:72px;height:96px;object-fit:cover;border-radius:8px">` : ""}
    <div style="flex:1;min-width:0"><div>${(kit.views || []).map((v) => `${kit.missing.includes(v) ? "✗" : "✓"} ${esc(kit.labels[v] || v)}`).join(" · ")}</div>
      <div class="muted" style="margin-top:4px">${esc(f.text || "")}</div></div></div>
    <div class="row" style="margin-top:6px"><button class="small" id="chkit" ${(!kit.missing.length || m.flux) && ch.refs.length ? "" : "disabled"}>✨ ${kit.missing.length ? `Completar kit (${kit.missing.length} vistas)` : "Revisar kit"}</button>
      <button class="small" id="chfaces" ${m.faceid && ch.refs.length ? "" : "disabled"}>Analizar caras</button>
      ${m.faceid ? "" : '<button class="small" id="chdlface">Descargar Identidad facial · 39 MB</button>'}</div>
    <p class="help" style="margin:6px 0 0">«Completar kit» crea con FLUX.2 las vistas que faltan${m.faceid ? " (dos versiones de cada una; se guarda la que más se parece a tu primer plano)" : ""} y analiza las caras. «Analizar caras» comprueba con SFace que todas las fotos son la misma persona (umbral 0,363 de OpenCV) y recorta tu cara en grande para la hoja.</p></div>`;
}
function refFaceBadge(ch, r) {
  const x = ((ch.face || {}).info || {}).refs?.[r.file]; if (!x) return "";
  if (!x.faces) return `<div class="small faint">${r.view === "espalda" ? "de espaldas" : "sin cara detectada"}</div>`;
  if (x.anchor) return `<div class="small"><span class="pill ok">cara principal</span> ${fmtNum(Math.round(x.face_h))} px</div>`;
  const ok = x.sim != null && x.sim >= 0.363;
  return `<div class="small"><span class="pill ${ok ? "ok" : "warn"}" title="Parecido con el primer plano principal (SFace; misma persona si ≥ 0,363)">${ok ? "✓" : "⚠"} ${fmtNum(x.sim)}</span> ${fmtNum(Math.round(x.face_h))} px</div>`;
}

async function openCharEditor(cid, ss) {
  const [cd, vd] = await Promise.all([charsData(true), voicesData().catch(() => ({ voices: [] }))]);
  let ch = await api(`/api/characters/${encodeURIComponent(cid)}`);
  const cat = cd.catalog; const others = cd.characters.filter((x) => x.id !== cid);
  const d = modal(`Avatar · ${ch.name}`, `<div id="chedit"></div>`);
  const redraw = () => {
    const a = ch.advice;
    $("#chedit", d).innerHTML = `<div class="grid two"><div class="stack">
      <div><label>Nombre</label><input id="chname" maxlength="40" value="${esc(ch.name)}"></div>
      <div><label>Aspecto <span class="faint">(cómo es y qué ropa lleva)</span></label><textarea id="chasp" rows="3" maxlength="600" placeholder="Ej.: mujer de unos 35 años, pelo castaño rizado hasta los hombros, bata blanca de clínica">${esc(ch.aspecto)}</textarea></div>
      <div><label>Aspecto en inglés <span class="faint">(opcional, recomendado)</span></label><textarea id="chaspen" rows="2" maxlength="600" placeholder="woman in her thirties with shoulder-length curly brown hair, white clinic coat">${esc(ch.aspecto_en)}</textarea>
        <p class="help">El modelo no conoce el nombre: en el vídeo se le nombra por este aspecto. En inglés lo entiende mejor.</p></div>
      <div class="fields"><div><label>Papel</label><input id="chrol" list="chroles" maxlength="40" value="${esc(ch.rol)}"><datalist id="chroles">${cat.roles.map((r) => `<option value="${esc(r)}">`).join("")}</datalist></div>
        <div><label>Voz (pestaña Voces)</label><select id="chvoice"><option value="">— sin voz —</option>${(vd.voices || []).filter((v) => !v.draft).map((v) => `<option value="${esc(v.id)}" ${ch.voice_id === v.id ? "selected" : ""}>${esc(v.name)} · ${esc(v.lang)}</option>`).join("")}</select></div></div>
      <div><label>Personalidad <span class="faint">(opcional)</span></label><input id="chpers" maxlength="300" value="${esc(ch.personalidad)}" placeholder="Ej.: cercana, tranquila, sonríe a menudo"></div>
      <div><label>Relación con otros personajes <span class="faint">(por nombre)</span></label>
        ${others.length ? others.map((o) => `<div class="row small"><span style="width:120px">${esc(o.name)}</span><select data-rel="${esc(o.name)}"><option value="">— sin definir —</option>${Object.entries(cat.relations).map(([k, v]) => `<option value="${k}" ${ch.relaciones[o.name] === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`).join("") : '<p class="small faint" style="margin:0">Crea más personajes para relacionarlos.</p>'}</div>
      <div><label>¿Qué va a hacer en los vídeos?</label><div class="exports">${Object.entries(cat.uses).map(([k, v]) => `<label class="check small exp"><input type="checkbox" data-uso="${k}" ${ch.usos.includes(k) ? "checked" : ""}> ${esc(v)}</label>`).join("")}</div></div>
      <label class="check small"><input type="checkbox" id="chconsent" ${ch.consent ? "checked" : ""}> <span>Si es una persona real, tengo su permiso para usar su imagen${ch.voice_id ? " y su voz" : ""}.</span></label>
      <div class="row"><button class="primary" id="chsave">Guardar</button><span class="spacer"></span><button class="danger small" id="chdel">Borrar avatar</button></div></div>
    <div class="stack">
      <div class="note ${a.level === "ok" ? "" : a.level === "err" ? "err" : "warn"} small"><b>Imágenes de referencia: ${a.have} de ${a.recommended} recomendadas</b> <span class="faint">(mínimo ${a.minimum}, máximo ${a.maximum})</span><br>${esc(a.summary)}
        <ul style="margin:6px 0 0;padding-left:18px">${a.needed_views.map((v) => `<li>${v.ok ? "✓" : "✗"} <b>${esc(v.label)}</b> — <span class="muted">${esc(v.why)}</span></li>`).join("")}</ul>
        ${a.issues.length ? `<ul style="margin:6px 0 0;padding-left:18px">${a.issues.map((i) => `<li>${i.level === "err" ? "⛔" : "⚠"} ${esc(i.text)}</li>`).join("")}</ul>` : ""}</div>
      ${faceKitHtml(ch, cd)}
      <div class="slots">${ch.refs.map((r) => `<div class="slot"><img src="${esc(r.url)}" alt="" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px">
          <select data-rview="${esc(r.file)}" class="small">${Object.entries(cat.views).map(([k, v]) => `<option value="${k}" ${r.view === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
          <div class="row small between"><span class="faint">${r.width}×${r.height}${r.generated ? " · IA" : ""}</span><button class="small ghost" data-rdel="${esc(r.file)}" aria-label="Quitar imagen">✕</button></div>${refFaceBadge(ch, r)}</div>`).join("")}</div>
      ${ch.refs.length < cat.max_refs ? `<div class="row"><select id="newview">${Object.entries(cat.views).map(([k, v]) => `<option value="${k}" ${a.missing_views[0] === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
        <button id="addref">＋ Subir imagen</button><input type="file" id="reffile" accept="image/*" hidden></div>` : ""}
      <div class="row"><button class="small" id="genport" ${cd.models.flux ? "" : "disabled"}>✨ Crear retrato desde el aspecto</button>
        <button class="small" id="genviews" ${cd.models.flux && ch.refs.length && a.missing_views.length ? "" : "disabled"}>✨ Crear las vistas que faltan</button></div>
      <p class="help">${cd.models.flux ? "FLUX.2 [klein] crea la imagen en tu Mac (unos segundos por imagen). Las imágenes creadas con IA se marcan como «IA»." : "Para crear imágenes con IA instala FLUX.2 [klein] 4B (16 GB, sin cuenta) en el Gestor de modelos."}</p>
      <div id="chtask"></div>
      <details class="small"><summary>Consejos y fuentes</summary><ul>${a.tips.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
        <ul>${a.sources.map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a></li>`).join("")}</ul></details></div></div>`;
    const E = (sel) => $(sel, d);
    const collect = () => ({ name: E("#chname").value, aspecto: E("#chasp").value, aspecto_en: E("#chaspen").value, rol: E("#chrol").value,
      personalidad: E("#chpers").value, voice_id: E("#chvoice").value || null, consent: E("#chconsent").checked,
      usos: $$("[data-uso]", d).filter((x) => x.checked).map((x) => x.dataset.uso),
      relaciones: Object.fromEntries($$("[data-rel]", d).filter((x) => x.value).map((x) => [x.dataset.rel, x.value])) });
    const save = async () => { ch = await api(`/api/characters/${encodeURIComponent(cid)}`, { method: "POST", json: collect() }); await charsData(true); };
    E("#chsave").onclick = (ev) => guard(async () => { await save(); toast("Avatar guardado", "ok"); redraw(); charsChanged(ss); }, ev.target);
    $$("[data-uso]", d).forEach((x) => (x.onchange = () => guard(async () => { await save(); redraw(); })));
    E("#chdel").onclick = (ev) => guard(async () => {
      if (!confirm(`¿Borrar «${ch.name}» y sus imágenes? No se puede deshacer.`)) return;
      await api(`/api/characters/${encodeURIComponent(cid)}`, { method: "DELETE" }); await charsData(true); d.close(); charsChanged(ss);
    }, ev.target);
    E("#addref")?.addEventListener("click", () => {
      if (!E("#chconsent").checked) return toast("Marca primero que tienes permiso para usar la imagen (si es una persona real)", "err");
      E("#reffile").click();
    });
    E("#reffile")?.addEventListener("change", () => guard(async () => {
      const f = E("#reffile").files[0]; if (!f) return;
      await save();
      const fd = new FormData(); fd.append("file", f); fd.append("view", E("#newview").value);
      ch = await api(`/api/characters/${encodeURIComponent(cid)}/refs`, { method: "POST", form: fd }); await charsData(true); redraw(); charsChanged(ss);
    }));
    $$("[data-rview]", d).forEach((x) => (x.onchange = () => guard(async () => { ch = await api(`/api/characters/${encodeURIComponent(cid)}/refs/${encodeURIComponent(x.dataset.rview)}`, { method: "POST", json: { view: x.value } }); redraw(); })));
    $$("[data-rdel]", d).forEach((x) => (x.onclick = () => guard(async () => { ch = await api(`/api/characters/${encodeURIComponent(cid)}/refs/${encodeURIComponent(x.dataset.rdel)}`, { method: "DELETE" }); await charsData(true); redraw(); charsChanged(ss); })));
    const gen = (kind) => (ev) => guard(async () => {
      await save();
      const t = await api(`/api/characters/${encodeURIComponent(cid)}/generate`, { method: "POST", json: { kind } });
      pollTask(t.id, async (tk) => {
        const el = E("#chtask"); if (!el) return;
        if (tk.state === "done") { ch = await api(`/api/characters/${encodeURIComponent(cid)}`); await charsData(true); redraw(); charsChanged(ss); toast("Imágenes creadas", "ok"); return; }
        el.innerHTML = tk.state === "error" ? `<div class="note err small">${esc(tk.error)}</div>` : tk.state === "cancelled" ? "" :
          `<div class="note small">${tk.state === "queued" ? "En cola (espera a que termine la tarea de la GPU en curso)…" : esc(tk.message || "Creando…")}</div>${barHtml(0, true)}`;
      });
    }, ev.target);
    E("#genport").onclick = gen("retrato");
    E("#genviews").onclick = gen("vistas");
    const after = async () => { ch = await api(`/api/characters/${encodeURIComponent(cid)}`); redraw(); };
    E("#chfaces")?.addEventListener("click", (ev) => guard(async () => { await save(); await charTask(cid, "faces", ev.target, ss, after); }, ev.target));
    E("#chkit")?.addEventListener("click", (ev) => guard(async () => { await save(); await charTask(cid, "kit", ev.target, ss, after); }, ev.target));
    E("#chdlface")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: ["face-sface"] } }); toast("Descarga de «Identidad facial» iniciada (Gestor de modelos, 39 MB)", "ok"); ev.target.disabled = true; }, ev.target));
  };
  redraw();
}

// =====================================================================
// PROYECTOS
// =====================================================================
async function renderProjects() {
  const [list, cat] = await Promise.all([api("/api/projects"), formatsCatalog()]);
  if (!list.length) { view.innerHTML = `<div class="card empty"><div class="big-ico">📁</div><h2>Aún no hay vídeos</h2><p>Genera el primero en el <a href="#/estudio">Estudio</a>.</p></div>`; return; }
  view.innerHTML = `<div class="row between"><h1>Proyectos</h1><span class="muted small">${list.length} vídeos · ${esc((S.status.projects_dirs || {}).custom ? "carpeta predeterminada y tu carpeta" : "ASCV2/projects/")} · <a href="#/ajustes">cambiar dónde se guardan</a></span></div>
    <div class="grid cards">${list.map((p) => `<article class="card vcard">
      <video src="${esc(p.video_url)}" preload="metadata" controls muted playsinline poster="${esc(p.image_url)}"></video>
      <div class="body stack"><div class="prompt">${esc(p.prompt)}</div>
        <div class="row small muted">${p.location === "propia" ? '<span class="pill">📁 mi carpeta</span>' : ""}${p.final && p.final.audio ? '<span class="pill ok">🔊 audio</span>' : ""}${p.subtitles_url ? `<a class="pill ok" href="${esc(p.subtitles_url)}" download>💬 .srt</a>` : ""}${p.workflow === "flf" ? '<span class="pill accent">fotograma a fotograma</span>' : ""}<span class="pill">${esc(p.engine)}</span><span class="pill">${esc(presetTxt[p.preset] || p.preset)}</span>
          <span>${esc(p.size)}</span>${p.duration_s ? `<span>${fmtNum(p.duration_s)} s</span>` : ""}<span>semilla ${esc(p.seed)}</span><span>${secs(p.time_s)}</span>${dotHtml(p.pressure_max || "unknown")}</div>
        <div class="row"><a class="btn small" href="${esc(p.video_url)}" download>⬇ MP4</a><a class="btn small ghost" href="${esc(p.json_url)}" target="_blank">JSON</a>
          <button class="small ghost" data-cont="${esc(p.job)}">↪ Continuar</button><button class="small ghost" data-regen="${esc(p.job)}">Regenerar</button>
          <button class="small danger" data-del="${esc(p.job)}">Borrar</button></div>
        ${exportsHtml(p.job, p.aspect, p.exports, cat)}
        <div class="small faint mono">${esc(p.job)}</div></div></article>`).join("")}</div>`;
  wireResultButtons(view, renderProjects);
  $$("[data-del]").forEach((b) => (b.onclick = () => { if (confirm("¿Borrar este vídeo, sus exportaciones y su JSON?")) guard(async () => { await api(`/api/projects/${encodeURI(b.dataset.del)}`, { method: "DELETE" }); renderProjects(); }, b); }));
}

// =====================================================================
// GESTOR DE MODELOS
// =====================================================================
async function renderModels() {
  const [models, envs, tasks, pk, tok] = await Promise.all([api("/api/models"), api("/api/envs"), api("/api/tasks"), api("/api/packages"), api("/api/token")]);
  // 2.2.2: «show_in_manager» (models.json) hace visibles modelos auxiliares que se instalan a mano (DINOv2)
  const visible = models.filter((m) => !m.hidden_in_packages || m.installed || m.show_in_manager || ["wan5b-q4-conv", "prompt-llm", "prompt-vlm"].includes(m.id));
  view.innerHTML = `<h1>Gestor de modelos</h1>
    <div class="grid three" style="margin-bottom:18px">${Object.entries(pk).map(([id, p]) => `<div class="card flat stack">
      <div class="row between"><h3 style="margin:0">${esc(p.label)}</h3><b>${p.size_gb.toFixed(0)} GB</b></div><p class="small muted">${esc(p.purpose)}</p>
      <button data-pkg="${id}" ${p.models.every((m) => m.installed) ? "disabled" : ""}>${p.models.every((m) => m.installed) ? "Instalado ✓" : "Instalar paquete"}</button></div>`).join("")}</div>
    <section class="card"><h2>Modelos</h2><div class="table-wrap"><table><thead><tr><th>Modelo</th><th>Tamaño</th><th>Licencia</th><th>Versión</th><th></th></tr></thead><tbody>
    ${visible.map((m) => `<tr><td><b>${esc(m.label)}</b><div class="small muted mono">${esc(m.id)} · <a href="${esc(m.source_doc)}" target="_blank" rel="noopener">${esc(m.repo)}</a></div>
        ${m.notes ? `<div class="small faint">${esc(m.notes)}</div>` : ""}</td>
      <td class="small">${m.size_bytes ? gb(m.size_bytes) : "~" + m.size_gb + " GB"}</td>
      <td class="small">${esc(m.license_info?.name || m.license)}${m.gated ? ' <span class="pill warn">requiere cuenta</span>' : ""}</td>
      <td class="small mono">${m.installed ? `<span class="pill ok">instalado</span><br>${esc((m.commit || "").slice(0, 10))}` : m.status ? `<span class="pill warn">${esc(m.status)}</span>` : '<span class="faint">—</span>'}</td>
      <td><div class="row" style="justify-content:flex-end">${m.installed ? `<button class="small" data-verify="${m.id}">Verificar</button><button class="small ghost" data-update="${m.id}">Actualizar</button><button class="small danger" data-remove="${m.id}">Borrar</button>` : `<button class="small primary" data-dl="${m.id}">${m.status ? "Reanudar" : "Descargar"}</button>`}</div></td></tr>`).join("")}
    </tbody></table></div></section>
    <div class="grid two" style="margin-top:18px">
      <section class="card stack"><h2>Tareas</h2><div id="tasks">${tasks.length ? "" : '<p class="muted">Sin tareas recientes.</p>'}</div></section>
      <section class="card stack"><h2>Entornos y cuenta</h2>
        <table><tbody>${envs.map((e) => `<tr><td class="mono">${esc(e.name)}</td><td>${e.state === "ok" ? '<span class="pill ok">listo</span>' : `<span class="pill ${e.state === "missing" ? "" : "warn"}">${esc(e.message)}</span>`}</td></tr>`).join("")}</tbody></table>
        <button id="prep">Preparar / reparar entornos</button>
        <hr><div class="row"><span>Token de Hugging Face:</span>${tok.has_token ? '<span class="pill ok">guardado en el llavero</span><button class="small danger" id="deltok">Borrar</button>' : '<span class="pill">no guardado</span>'}</div>
        ${tok.has_token ? "" : '<div class="row"><input type="password" id="tok" placeholder="hf_…" style="max-width:300px" autocomplete="off"><button id="savetok">Guardar</button></div>'}
        <hr><button id="smoke">Ejecutar prueba automática</button>
        <button class="ghost" id="rewizard">Abrir el asistente de nuevo</button></section></div>`;
  const drawTasks = (ts) => {
    $("#tasks").innerHTML = ts.slice(0, 8).map((t) => {
      const mp = t.progress.models ? Object.values(t.progress.models) : [];
      const tot = mp.reduce((a, p) => a + (p.total_bytes || 0), 0), dn = mp.reduce((a, p) => a + (p.done_bytes || 0), 0);
      const pct = tot ? (100 * dn) / tot : t.progress.total ? (100 * t.progress.step) / t.progress.total : 0;
      return `<div class="stack" style="margin-bottom:14px"><div class="row between small"><b>${esc(t.title)}</b><span class="pill ${t.state === "done" ? "ok" : t.state === "error" ? "err" : "accent"}">${esc(t.state)}</span></div>
        ${["running", "queued"].includes(t.state) ? barHtml(pct, !pct) : ""}<div class="small muted">${esc(t.error || t.message || "")}</div>
        ${["running", "queued"].includes(t.state) ? `<button class="small danger" data-cancel="${t.id}">Cancelar</button>` : ""}</div>`; }).join("") || '<p class="muted">Sin tareas recientes.</p>';
    $$("[data-cancel]").forEach((b) => (b.onclick = () => api(`/api/tasks/${b.dataset.cancel}/cancel`, { method: "POST" })));
  };
  drawTasks(tasks);
  const loop = async () => { if (!$("#tasks")) return; const ts = await api("/api/tasks").catch(() => []); drawTasks(ts); if (ts.some((t) => ["running", "queued"].includes(t.state))) pollers.set("models", setTimeout(loop, 1500)); };
  loop();
  const dl = (ids, refresh = false) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids, refresh } }); toast("Descarga iniciada"); renderModels(); });
  $$("[data-pkg]").forEach((b) => (b.onclick = () => guard(async () => { await api("/api/models/download", { method: "POST", json: { package: b.dataset.pkg } }); toast("Descarga del paquete iniciada. Después pulsa «Preparar / reparar entornos»."); renderModels(); }, b)));
  $$("[data-dl]").forEach((b) => (b.onclick = () => dl([b.dataset.dl])));
  $$("[data-update]").forEach((b) => (b.onclick = () => dl([b.dataset.update], true)));
  $$("[data-verify]").forEach((b) => (b.onclick = () => guard(async () => { await api(`/api/models/${b.dataset.verify}/verify`, { method: "POST" }); toast("Verificación iniciada"); renderModels(); }, b)));
  $$("[data-remove]").forEach((b) => (b.onclick = () => { if (confirm(`¿Borrar ${b.dataset.remove}? Tendrás que descargarlo otra vez para usarlo.`)) guard(async () => { const r = await api(`/api/models/${b.dataset.remove}`, { method: "DELETE" }); toast(`Borrado. Liberados ${gb(r.freed_bytes)}`, "ok"); renderModels(); }, b); }));
  $("#prep").onclick = (ev) => guard(async () => { await api("/api/prepare", { method: "POST", json: {} }); toast("Preparación iniciada"); renderModels(); }, ev.target);
  $("#smoke").onclick = (ev) => guard(async () => { await api("/api/smoke", { method: "POST", json: {} }); toast("Prueba iniciada"); renderModels(); }, ev.target);
  $("#rewizard").onclick = () => guard(async () => { await api("/api/wizard", { method: "POST", json: { step: 1 } }); W.checks = null; location.hash = "#/asistente"; });
  $("#deltok")?.addEventListener("click", (ev) => guard(async () => { await api("/api/token", { method: "DELETE" }); renderModels(); }, ev.target));
  $("#savetok")?.addEventListener("click", (ev) => guard(async () => { await api("/api/token", { method: "POST", json: { token: $("#tok").value } }); toast("Token guardado", "ok"); renderModels(); }, ev.target));
}

// =====================================================================
// EVALUACIÓN (Etapa 5)
// =====================================================================
const B = { run: null, rater: localStorage.getItem("ascv2_rater") || "", tab: "conjunto" };

async function renderBench() {
  const b = await api("/api/bench");
  B.run = B.run || (b.runs[0] && b.runs[0].id);
  const tabs = [["conjunto", "1 · Conjunto"], ["ejecutar", "2 · Ejecutar"], ["ciega", "3 · Evaluación ciega"], ["informe", "4 · Informe y decisión"]];
  view.innerHTML = `<div class="row between"><h1>Evaluación comparativa</h1><div class="seg">${tabs.map(([k, l]) => `<button data-btab="${k}" class="${B.tab === k ? "on" : ""}">${l}</button>`).join("")}</div></div>
    <p class="muted">Protocolo del apartado 8: 10 imágenes fijas, prompt sencillo y detallado, semillas ${b.seeds.join(" y ")}; tiempo, memoria y swap medidos; métricas tipo VBench y evaluación ciega 1–5 por dos personas.</p>
    <div id="btab"></div>`;
  $$("[data-btab]").forEach((x) => (x.onclick = () => { B.tab = x.dataset.btab; renderBench(); }));
  ({ conjunto: benchSet, ejecutar: benchRun, ciega: benchBlind, informe: benchReport })[B.tab](b);
}

function benchSet(b) {
  $("#btab").innerHTML = `<section class="card"><h2>Imágenes de prueba</h2><p class="small muted">Sube una imagen por categoría. Se guardan en ASCV2/projects/benchmark/imagenes/.</p>
    <div class="slots">${b.testset.map((it) => `<div class="slot ${it.present ? "ok" : ""}"><b>${esc(it.category)}</b><div class="faint">${esc(it.id)} · ${esc(it.orientation)}</div>
      <div class="small" style="margin:6px 0">${it.present ? "✓ " + esc(it.image) : "Falta"}</div>
      <input type="file" accept="image/*" data-item="${esc(it.id)}" hidden><button class="small" data-up="${esc(it.id)}">${it.present ? "Cambiar" : "Subir"}</button>
      <details style="margin-top:8px"><summary class="small">Prompts</summary><div class="small">${esc(it.simple)}<hr>${esc(it.detailed)}</div></details></div>`).join("")}</div></section>`;
  $$("[data-up]").forEach((btn) => (btn.onclick = () => $(`input[data-item="${btn.dataset.up}"]`).click()));
  $$("input[data-item]").forEach((inp) => (inp.onchange = () => guard(async () => { const fd = new FormData(); fd.append("item", inp.dataset.item); fd.append("file", inp.files[0]); await api("/api/bench/image", { method: "POST", form: fd }); renderBench(); })));
}

function benchRun(b) {
  const present = b.testset.filter((x) => x.present).length;
  const combos = b.matrix_default.filter((c) => b.available_engines.includes(c.engine));
  $("#btab").innerHTML = `<div class="grid two"><section class="card stack"><h2>Nueva evaluación</h2>
      <p class="small muted">${present}/10 imágenes listas. Motores instalados: ${b.available_engines.map((e) => `<span class="pill">${esc(e)}</span>`).join(" ") || "ninguno"}</p>
      <div><label>Combinaciones motor · preset</label>${combos.map((c, i) => `<label class="check"><input type="checkbox" data-combo="${i}" checked> ${esc(c.engine)} · ${esc(presetTxt[c.preset])}</label>`).join("") || '<p class="muted">Instala motores primero.</p>'}</div>
      <div class="row"><label class="check"><input type="checkbox" id="k-s" checked> Prompt sencillo</label><label class="check"><input type="checkbox" id="k-d" checked> Prompt detallado</label></div>
      <div class="row">${b.seeds.map((s) => `<label class="check"><input type="checkbox" data-seed="${s}" checked> Semilla ${s}</label>`).join("")}</div>
      <div class="row"><button id="plan">Calcular</button><span id="plancount" class="small muted"></span></div>
      <button class="primary big" id="runb">Ejecutar evaluación</button>
      <p class="small muted">Puede tardar muchas horas (es normal: decenas de vídeos). Se puede cancelar y reanudar.</p></section>
    <section class="card stack"><h2>Evaluaciones</h2><div id="runs">${b.runs.map((r) => `<div class="stack" style="margin-bottom:14px">
      <div class="row between"><b class="mono">${esc(r.id)}</b><span class="small muted">${r.done}/${r.total} · ${r.errors} errores</span></div>${barHtml(r.total ? (100 * r.done) / r.total : 0)}
      <div class="row"><button class="small" data-resume="${esc(r.id)}" ${r.done === r.total ? "disabled" : ""}>Reanudar</button><button class="small" data-metrics="${esc(r.id)}">Calcular métricas ${r.has_metrics ? "✓" : ""}</button>
      <button class="small ghost" data-open="${esc(r.id)}">Evaluar a ciegas</button></div></div>`).join("") || '<p class="muted">Ninguna todavía.</p>'}</div><div id="btask"></div></section></div>`;
  const sel = () => ({ matrix: combos.filter((_, i) => $(`[data-combo="${i}"]`)?.checked), seeds: b.seeds.filter((s) => $(`[data-seed="${s}"]`).checked),
    kinds: [$("#k-s").checked && "simple", $("#k-d").checked && "detailed"].filter(Boolean) });
  $("#plan").onclick = (ev) => guard(async () => { const r = await api("/api/bench/plan", { method: "POST", json: sel() }); $("#plancount").textContent = `${r.count} vídeos a generar`; }, ev.target);
  // Evaluación: avance global (vídeo i de N + fracción de pasos del vídeo actual). Métricas: index/total.
  const benchPct = (p) => {
    if (p.run_total) return (100 * (p.run_index - 1 + (p.total ? Math.min(p.step / p.total, 1) : 0))) / p.run_total;
    if (p.total) return (100 * (p.index || p.step || 0)) / p.total;
    return null;
  };
  const follow = (t) => pollTask(t.id, (x) => { if (!$("#btask")) return; $("#btask").innerHTML = `<hr><b>${esc(x.title)}</b> · <span class="pill">${esc(x.state)}</span>
      ${barHtml(benchPct(x.progress), benchPct(x.progress) === null)}<p class="small muted">${esc(x.error || x.message || x.progress.message || "")}</p>
      ${["running", "queued"].includes(x.state) ? `<button class="small danger" id="bcancel">Cancelar</button>` : ""}`; $("#bcancel")?.addEventListener("click", () => api(`/api/tasks/${x.id}/cancel`, { method: "POST" })); if (x.state === "done") renderBench(); }, 2000);
  $("#runb").onclick = (ev) => guard(async () => follow(await api("/api/bench/run", { method: "POST", json: sel() })), ev.target);
  $$("[data-resume]").forEach((x) => (x.onclick = () => guard(async () => follow(await api("/api/bench/run", { method: "POST", json: { run: x.dataset.resume } })), x)));
  $$("[data-metrics]").forEach((x) => (x.onclick = () => guard(async () => follow(await api("/api/bench/metrics", { method: "POST", json: { run: x.dataset.metrics } })), x)));
  $$("[data-open]").forEach((x) => (x.onclick = () => { B.run = x.dataset.open; B.tab = "ciega"; renderBench(); }));
  api("/api/tasks").then((ts) => { const a = ts.find((t) => ["bench", "metrics"].includes(t.kind) && ["running", "queued"].includes(t.state)); if (a) follow(a); });
}

async function benchBlind(b) {
  if (!b.runs.length) { $("#btab").innerHTML = '<div class="card empty">Primero ejecuta una evaluación.</div>'; return; }
  $("#btab").innerHTML = `<section class="card stack"><div class="row"><div><label>Evaluación</label><select id="brun">${b.runs.map((r) => `<option ${r.id === B.run ? "selected" : ""}>${esc(r.id)}</option>`).join("")}</select></div>
    <div><label>Tu nombre (evaluador)</label><input type="text" id="rater" value="${esc(B.rater)}" placeholder="p. ej. Ana"></div><button id="startb" class="primary" style="align-self:flex-end">Empezar</button></div>
    <p class="small muted">No verás qué motor generó cada vídeo. Puntúa de 1 (muy mal) a 5 (excelente). El orden es aleatorio y distinto para cada persona.</p><div id="bq"></div></section>`;
  $("#startb").onclick = () => guard(async () => {
    B.run = $("#brun").value; B.rater = $("#rater").value.trim(); localStorage.setItem("ascv2_rater", B.rater);
    const q = await api(`/api/bench/blind?run=${encodeURIComponent(B.run)}&rater=${encodeURIComponent(B.rater)}`);
    let i = q.findIndex((x) => !x.rated); if (i < 0) i = 0;
    const show = () => {
      const it = q[i]; const done = q.filter((x) => x.rated).length;
      const sc = { a: 0, q: 0 };
      $("#bq").innerHTML = `<div class="row between small"><span>Vídeo ${i + 1} de ${q.length} · <b>${done}</b> puntuados</span><span class="mono faint">${esc(it.anon)}</span></div>${barHtml((100 * done) / q.length)}
        <div class="grid two" style="margin-top:12px"><div class="stack"><img src="${esc(it.image_url)}" style="width:100%;border-radius:10px" alt="Imagen de entrada"><div class="note small"><b>Texto pedido:</b> ${esc(it.prompt)}</div></div>
        <div class="stack"><video class="player" src="${esc(it.video_url)}" controls autoplay loop muted playsinline></video>
          <div><label>¿Hace lo que pide el texto?</label><div class="rate" data-k="a">${[1, 2, 3, 4, 5].map((n) => `<button data-v="${n}">${n}</button>`).join("")}</div></div>
          <div><label>Calidad visual (artefactos, manos y caras, bandas)</label><div class="rate" data-k="q">${[1, 2, 3, 4, 5].map((n) => `<button data-v="${n}">${n}</button>`).join("")}</div></div>
          <input type="text" id="bnotes" placeholder="Notas (opcional)">
          <div class="row"><button id="prev" class="ghost">← Anterior</button><button id="save" class="primary" disabled>Guardar y siguiente →</button></div></div></div>`;
      $$(".rate").forEach((r) => $$("button", r).forEach((bt) => (bt.onclick = () => { sc[r.dataset.k] = +bt.dataset.v; $$("button", r).forEach((x) => x.classList.toggle("on", x === bt)); $("#save").disabled = !(sc.a && sc.q); })));
      $("#prev").onclick = () => { i = Math.max(0, i - 1); show(); };
      $("#save").onclick = (ev) => guard(async () => { await api("/api/bench/rate", { method: "POST", json: { run: B.run, rater: B.rater, anon: it.anon, adherence: sc.a, quality: sc.q, notes: $("#bnotes").value } }); it.rated = true; i = (i + 1) % q.length; if (q.every((x) => x.rated)) toast("¡Has puntuado todos los vídeos!", "ok"); show(); }, ev.target);
    };
    if (!q.length) { $("#bq").innerHTML = '<p class="muted">Esta evaluación aún no tiene vídeos.</p>'; return; }
    show();
  });
  if (B.rater) $("#startb").click();
}

async function benchReport(b) {
  if (!b.runs.length) { $("#btab").innerHTML = '<div class="card empty">Primero ejecuta una evaluación.</div>'; return; }
  $("#btab").innerHTML = `<section class="card stack"><div class="row"><select id="rrun" style="max-width:320px">${b.runs.map((r) => `<option ${r.id === B.run ? "selected" : ""}>${esc(r.id)}</option>`).join("")}</select>
    <button id="mk" class="primary">Generar tabla y decisión</button></div><div id="rep"></div></section>`;
  const fmt = (v, n = 3) => (v == null ? "—" : typeof v === "boolean" ? (v ? "sí" : "no") : typeof v === "number" ? v.toFixed(n) : esc(v));
  $("#mk").onclick = (ev) => guard(async () => {
    B.run = $("#rrun").value;
    const r = await api("/api/bench/report", { method: "POST", json: { run: B.run } });
    const cols = [["preset", "Preset"], ["engine", "Motor"], ["ok", "Vídeos"], ["time_mean_s", "Tiempo (s)", 0], ["peak_memory_max_gb", "Pico (GB)", 1], ["swap_increase_max_gb", "Swap (GB)", 1],
      ["pressure_red", "Presión roja"], ["fidelity_dino", "Fid. DINOv2"], ["fidelity_clip", "Fid. CLIP"], ["subject_consistency", "Cons. sujeto"], ["temporal_flickering", "Sin parpadeo"],
      ["dynamic_degree", "Dinámicos", 2], ["blind_adherence", "Ciego texto", 2], ["blind_quality", "Ciego calidad", 2]];
    $("#rep").innerHTML = `<div class="table-wrap"><table><thead><tr>${cols.map((c) => `<th>${c[1]}</th>`).join("")}<th>Excluido</th></tr></thead><tbody>
      ${r.rows.map((row) => `<tr>${cols.map(([k, , n]) => `<td>${k === "preset" ? esc(presetTxt[row[k]] || row[k]) : fmt(row[k], n ?? 3)}</td>`).join("")}<td class="small">${esc(row.excluded.join("; ") || "no")}</td></tr>`).join("")}</tbody></table></div>
      <h3>Decisión</h3><ul>${Object.entries(r.decision).map(([p, d]) => `<li><b>${esc(presetTxt[p] || p)}:</b> ${esc(d.engine || "ninguno")} — ${esc(d.reason)}${d.provisional ? ' <span class="pill warn">provisional</span>' : ""}</li>`).join("")}</ul>
      <div class="row"><button class="primary" id="apply">Usar como motores por defecto</button><a class="btn ghost" href="${esc(r.md_url)}" target="_blank">Informe .md</a><a class="btn ghost" href="${esc(r.csv_url)}" download>Tabla .csv</a></div>`;
    $("#apply").onclick = (e2) => guard(async () => { const x = await api("/api/bench/report", { method: "POST", json: { run: B.run, apply: true } }); toast(`Por defecto: borrador = ${x.defaults.draft}, final = ${x.defaults.final}`, "ok"); }, e2.target);
  }, ev.target);
}

// =====================================================================
// COLA (2.1)
// =====================================================================
async function renderQueue() {
  view.innerHTML = `<div class="row between"><h1>Cola de trabajos</h1><a class="btn primary" href="#/estudio">＋ Preparar otro proyecto</a></div>
    <p class="muted">Los vídeos, voces y pruebas se hacen <b>de uno en uno</b>, porque comparten la memoria del Mac. Entre un trabajo y el siguiente ASCV2 comprueba que el anterior ha terminado y <b>espera a que la memoria se libere</b> (presión verde). Puedes reordenar los que esperan o cancelarlos.</p>
    <div class="grid two"><section class="card stack"><h2>En marcha</h2><div id="qrun"></div><h2 style="margin-top:14px">En espera</h2><div id="qwait"></div></section>
    <section class="card stack"><h2>Terminados hace poco</h2><div id="qdone"></div></section></div>`;
  const kindTxt = (t) => t.kind === "voice" ? "🗣 voz" : t.kind === "character" ? "🎭 personaje" : t.kind === "generate" ? ((t.meta || {}).workflow === "flf" ? "🎞 fotograma a fotograma" : "🎬 vídeo") : t.kind;
  const item = (t, i, n) => `<div class="qitem">${i != null ? `<span class="num">${i + 1}</span>` : '<span class="num">▶</span>'}
      ${(t.meta || {}).image_url ? `<img src="${esc(t.meta.image_url)}" alt="">` : '<span></span>'}
      <div><b class="small">${esc(kindTxt(t))}</b> · <span class="small">${esc((t.meta || {}).prompt || t.title)}</span>
        <div class="small faint">${esc((t.meta || {}).engine || "")}${(t.meta || {}).audio ? " · 🔊 audio" : ""}${(t.meta || {}).subtitles ? " · 💬 subtítulos" : ""}${(t.meta || {}).save_to === "propia" ? " · 📁 mi carpeta" : ""}</div>
        ${t.state === "running" ? `${barHtml(t.progress.total ? (100 * t.progress.step) / t.progress.total : 0, !t.progress.total)}<div class="small muted">${esc(t.message || t.progress.line || "")}</div>` : ""}</div>
      <div class="row" style="gap:4px">${t.state === "queued" ? `<button class="small ghost" data-mv="first" data-id="${t.id}" ${i === 0 ? "disabled" : ""} title="Poner el primero">⤒</button><button class="small ghost" data-mv="up" data-id="${t.id}" ${i === 0 ? "disabled" : ""} title="Subir">↑</button><button class="small ghost" data-mv="down" data-id="${t.id}" ${i === n - 1 ? "disabled" : ""} title="Bajar">↓</button>` : ""}
        <button class="small danger" data-qcancel="${t.id}">Cancelar</button></div></div>`;
  const draw = (q) => {
    if (!$("#qrun")) return false;
    $("#qrun").innerHTML = q.running.map((t) => item(t, null)).join("") || '<p class="muted">Nada en marcha.</p>';
    $("#qwait").innerHTML = q.waiting.map((t, i) => item(t, i, q.waiting.length)).join("") || '<p class="muted">No hay trabajos esperando. Desde el Estudio pulsa <b>＋ Añadir a la cola</b> para encadenar proyectos.</p>';
    $("#qdone").innerHTML = q.recent.map((t) => `<div class="qitem" style="grid-template-columns:72px 1fr auto">${(t.meta || {}).image_url ? `<img src="${esc(t.meta.image_url)}" alt="">` : "<span></span>"}
      <div class="small"><b>${esc(kindTxt(t))}</b> · ${esc((t.meta || {}).prompt || t.title)}<div class="faint">${t.state === "done" ? "✓ terminado" : t.state === "error" ? "✗ " + esc(t.error || "error") : "cancelado"} · ${secs((t.finished_at || 0) - (t.started_at || t.finished_at || 0))}</div></div>
      ${t.kind === "generate" && t.state === "done" ? '<a class="btn small" href="#/proyectos">Ver</a>' : "<span></span>"}</div>`).join("") || '<p class="muted">Todavía nada.</p>';
    $$("[data-mv]").forEach((b) => (b.onclick = () => guard(async () => draw(await api(`/api/queue/${b.dataset.id}/move`, { method: "POST", json: { where: b.dataset.mv } }))), b));
    $$("[data-qcancel]").forEach((b) => (b.onclick = () => { if (confirm("¿Cancelar este trabajo?")) guard(async () => { await api(`/api/tasks/${b.dataset.qcancel}/cancel`, { method: "POST" }); draw(await api("/api/queue")); refreshIndicator(); }, b); }));
    return true;
  };
  const loop = async () => { const q = await api("/api/queue").catch(() => null); if (q && draw(q)) pollers.set("queue", setTimeout(loop, 1500)); };
  await loop();
}

// =====================================================================
// VOCES (2.1)
// =====================================================================
const VZ = { rec: null, chunks: [], blob: null, task: null };
async function renderVoices() {
  const vd = await voicesData(true);
  const m = vd.models;
  const saved = vd.voices.filter((v) => !v.draft), drafts = vd.voices.filter((v) => v.draft);
  const need = ["tts-clone", "tts-design", "stt-whisper"].filter((x) => !m[x]);
  const card = (v) => `<div class="voice ${v.draft ? "sel" : ""}"><div class="row between"><b>${esc(v.name)}</b><span class="pill">${v.lang === "es" ? "ES" : "EN"} · ${esc(v.gender || "—")}</span></div>
      <div class="small muted">${esc(v.kind)}${v.ref_seconds ? ` · referencia de ${fmtNum(v.ref_seconds)} s` : ""}${v.draft ? " · <b>sin guardar</b>" : ""}</div>
      <audio controls preload="none" src="${esc(v.preview_url || v.ref_url)}"></audio>
      <div class="small faint" title="${esc(v.ref_text)}">«${esc((v.ref_text || "").slice(0, 90))}${(v.ref_text || "").length > 90 ? "…" : ""}»</div>
      <div class="row" style="gap:6px">${v.draft ? `<button class="small primary" data-keep="${v.id}">Guardar</button><button class="small" data-redo="${esc(v.preset || "")}" data-rid="${v.id}">↻ Volver a crear</button><button class="small ghost" data-vdel="${v.id}">Descartar</button>`
        : `<button class="small" data-try="${v.id}" ${m["tts-clone"] ? "" : "disabled"}>▶ Probar con un texto</button><button class="small ghost" data-ren="${v.id}">Renombrar</button><button class="small danger" data-vdel="${v.id}">Borrar</button>`}</div></div>`;
  view.innerHTML = `<h1>Voces</h1>
    <p class="muted">Clona tu voz (o la de alguien que te dé permiso) o crea voces predefinidas en <b>español de España</b> e <b>inglés</b>, masculinas y femeninas. Quedan guardadas en <code>ASCV2/voces/</code> y puedes usarlas para narrar cualquier proyecto del <a href="#/estudio">Estudio</a>. Todo se hace en tu Mac, sin enviar audio a internet.</p>
    ${need.length ? `<div class="note warn"><b>Modelos de voz pendientes:</b> ${need.map((x) => ({ "tts-clone": "Qwen3-TTS Base (clonar y narrar, 3,1 GB)", "tts-design": "Qwen3-TTS VoiceDesign (voces predefinidas, 3,1 GB)", "stt-whisper": "Whisper large-v3-turbo (transcripción y subtítulos, 1,6 GB)" }[x])).join(" · ")}
      <div class="row" style="margin-top:8px"><button class="primary" id="dlvoices">Descargar ${need.length === 3 ? "los 3 modelos (≈7,8 GB)" : "lo que falta"}</button><span class="small muted">Licencias Apache-2.0 (Qwen3-TTS) y MIT (Whisper): uso comercial permitido. Se descargan una vez.</span></div></div>` : ""}
    <div id="vtask"></div>
    <div class="grid two">
      <section class="card stack"><h2>Mis voces</h2>
        ${drafts.length ? `<div class="note small">Voces recién creadas: escúchalas y pulsa <b>Guardar</b> o <b>↻ Volver a crear</b> (cada creación sale un poco distinta).</div><div class="voices">${drafts.map(card).join("")}</div>` : ""}
        ${saved.length ? `<div class="voices">${saved.map(card).join("")}</div>` : '<p class="muted">Aún no tienes voces guardadas.</p>'}</section>
      <section class="card stack"><h2>Clonar una voz</h2>
        <p class="small muted">Graba o sube <b>8–15 s</b> de una sola persona hablando con naturalidad, sin música ni eco. Mínimo 3 s; se usan hasta 20 s.</p>
        <div class="grid pair"><div><label>Nombre</label><input id="cname" placeholder="Ej.: Mi voz" maxlength="60"></div>
          <div><label>Idioma</label><select id="clang"><option value="es">Español</option><option value="en">Inglés</option></select></div></div>
        <div><label>Género (para organizarlas)</label><select id="cgender"><option value="">—</option><option>femenina</option><option>masculina</option></select></div>
        <div class="row"><button id="recbtn" class="rec"><span class="dot" id="recdot"></span> <span id="reclbl">Grabar con el micrófono</span></button><span class="small muted">o</span>
          <button class="ghost" id="cpick">Subir un audio…</button><input type="file" id="cfile" accept="audio/*,.m4a,.aiff" hidden><span class="small" id="csrc"></span></div>
        <div id="cprev"></div>
        <div><label>Lo que se dice en la grabación <span class="faint">(opcional si tienes Whisper: se transcribe solo)</span></label><textarea id="ctext" placeholder="Escribe exactamente lo que dices en la grabación"></textarea>
          <p class="help">Lee por ejemplo: «Hola, me llamo… Hoy os voy a enseñar cómo una foto se convierte en vídeo. Es más fácil de lo que parece, ya veréis.»</p></div>
        <label class="check"><input type="checkbox" id="cconsent"> <span>Confirmo que es mi voz o que tengo <b>permiso expreso</b> de la persona. Entiendo que el audio generado es una <b>voz sintética</b> y que debo indicarlo al publicarlo (Reglamento europeo de IA, art. 50).</span></label>
        <button class="primary" id="cgo" ${m["tts-clone"] ? "" : "disabled"}>Clonar y guardar la voz</button></section></div>
    <section class="card stack" style="margin-top:18px"><h2>Voces predefinidas</h2>
      <p class="small muted">Se crean en tu Mac con Qwen3-TTS VoiceDesign a partir de una descripción (edad, género, acento, timbre). Escucha, vuelve a crearla si quieres otra variante y pulsa <b>Guardar</b>. ${m["tts-design"] ? "" : "<b>Necesitas el modelo VoiceDesign.</b>"}</p>
      <div class="voices">${vd.presets.map((p) => `<div class="voice"><div class="row between"><b>${esc(p.name)}</b><span class="pill">${p.lang === "es" ? "ES" : "EN"} · ${esc(p.gender)}</span></div>
        <div class="small muted">${esc(p.accent)} · ${esc(p.age)} años</div><div class="small">${esc(p.use)}</div>
        <button class="small" data-design="${esc(p.id)}" ${m["tts-design"] ? "" : "disabled"}>Crear esta voz</button></div>`).join("")}</div>
      <details><summary><b>Diseñar una voz a medida</b></summary><div class="stack" style="margin-top:10px">
        <div class="grid pair"><div><label>Nombre</label><input id="dname" maxlength="60" placeholder="Ej.: Presentadora"></div><div><label>Idioma</label><select id="dlang"><option value="es">Español</option><option value="en">Inglés</option></select></div></div>
        <div><label>Descripción de la voz (mejor en inglés)</label><textarea id="dinst" placeholder="A calm female voice in her forties, native Castilian Spanish speaker from Spain, low pitch, warm and slow, like a spa presenter."></textarea></div>
        <button id="dgo" ${m["tts-design"] ? "" : "disabled"}>Crear</button></div></details></section>`;

  const runTask = (t, okMsg) => {
    $("#vtask").innerHTML = `<div class="note">⏳ ${esc(t.title)}… <span id="vtmsg" class="small muted"></span>${barHtml(0, true)}</div>`;
    pollTask(t.id, (x) => {
      if (!$("#vtask")) return;
      $("#vtmsg") && ($("#vtmsg").textContent = x.message || (x.state === "queued" ? "esperando en la cola" : ""));
      if (x.state === "done") { toast(okMsg, "ok"); renderVoices(); }
      if (x.state === "error") $("#vtask").innerHTML = `<div class="note err">${esc(x.error)}</div>`;
    });
  };
  $("#dlvoices")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: need } }); toast("Descarga iniciada: síguela en el Gestor de modelos", "ok"); ev.target.disabled = true; }, ev.target));
  $$("[data-design]").forEach((b) => (b.onclick = () => guard(async () => runTask(await api("/api/voices/design", { method: "POST", json: { preset: b.dataset.design } }), "Voz creada: escúchala y guárdala"), b)));
  $$("[data-redo]").forEach((b) => (b.onclick = () => guard(async () => {
    const v = vd.voices.find((x) => x.id === b.dataset.rid);
    const body = b.dataset.redo ? { preset: b.dataset.redo, replace: v.id } : { instruct: v.instruct, name: v.name, lang: v.lang, gender: v.gender, replace: v.id };
    runTask(await api("/api/voices/design", { method: "POST", json: body }), "Nueva variante lista");
  }, b)));
  $$("[data-keep]").forEach((b) => (b.onclick = () => guard(async () => { await api(`/api/voices/${b.dataset.keep}/keep`, { method: "POST" }); toast("Voz guardada", "ok"); renderVoices(); }, b)));
  $$("[data-vdel]").forEach((b) => (b.onclick = () => { if (confirm("¿Borrar esta voz?")) guard(async () => { await api(`/api/voices/${b.dataset.vdel}`, { method: "DELETE" }); renderVoices(); }, b); }));
  $$("[data-ren]").forEach((b) => (b.onclick = () => { const n = prompt("Nuevo nombre"); if (n) guard(async () => { await api(`/api/voices/${b.dataset.ren}/rename`, { method: "POST", json: { name: n } }); renderVoices(); }, b); }));
  $$("[data-try]").forEach((b) => (b.onclick = () => { const txt = prompt("Texto de prueba", "Hola, esta es una prueba de mi voz para los vídeos de la clínica."); if (txt) guard(async () => runTask(await api(`/api/voices/${b.dataset.try}/preview`, { method: "POST", json: { text: txt } }), "Prueba lista: pulsa ▶ en la tarjeta"), b); }));
  $("#dgo")?.addEventListener("click", (ev) => guard(async () => {
    if (!$("#dinst").value.trim()) throw new Error("Describe la voz");
    runTask(await api("/api/voices/design", { method: "POST", json: { instruct: $("#dinst").value, name: $("#dname").value || "Voz a medida", lang: $("#dlang").value } }), "Voz creada: escúchala y guárdala");
  }, ev.target));
  // origen de la grabación: micrófono o fichero
  const setSrc = (blob, name) => { VZ.blob = blob; VZ.name = name; $("#csrc").textContent = name; $("#cprev").innerHTML = `<audio controls src="${URL.createObjectURL(blob)}" style="width:100%"></audio>`; };
  $("#cpick").onclick = () => $("#cfile").click();
  $("#cfile").onchange = () => { const f = $("#cfile").files[0]; if (f) setSrc(f, f.name); };
  $("#recbtn").onclick = () => guard(async () => {
    if (VZ.rec && VZ.rec.state === "recording") { VZ.rec.stop(); return; }
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Este navegador no permite grabar: sube un audio");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    VZ.chunks = []; VZ.rec = new MediaRecorder(stream);
    VZ.rec.ondataavailable = (e) => VZ.chunks.push(e.data);
    VZ.rec.onstop = () => { stream.getTracks().forEach((t) => t.stop()); const type = VZ.rec.mimeType || "audio/webm"; setSrc(new Blob(VZ.chunks, { type }), `grabacion.${type.includes("mp4") ? "m4a" : "webm"}`); $("#recdot").classList.remove("on"); $("#reclbl").textContent = "Grabar de nuevo"; clearTimeout(VZ.t); };
    VZ.rec.start(); $("#recdot").classList.add("on"); $("#reclbl").textContent = "Detener (máx. 20 s)";
    VZ.t = setTimeout(() => VZ.rec.state === "recording" && VZ.rec.stop(), 20000);
  });
  $("#cgo").onclick = (ev) => guard(async () => {
    if (!VZ.blob) throw new Error("Graba o sube primero un audio");
    if (!$("#cconsent").checked) throw new Error("Confirma que tienes permiso para clonar esta voz");
    const fd = new FormData();
    fd.append("file", VZ.blob, VZ.name || "grabacion.webm"); fd.append("name", $("#cname").value || "Mi voz");
    fd.append("lang", $("#clang").value); fd.append("gender", $("#cgender").value); fd.append("ref_text", $("#ctext").value); fd.append("consent", "1");
    runTask(await api("/api/voices/clone", { method: "POST", form: fd }), "Voz clonada y guardada");
    VZ.blob = null;
  }, ev.target);
}

// =====================================================================
// AJUSTES (2.1): carpeta de proyectos, preferencias, actualizar y cerrar
// =====================================================================
async function renderSettings() {
  const st = S.status; const pd = await api("/api/settings/projects");
  view.innerHTML = `<h1>Ajustes</h1><div class="grid two">
    <section class="card stack"><h2>📁 Dónde se guardan los proyectos</h2>
      <div class="seg"><button data-loc="predeterminada" class="${pd.location === "predeterminada" ? "on" : ""}">Carpeta predeterminada</button><button data-loc="propia" class="${pd.location === "propia" ? "on" : ""}" ${pd.custom ? "" : "disabled"}>Mi carpeta</button></div>
      <dl class="kv"><dt>Predeterminada</dt><dd class="mono small">${esc(pd.default)}</dd>
        <dt>Mi carpeta</dt><dd class="mono small">${pd.custom ? esc(pd.custom) + (pd.custom_available ? ' <span class="pill ok">disponible</span>' : ' <span class="pill warn">no disponible</span>') : '<span class="faint">sin elegir</span>'}</dd></dl>
      <div class="row">${st.is_mac ? '<button id="pickdir">Elegir carpeta…</button>' : ""}<input id="dirpath" placeholder="/Volumes/Proyectos/Videos" style="max-width:340px" value="${esc(pd.custom || "")}"><button id="savedir">Usar esta carpeta</button>
        ${pd.custom ? '<button class="ghost" id="cleardir">Quitar</button>' : ""}</div>
      <p class="help">La ubicación elegida es la que usa el Estudio por defecto; en cada proyecto puedes cambiarla (“Guardar este proyecto en”). Los vídeos ya creados no se mueven: la pestaña Proyectos muestra los de las dos carpetas. Si tu carpeta está en otro disco y lo desconectas, ASCV2 te avisa en vez de guardar en otro sitio.</p></section>
    <section class="card stack"><h2>⬆ Actualizar ASCV2</h2>
      <p>Versión instalada: <b>${esc(st.version)}</b></p>
      <p class="small muted">Descarga el ZIP de la nueva versión (de Drive o GitHub) y elígelo aquí. ASCV2 comprueba que es una versión correcta y más nueva, la prepara y, al pulsar <b>Instalar</b>, se cierra, se actualiza solo conservando modelos, proyectos, voces y ajustes, y se vuelve a abrir.</p>
      <div class="row"><button class="primary" id="updpick">Elegir el ZIP…</button><input type="file" id="updfile" accept=".zip,application/zip" hidden><span id="updmsg" class="small"></span></div>
      <div id="updinfo"></div></section>
    <section class="card stack"><h2>Preferencias</h2>
      <dl class="kv"><dt>Carpeta de ASCV2</dt><dd class="mono small">${esc(st.root)}</dd>
        <dt>Motores por defecto</dt><dd>Borrador: ${esc(st.config.defaults.draft)} · Final: ${esc(st.config.defaults.final)} <span class="faint">(${esc(st.config.defaults_source)})</span></dd></dl>
      <div><label>Semilla</label><select id="seedpol"><option value="random" ${st.config.seed_policy === "random" ? "selected" : ""}>Aleatoria en cada vídeo</option><option value="fixed" ${st.config.seed_policy === "fixed" ? "selected" : ""}>Fija</option></select></div>
      <div><label>Semilla fija</label><input type="number" id="fixedseed" value="${esc(st.config.fixed_seed)}"></div>
      <label class="check"><input type="checkbox" id="enhdef" ${st.config.prompt_enhance ? "checked" : ""}> <span>Mejorar el texto al generar (por defecto)</span></label>
      <div><label>Idioma del texto mejorado (por defecto)</label><select id="enhlang"><option value="en" ${st.config.enhance_lang !== "es" ? "selected" : ""}>Inglés (recomendado)</option><option value="es" ${st.config.enhance_lang === "es" ? "selected" : ""}>Español</option></select></div>
      <button id="savecfg">Guardar preferencias</button></section>
    <section class="card stack"><h2>Cerrar</h2>
      <div class="note warn">Antes de desconectar el disco, cierra ASCV2 y expúlsalo desde el Finder.</div>
      <button class="danger" id="quit">Cerrar ASCV2</button>
      <p class="small muted">Para volver a abrirlo: icono <b>ASCV2</b> del Dock, Launchpad o Aplicaciones.</p></section></div>`;
  const setDir = (body) => guard(async () => { await api("/api/settings/projects", { method: "POST", json: body }); toast("Guardado", "ok"); await refreshStatus(); renderSettings(); });
  $$("[data-loc]").forEach((b) => (b.onclick = () => setDir({ location: b.dataset.loc })));
  $("#savedir").onclick = () => setDir({ custom: $("#dirpath").value.trim(), location: "propia" });
  $("#cleardir")?.addEventListener("click", () => setDir({ custom: "" }));
  $("#pickdir")?.addEventListener("click", (ev) => guard(async () => { const r = await api("/api/settings/choose-folder", { method: "POST" }); if (r.path) { $("#dirpath").value = r.path; setDir({ custom: r.path, location: "propia" }); } }, ev.target));
  $("#savecfg").onclick = (ev) => guard(async () => { await api("/api/config", { method: "POST", json: { seed_policy: $("#seedpol").value, fixed_seed: +$("#fixedseed").value, prompt_enhance: $("#enhdef").checked, enhance_lang: $("#enhlang").value } }); await refreshStatus(); toast("Guardado", "ok"); }, ev.target);
  $("#updpick").onclick = () => $("#updfile").click();
  $("#updfile").onchange = () => guard(async () => {
    const f = $("#updfile").files[0]; if (!f) return;
    $("#updmsg").textContent = "Comprobando el ZIP…";
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/update/upload", { method: "POST", form: fd });
      $("#updmsg").textContent = "";
      $("#updinfo").innerHTML = `<div class="note ${r.newer ? "" : "warn"}">${r.newer ? `✓ ZIP correcto: versión <b>${esc(r.version)}</b> (tienes la ${esc(r.current)}).` : `Este ZIP es de la <b>misma versión</b> (${esc(r.version)}): instalarlo repara la instalación.`}
        <div class="row" style="margin-top:10px"><button class="primary" id="updgo">${r.newer ? "Instalar la versión " + esc(r.version) : "Reparar"}</button><span class="small muted">Se abrirá una ventana de Terminal con el progreso. No la cierres hasta que termine.</span></div></div>`;
      $("#updgo").onclick = (ev) => guard(async () => {
        if (!confirm("ASCV2 se cerrará, se actualizará y se volverá a abrir. ¿Continuar?")) return;
        const a = await api("/api/update/apply", { method: "POST" });
        document.body.innerHTML = `<div class="view"><div class="card empty"><h2>Actualizando ASCV2 a la versión ${esc(a.version || "")}…</h2>
          <p>${a.opened ? "Sigue el progreso en la ventana de Terminal que se acaba de abrir." : "Abre en el Finder <code>" + esc(a.script) + "</code> para terminar."} Cuando termine, ASCV2 se abrirá solo en una pestaña nueva y podrás cerrar esta.</p></div></div>`;
      }, ev.target);
    } catch (e) { $("#updmsg").textContent = ""; $("#updinfo").innerHTML = `<div class="note err">${esc(e.message)}</div>`; }
    $("#updfile").value = "";
  });
  $("#quit").onclick = () => { if (confirm("¿Cerrar ASCV2? Se detendrán las tareas en curso.")) api("/api/shutdown", { method: "POST" }).finally(() => { document.body.innerHTML = '<div class="view"><div class="card empty"><h2>ASCV2 se ha cerrado</h2><p>Ya puedes cerrar la ventana de Terminal y expulsar el disco. Para volver, pulsa el icono ASCV2.</p></div></div>'; }); };
}

// =====================================================================
// AYUDA (2.1): una sección por herramienta, extensa e ilustrada
// =====================================================================
const HELP = { idx: null };
async function renderHelp() {
  if (!HELP.idx) HELP.idx = (await api("/api/help")).sections || [];
  const parts = location.hash.replace(/^#\//, "").split("/");
  const sid = HELP.idx.some((x) => x.id === parts[1]) ? parts[1] : (HELP.idx[0] || {}).id;
  const sec = sid ? await api(`/api/help/${sid}`) : { markdown: "# Ayuda\n\nNo se encontró la ayuda." };
  const html = md(sec.markdown);
  const toc = [...sec.markdown.matchAll(/^##\s+(.+)$/gm)].map((m) => m[1]);
  const slug = (t) => "h-" + t.toLowerCase().normalize("NFD").replace(/[^\w\s-]/g, "").trim().replace(/\s+/g, "-");
  view.innerHTML = `<div class="helpwrap"><nav class="helpnav card flat" aria-label="Herramientas">${HELP.idx.map((x) => `<a href="#/ayuda/${esc(x.id)}" class="${x.id === sid ? "on" : ""}">${esc(x.icon || "")} ${esc(x.title)}</a>
      ${x.id === sid && toc.length ? `<div class="toc">${toc.map((t) => `<a href="javascript:void 0" data-goto="${esc(slug(t))}">${esc(t.replace(/[*`]/g, ""))}</a>`).join("")}</div>` : ""}`).join("")}
      <div class="small faint" style="padding:8px 12px">ASCV2 ${esc(S.status.version)} · <a href="#/ajustes">Ajustes</a></div></nav>
    <article class="card mdbody">${html}</article></div>`;
  $$("[data-goto]").forEach((a) => (a.onclick = () => document.getElementById(a.dataset.goto)?.scrollIntoView({ behavior: "smooth", block: "start" })));
  window.scrollTo(0, 0);
}

router();
