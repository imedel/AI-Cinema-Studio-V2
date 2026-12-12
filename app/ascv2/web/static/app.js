// ASCV2 — interfaz web (español, modo oscuro). Sin dependencias externas.

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const view = $("#view");
const S = {
  status: null,
  studio: { preset: "draft", engine: "", upload: null, uploadUrl: null, task: null, result: null },
  flf: { flf: true, preset: "draft", upload: null, uploadUrl: null, endUpload: null, endUrl: null, endStrength: 1.0, task: null, result: null },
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

function barHtml(pct, indet = false) { return `<div class="bar ${indet ? "indeterminate" : ""}"><i style="width:${indet ? 35 : Math.max(0, Math.min(100, pct || 0))}%"></i></div>`; }

async function refreshStatus() { S.status = await api("/api/status"); return S.status; }

async function refreshIndicator() {
  try {
    const st = await api("/api/status");
    S.status = st;
    const el = $("#task-indicator");
    const act = st.active_tasks || [];
    if (act.length) { el.hidden = false; el.textContent = act.length === 1 ? act[0].title : `${act.length} tareas en curso`; }
    else el.hidden = true;
  } catch { /* */ }
}
$("#task-indicator").addEventListener("click", () => (location.hash = "#/modelos"));
setInterval(refreshIndicator, 5000);

// ---------- enrutado ----------
const routes = { asistente: renderWizard, estudio: renderStudio, fotogramas: renderFlf, proyectos: renderProjects, modelos: renderModels, evaluacion: renderBench, ayuda: renderHelp };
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
const resLabel = { smoke: "Baja", draft: "Media", final: "Alta" };
const LTX_MODES = [
  ["", "Destilado (rápido, recomendado)", "8 + 3 pasos fijos. El único modo de LTX-2.3 int4 y el más rápido en 24 GB."],
  ["two-stage", "Dos etapas", "Genera a media resolución y la sube. Algo más de detalle; tarda bastante más."],
  ["one-stage", "Una etapa", "Una sola pasada a la resolución final; permite elegir los pasos."],
  ["two-stages-hq", "Dos etapas HQ", "La máxima calidad de LTX. Muy lento y con más memoria."],
];

function engineKey(ss) { return ss.flf ? "ltx" : (ss.engine || S.status.config.defaults[ss.preset]); }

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
  const resOpts = ["smoke", "draft", "final"].filter((k) => e.presets[k]).map((k) => {
    const p = e.presets[k]; const rec = k === ss.preset;
    return `<option value="${k}" ${(ss.resolution || ss.preset) === k ? "selected" : ""}>${resLabel[k]} · área de ${p.width}×${p.height}${rec ? " (recomendado para este modo)" : ""}</option>`;
  }).join("");
  return `
    <h2>4 · Formato y duración</h2>
    <div><label>Proporción del vídeo</label>
      <div class="aspects" role="radiogroup">${aspects.map(([k, a]) => `<button type="button" class="aspect ${ (ss.aspect || "auto") === k ? "on" : ""}" data-aspect="${esc(k)}" title="${esc(a.help)}">
        <span class="ar" style="${a.ratio ? `aspect-ratio:${a.ratio[0]}/${a.ratio[1]}` : ""}"></span><b>${esc(a.label)}</b></button>`).join("")}</div>
      <p class="small muted" style="margin:6px 0 0">${esc(asp.help)}${asp.networks.length ? `<br><b>Encaja en:</b> ${asp.networks.map(esc).join(" · ")}` : ""}</p></div>
    <div><label for="dur">Duración: <b id="durval">${fmtNum(frames / lim.fps)} s</b> <span class="faint">(${frames} fotogramas a ${lim.fps} fps)</span></label>
      <input type="range" id="dur" min="0" max="${nvals}" step="1" value="${idx}">
      <div class="row between small faint"><span>${fmtNum(lim.min_seconds)} s</span><span>máximo del modelo: ${fmtNum(lim.max_seconds)} s</span></div>
      <p class="small muted" style="margin:4px 0 0">${ss.flf ? "Mínimo 5 s para que la transición entre los dos fotogramas sea natural." : "Desde 3 s."} ${esc(ctr.limits_source || "")}</p>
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
        ${ek === "ltx" ? `<div class="opt"><label for="ltxmode">Modo LTX</label><select id="ltxmode">${LTX_MODES.map(([v, l]) => `<option value="${v}" ${(ss.mode || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select>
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
  $("#dur").oninput = () => { const f = lim.min_frames + (+$("#dur").value) * lim.step; ss.sec = f / lim.fps; $("#durval").textContent = `${fmtNum(f / lim.fps)} s`; $("#durval").nextElementSibling.textContent = `(${f} fotogramas a ${lim.fps} fps)`; estimate(ss); };
  $$("[data-export]").forEach((c) => (c.onchange = () => { ss.exports = $$("[data-export]").filter((x) => x.checked).map((x) => x.dataset.export); }));
  $("#adv").ontoggle = () => (ss.advOpen = $("#adv").open);
  $$("[name=seedmode]").forEach((r) => (r.onchange = () => { ss.seedMode = r.value; $("#seed").disabled = r.value !== "fixed"; }));
  $("#seed").oninput = () => (ss.seed = $("#seed").value);
  $("#res").onchange = () => { ss.resolution = $("#res").value === ss.preset ? null : $("#res").value; estimate(ss); };
  $("#steps")?.addEventListener("input", () => { ss.steps = +$("#steps").value; $("#stepsval").textContent = ss.steps; });
  $("#guide")?.addEventListener("input", () => { ss.guide = +$("#guide").value; $("#guideval").textContent = fmtNum(ss.guide); });
  $("#fit").onchange = () => { ss.fit = $("#fit").value; };
  $("#ltxmode")?.addEventListener("change", () => { ss.mode = $("#ltxmode").value; ss.steps = null; rerender(); });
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
    upload: ss.upload, prompt: ss.prompt || "", preset: ss.preset, engine: ss.flf ? "ltx" : ss.engine,
    aspect: ss.aspect || "auto", resolution: ss.resolution || null, fit_mode: ss.fit || "auto",
    frames: lim && e.presets ? framesFor(ss, e, lim) : null, exports: ss.exports || S.status.config.default_exports || [],
    // -1 = aleatoria explícita (null dejaría que la política global «semilla fija» la sustituyera)
    seed: seedModeOf(ss) === "fixed" ? ss.seed ?? S.status.config.fixed_seed : -1,
    steps: ss.steps ?? null, guide_scale: ss.guide ?? null, negative_prompt: ss.neg || null,
    mode: ek === "ltx" ? ss.mode || null : null, low_ram: ek === "ltx" ? ss.lowRam !== false : null,
    enhance: !!(ss.enhance ?? S.status.config.prompt_enhance),
  };
  if (ss.flf) Object.assign(body, { workflow: "flf", end_upload: ss.endUpload, end_strength: ss.endStrength || 1.0 });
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
    <p class="small muted" id="enhstyle"></p>
    ${en.vlm_installed ? "" : `<div class="note small">Para que la mejora <b>mire tu foto</b> (como los mejoradores oficiales de Wan y LTX), instala el modelo de visión Qwen3-VL-4B (3,1 GB, una vez). <button class="small" id="dl-vlm">Descargar ahora</button></div>`}
    <div id="enhout"></div>`;
}

function wirePrompt(ss) {
  const en = S.status.enhance || {};
  const updStyle = () => {
    const ek = engineKey(ss);
    const style = ss.flf ? "flf" : ek === "ltx" ? ((S.status.engines.ltx?.model || "").startsWith("ltx25") ? "ltx25" : "ltx23") : ($("#prompt").value.trim() ? "wan" : "wan_vacio");
    $("#enhstyle").textContent = `Se adapta al motor: ${(en.styles || {})[style] || style}.`;
  };
  $("#prompt").oninput = () => { ss.prompt = $("#prompt").value; updStyle(); };
  $("#enh").onchange = () => (ss.enhance = $("#enh").checked);
  $$("[data-chip]").forEach((c) => (c.onclick = () => { const t = $("#prompt"); t.value = (t.value.trim() ? t.value.trim().replace(/[.,;]$/, "") + ", " : "") + c.dataset.chip; ss.prompt = t.value; t.focus(); updStyle(); }));
  $("#dl-vlm")?.addEventListener("click", (ev) => guard(async () => { await api("/api/models/download", { method: "POST", json: { ids: ["prompt-vlm"] } }); toast("Descarga del modelo de visión iniciada (Gestor de modelos)", "ok"); ev.target.disabled = true; }, ev.target));
  $("#preview-enh").onclick = (ev) => guard(async () => {
    if (!ss.upload) throw new Error(ss.flf ? "Primero elige los dos fotogramas" : "Primero elige una imagen");
    $("#enhout").innerHTML = '<div class="note small">Mejorando… (la primera vez el modelo tarda en cargar)</div>';
    const r = await api("/api/enhance", { method: "POST", json: { prompt: $("#prompt").value, engine: engineKey(ss), preset: ss.preset, workflow: ss.flf ? "flf" : "i2v", upload: ss.upload, end_upload: ss.flf ? ss.endUpload : null } });
    const how = { vlm: "mirando la foto", llm: "LLM de texto (sin ver la foto)", plantilla: "plantilla" }[r.info.backend] || r.info.backend;
    $("#enhout").innerHTML = `<div class="note small"><b>Texto mejorado</b> <span class="faint">(${esc(how)} · ${esc(r.info.style_label || "")})</span><br><span id="enhtext">${esc(r.prompt)}</span>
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

async function renderStudio() {
  const st = S.status; const ss = S.studio;
  const engs = Object.entries(st.engines).filter(([, e]) => e.available && e.enabled !== false);
  const def = st.config.defaults;
  if (!engs.length) {
    view.innerHTML = `<div class="card empty"><div class="big-ico">🎞️</div><h2>No hay motores instalados</h2>
      <p>Instala un paquete de modelos desde el <a href="#/modelos">Gestor de modelos</a>.</p></div>`; return;
  }
  if (ss.aspect == null) ss.aspect = st.config.default_aspect || "auto";
  const cat = await formatsCatalog();
  const engOpts = `<option value="">Automático (${esc(st.engines[def[ss.preset]]?.label || def[ss.preset])})</option>` +
    engs.map(([k, e]) => `<option value="${k}" ${ss.engine === k ? "selected" : ""}>${esc(e.label)}${e.model ? " · " + esc(e.model) : ""}</option>`).join("");
  view.innerHTML = `<div class="grid two">
    <section class="card stack">
      <h2>1 · Imagen</h2>
      <div class="drop" id="drop" tabindex="0" role="button" aria-label="Elegir imagen">${ss.uploadUrl ? `<img src="${esc(ss.uploadUrl)}" alt="Imagen de entrada">` : '<div><div class="big-ico">🖼️</div><b>Arrastra una foto aquí</b><div class="small muted">o haz clic para elegirla (JPG, PNG, HEIC…)</div></div>'}</div>
      <input type="file" id="file" accept="image/*" hidden>
      ${promptHtml(ss, PROMPT_CHIPS, 2)}
      <h2>3 · Calidad y motor</h2>
      <div class="row"><div class="seg" role="radiogroup">
        <button data-preset="draft" class="${ss.preset === "draft" ? "on" : ""}">⚡ Borrador</button>
        <button data-preset="final" class="${ss.preset === "final" ? "on" : ""}">🎬 Final</button></div>
        <span class="small muted">${esc(st.presets[ss.preset]?.description || "")}</span></div>
      <div><label for="engine">Motor</label><select id="engine">${engOpts}</select><p class="small muted" id="engineinfo" style="margin:6px 0 0"></p></div>
      ${settingsHtml(ss, cat)}
      <button class="big primary" id="go">🎬 Generar vídeo</button>
    </section>
    <section class="card stack" id="out"></section></div>`;

  wireDrop($("#drop"), $("#file"), (f) => guard(async () => { const r = await uploadImage(f); if (r) { ss.upload = r.upload; ss.uploadUrl = r.url; renderStudio(); } }));
  wirePrompt(ss);
  $$("[data-preset]").forEach((b) => (b.onclick = () => { ss.preset = b.dataset.preset; ss.resolution = null; ss.steps = null; ss.guide = null; renderStudio(); }));
  $("#engine").onchange = () => { ss.engine = $("#engine").value; ss.steps = null; ss.guide = null; ss.mode = ""; renderStudio(); };
  const e = st.engines[engineKey(ss)];
  if (e) $("#engineinfo").textContent = `${e.label}${e.model ? " · " + e.model : ""} · ${e.fps} fps · hasta ${fmtNum(e.controls.frames.max_seconds)} s` +
    ((e.capabilities || []).includes("audio") ? " · con sonido" : "") + ".";
  wireSettings(ss, renderStudio);
  $("#go").onclick = (ev) => guard(async () => {
    ss.prompt = $("#prompt").value;
    if (!ss.upload) throw new Error("Primero elige una imagen");
    if (!ss.prompt.trim()) throw new Error("Escribe qué debe pasar en el vídeo");
    const t = await api("/api/generate", { method: "POST", json: settingsBody(ss) });
    ss.task = t.id; ss.result = null; drawOut(ss);
  }, ev.target);
  drawOut(ss);
}

// ---------- Fase 2: Fotograma a fotograma ----------
async function renderFlf() {
  const st = S.status; const ss = S.flf;
  const e = st.engines.ltx; const ready = e && e.available && e.enabled !== false;
  if (ss.aspect == null) ss.aspect = "auto";
  const cat = await formatsCatalog();
  const drop = (id, url, title, hint) => `<div><label>${title}</label><div class="drop" id="${id}" tabindex="0" role="button" aria-label="${esc(title)}">${url ? `<img src="${esc(url)}" alt="${esc(title)}">` : `<div><div class="big-ico">🖼️</div><b>${hint}</b><div class="small muted">arrastra o haz clic</div></div>`}</div><input type="file" id="${id}-f" accept="image/*" hidden></div>`;
  view.innerHTML = `<div class="grid two">
    <section class="card stack">
      <h1 style="margin-bottom:4px">Fotograma a fotograma</h1>
      <p class="muted" style="margin-top:0">Sube la imagen con la que empieza el vídeo y la imagen con la que termina, describe qué pasa entre medias y ASCV2 crea el vídeo que va de una a otra (motor LTX, de 5 a 20 s).</p>
      ${ready ? "" : `<div class="note warn"><b>Necesitas el motor LTX.</b> Es el que sabe ir de un fotograma inicial a uno final. Elige una opción (se descarga una vez y queda en tu disco):
        <div class="row" style="margin-top:8px"><button class="primary" id="dl-ltx23">LTX-2.3 int4 · ≈29 GB · sin cuenta</button>
        <button id="dl-ltx25">LTX-2.5 q8 · ≈75 GB · requiere cuenta de Hugging Face</button></div>
        <p class="small" style="margin:8px 0 0">LTX-2.5 necesita aceptar su licencia en Hugging Face y guardar tu token en el <a href="#/modelos">Gestor de modelos</a>. Cuando termine la descarga, vuelve a esta pestaña.</p></div>`}
      <h2>1 · Los dos fotogramas</h2>
      <div class="grid pair">${drop("d1", ss.uploadUrl, "Fotograma 1 · inicio", "Imagen inicial")}${drop("d2", ss.endUrl, "Fotograma 2 · final", "Imagen final")}</div>
      <div class="row"><button class="small ghost" id="swap" ${ss.upload && ss.endUpload ? "" : "disabled"}>⇄ Intercambiar</button>
        <span class="small muted">Funciona mejor si las dos fotos son de la misma escena o del mismo sujeto. Si tienen distinta proporción, el final se ajusta a la del inicio.</span></div>
      ${promptHtml(ss, FLF_CHIPS, 2)}
      <h2>3 · Calidad y fidelidad</h2>
      <div class="row"><div class="seg" role="radiogroup">
        <button data-preset="draft" class="${ss.preset === "draft" ? "on" : ""}">⚡ Borrador</button>
        <button data-preset="final" class="${ss.preset === "final" ? "on" : ""}">🎬 Final</button></div></div>
      <div><label>¿Cuánto debe parecerse el último fotograma a tu imagen final?</label>
        <div class="seg"><button data-str="1" class="${(ss.endStrength || 1) === 1 ? "on" : ""}">Alta (1,0)</button><button data-str="0.7" class="${ss.endStrength === 0.7 ? "on" : ""}">Media (0,7)</button></div>
        <p class="help">Alta: termina lo más cerca posible de tu imagen final (recomendado). Media: deja al modelo más libertad para que el movimiento sea natural (es el valor que usa Lightricks para inicio/final); el final se parecerá, pero no será idéntico.</p></div>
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
  if (ready) wireSettings(ss, renderFlf);
  $("#go").onclick = (ev) => guard(async () => {
    ss.prompt = $("#prompt").value;
    if (!ss.upload || !ss.endUpload) throw new Error("Sube los dos fotogramas: el inicial y el final");
    if (!ss.prompt.trim()) throw new Error("Describe qué pasa entre los dos fotogramas");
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
      const phase = { env: "Preparando entorno", preprocess: "Preparando imagen", enhance: "Mejorando texto", generate: "Generando", export: "Exportando formatos", done: "Terminado" }[p.phase] || "En cola";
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
  const job = t.job; const v = `/files/${job}/${t.output.file}`;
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
// PROYECTOS
// =====================================================================
async function renderProjects() {
  const [list, cat] = await Promise.all([api("/api/projects"), formatsCatalog()]);
  if (!list.length) { view.innerHTML = `<div class="card empty"><div class="big-ico">📁</div><h2>Aún no hay vídeos</h2><p>Genera el primero en el <a href="#/estudio">Estudio</a>.</p></div>`; return; }
  view.innerHTML = `<div class="row between"><h1>Proyectos</h1><span class="muted small">${list.length} vídeos · ASCV2/projects/</span></div>
    <div class="grid cards">${list.map((p) => `<article class="card vcard">
      <video src="${esc(p.video_url)}" preload="metadata" controls muted playsinline poster="${esc(p.image_url)}"></video>
      <div class="body stack"><div class="prompt">${esc(p.prompt)}</div>
        <div class="row small muted">${p.workflow === "flf" ? '<span class="pill accent">fotograma a fotograma</span>' : ""}<span class="pill">${esc(p.engine)}</span><span class="pill">${esc(presetTxt[p.preset] || p.preset)}</span>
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
  const visible = models.filter((m) => !m.hidden_in_packages || m.installed || ["wan5b-q4-conv", "prompt-llm", "prompt-vlm"].includes(m.id));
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
// AYUDA
// =====================================================================
async function renderHelp() {
  const st = S.status;
  view.innerHTML = `<div class="grid two"><section class="card stack"><h1>Ayuda</h1>
    <h3>Cómo conseguir buenos resultados</h3>
    <ul><li>Describe <b>sujeto + acción + cámara + luz</b>: «la mujer sonríe y gira la cabeza, la cámara se acerca despacio, luz cálida de atardecer».</li>
      <li>Pulsa <b>✨ Mejorar ahora y revisar</b>: reescribe tu idea con las instrucciones oficiales del motor elegido (Wan 2.2 prefiere frases cortas sobre el movimiento; LTX, un párrafo con el sonido). Con el modelo de visión instalado, además <b>mira tu foto</b>.</li>
      <li>Usa <b>Borrador</b> para probar ideas en minutos y <b>Final</b> cuando te guste el resultado. Fija la <b>semilla</b> (Opciones avanzadas) para conservar el movimiento.</li>
      <li><b>Proporción y redes:</b> elige 9:16 para TikTok, Reels y Shorts; 16:9 para YouTube; 4:5 o 1:1 para el muro de Instagram y Facebook. Marca «MP4 · H.264 · Full HD» en <i>Formatos de salida</i> para subirlo directamente.</li>
      <li><b>Duración:</b> Wan genera hasta ≈5 s; LTX hasta 20 s (cuanto más largo, más memoria). Para más: «Continuar desde el último fotograma».</li>
      <li><b>Fotograma a fotograma:</b> sube una foto inicial y otra final de la misma escena y describe qué pasa entre medias (5–20 s, motor LTX).</li></ul>
    <h3>Qué significa cada opción avanzada</h3>
    <ul class="small"><li><b>Semilla:</b> el «azar» de la generación. Misma semilla + mismos ajustes = mismo vídeo.</li>
      <li><b>Pasos:</b> cuántas veces se refina el vídeo. Más = más detalle y más tiempo. FastWan y LTX destilado usan pasos fijos.</li>
      <li><b>Guía (CFG):</b> cuánto obedece al texto. Alto = literal (puede saturar); bajo = natural (puede ignorar partes).</li>
      <li><b>Resolución:</b> píxeles del vídeo. Más = más detalle, tiempo y memoria.</li>
      <li><b>Texto negativo:</b> lo que no quieres ver. Vacío = el oficial del modelo.</li></ul>
    <h3>Si algo va mal</h3>
    <ul><li><b>Va muy lento o el Mac se atasca:</b> cierra otras apps, baja resolución o fotogramas, o usa un modelo q4. En el asistente puedes ampliar la memoria para la GPU.</li>
      <li><b>Error de memoria:</b> el motor se detiene solo; prueba Borrador o LTX con poca RAM.</li>
      <li><b>Cómo se abre ASCV2:</b> doble clic en «Abrir ASCV2» (ventana de Terminal). Deja esa ventana abierta mientras uses ASCV2; si la cierras, ASCV2 se cierra.</li>
      <li><b>Se cortó la descarga:</b> Gestor de modelos → Reanudar. Continúa donde lo dejó.</li></ul>
    <p class="small muted">Documentación completa en <code>ASCV2/app/docs/</code> (Guía de usuario, Arquitectura, Evaluación, Modelos y licencias).</p></section>
    <section class="card stack"><h2>Sistema</h2><dl class="kv"><dt>Versión</dt><dd>${esc(st.version)}</dd><dt>Carpeta</dt><dd class="mono small">${esc(st.root)}</dd>
      <dt>Por defecto</dt><dd>Borrador: ${esc(st.config.defaults.draft)} · Final: ${esc(st.config.defaults.final)} <span class="faint">(${esc(st.config.defaults_source)})</span></dd></dl>
      <div><label>Semilla</label><select id="seedpol"><option value="random" ${st.config.seed_policy === "random" ? "selected" : ""}>Aleatoria en cada vídeo</option><option value="fixed" ${st.config.seed_policy === "fixed" ? "selected" : ""}>Fija</option></select></div>
      <div><label>Semilla fija</label><input type="number" id="fixedseed" value="${esc(st.config.fixed_seed)}"></div>
      <button id="savecfg">Guardar preferencias</button>
      <hr><div class="note warn">Antes de desconectar el disco, cierra ASCV2 y expúlsalo desde el Finder.</div>
      <button class="danger" id="quit">Cerrar ASCV2</button></section></div>`;
  $("#savecfg").onclick = (ev) => guard(async () => { await api("/api/config", { method: "POST", json: { seed_policy: $("#seedpol").value, fixed_seed: +$("#fixedseed").value } }); toast("Guardado", "ok"); }, ev.target);
  $("#quit").onclick = () => { if (confirm("¿Cerrar ASCV2? Se detendrán las tareas en curso.")) api("/api/shutdown", { method: "POST" }).finally(() => { document.body.innerHTML = '<div class="view"><div class="card empty"><h2>ASCV2 se ha cerrado</h2><p>Ya puedes cerrar la ventana de Terminal y expulsar el disco. Para volver, doble clic en «Abrir ASCV2».</p></div></div>'; }); };
}

router();
