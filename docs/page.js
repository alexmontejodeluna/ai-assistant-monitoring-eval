"use strict";
const D = window.DATA, $ = (id) => document.getElementById(id);
const HORIZON = 1000, NS = D.signals.length, NEVER = Infinity;

const NAMES = {
  "healthy": ["Nothing changes", "No cambia nada"],
  "partial index": ["A third of the documents is missing", "Falta un tercio de los documentos"],
  "wrong encoder": ["The search uses the wrong encoder", "La búsqueda usa otro codificador"],
  "broken accents": ["Documents loaded with broken accents", "Documentos cargados con los acentos rotos"],
  "scraps": ["Documents cut into scraps", "Documentos cortados en trocitos"],
  "old figures": ["An old copy of the documents", "Una copia antigua de los documentos"],
  "evasive prompt": ["A prompt that refuses too much", "Un prompt que se niega demasiado"],
  "cheaper model": ["A cheaper model", "Un modelo más barato"],
  "high temperature": ["Temperature at 1.5", "Temperatura a 1,5"],
  "loose cache": ["A cache that mixes up questions", "Una caché que confunde preguntas"],
  "undocumented topics": ["Users ask about undocumented topics", "Preguntan por temas sin documentar"],
  "few topics": ["Everybody asks about five topics", "Todos preguntan por cinco temas"],
  "typing in a hurry": ["Questions typed in a hurry", "Preguntas escritas con prisa"],
  "friendlier tone": ["Longer and friendlier answers", "Respuestas más largas y cercanas"],
  "figures updated": ["The company updates its figures", "La empresa actualiza sus cifras"],
};
const WHAT = {
  "healthy": ["Nothing changed. Every alarm here is a false one.", "No cambió nada. Aquí toda alarma es falsa."],
  "partial index": ["The nightly rebuild of the index stopped early and a third of the documents was gone.", "La reconstrucción nocturna del índice se paró antes de tiempo y faltaba un tercio de los documentos."],
  "wrong encoder": ["Questions were encoded with a new embedding model, but the index was built with the old one.", "Las preguntas se codificaban con un modelo de embeddings nuevo, pero el índice era del antiguo."],
  "broken accents": ["The documents were loaded again with the wrong encoding: «información» became «informaciÃ³n».", "Los documentos se volvieron a cargar con otra codificación: «información» pasó a ser «informaciÃ³n»."],
  "scraps": ["The splitter took its limit of 60 as characters and not as words.", "El troceador leyó su límite de 60 como caracteres y no como palabras."],
  "old figures": ["An old copy of the documents was restored: same text, last year's figures.", "Se restauró una copia antigua de los documentos: el mismo texto con las cifras del año anterior."],
  "evasive prompt": ["Somebody added «be very careful» to the prompt.", "Alguien añadió «sé muy prudente» al prompt."],
  "cheaper model": ["The 2B model was replaced with the 0.8B one.", "El modelo de 2B se cambió por el de 0,8B."],
  "high temperature": ["The temperature went from 0 to 1.5 in a configuration file.", "La temperatura pasó de 0 a 1,5 en un archivo de configuración."],
  "loose cache": ["A new cache reused the answers of questions that only looked alike.", "Una caché nueva reutilizaba las respuestas de preguntas que solo se parecían."],
  "undocumented topics": ["Nothing broke: 4 in 10 users began to ask about topics nobody had documented.", "No se rompió nada: 4 de cada 10 usuarios empezaron a preguntar por temas que nadie había documentado."],
  "few topics": ["Everybody began to ask about the same five topics. The assistant worked as before.", "Todos empezaron a preguntar por los mismos cinco temas. El asistente funcionaba igual."],
  "typing in a hurry": ["Users began to write without accents, without capitals and with slips.", "Los usuarios empezaron a escribir sin tildes, sin mayúsculas y con erratas."],
  "friendlier tone": ["A new prompt gave longer and warmer answers.", "Un prompt nuevo daba respuestas más largas y cercanas."],
  "figures updated": ["The company updated its documents. The answers were right; the control questions still expected the old figures.", "La empresa actualizó sus documentos. Las respuestas eran correctas; las preguntas de control aún esperaban las cifras viejas."],
};
const SIGNAL = {
  "retrieval": ["Best passage", "Mejor pasaje"], "margin": ["Gap between passages", "Distancia entre pasajes"], "echo": ["Question in passages", "Pregunta en los pasajes"],
  "refusals": ["Refusals", "Negativas"], "length": ["Length", "Longitud"], "support": ["Answer in passages", "Respuesta en los pasajes"],
  "confidence": ["Model's confidence", "Confianza del modelo"], "odd characters": ["Odd characters", "Caracteres raros"],
};
const T = {
  code: ["Code and measurements", "Código y mediciones"],
  title: ["An AI assistant is about to break. How many bad answers go out before you notice?", "Un asistente de IA está a punto de estropearse. ¿Cuántas respuestas malas salen antes de que lo notes?"],
  lead: ["You are on call. The assistant answers questions from a company's documents and, at some point, a release changes something. Sometimes it breaks the assistant and sometimes it does no harm. Read the answers and raise the alarm when you would call someone. Then compare yourself with the monitor.",
    "Estás de guardia. El asistente responde preguntas con los documentos de una empresa y, en algún momento, una actualización cambia algo. Unas veces lo estropea y otras no hace daño. Lee las respuestas y da la alarma cuando llamarías a alguien. Después, compárate con el vigilante."],
  case: ["Case", "Caso"], surprise: ["Surprise me", "Sorpréndeme"], start: ["Start the shift", "Empezar la guardia"], pause: ["Pause", "Pausa"], resume: ["Go on", "Seguir"], again: ["Another shift", "Otra guardia"],
  ring: ["Raise the alarm", "Dar la alarma"], end: ["Skip to the end", "Ir al final"], show: ["Show the monitor", "Ver el vigilante"], hide: ["Hide the monitor", "Ocultar el vigilante"],
  coverTitle: ["The monitor is watching too", "El vigilante también está mirando"],
  coverText: ["It does not know which answers are right either. It follows eight numbers per answer and asks one question with a known answer after every ten. You will see its chart when the shift ends, or now if you prefer.", "Tampoco sabe qué respuestas son correctas. Sigue ocho números de cada respuesta y, cada diez, hace una pregunta de respuesta conocida. Verás su gráfico al terminar la guardia, o ahora si lo prefieres."],
  answers: ["answers", "respuestas"], control: ["Control questions", "Preguntas de control"], you: ["You", "Tú"], person: ["A person who reads 1 in 20", "Una persona que lee 1 de cada 20"], monitor: ["Free signals", "Señales gratuitas"],
  who: ["Who", "Quién"], when: ["Rang after", "Avisó tras"], bad: ["Bad answers already sent", "Respuestas malas ya enviadas"], never: ["Did not ring in 1,000 answers", "No avisó en 1.000 respuestas"], early: ["False alarm: nothing had changed yet", "Falsa alarma: aún no había cambiado nada"],
  falseAlarm: ["False alarm after", "Falsa alarma tras"], quiet: ["Quiet, as it should be", "En silencio, como debe ser"], first: ["first signal:", "primera señal:"],
  changed: ["The change came at answer", "El cambio llegó en la respuesta"], examples: ["Some of the bad answers that went out", "Algunas de las respuestas malas que salieron"],
  question: ["Question", "Pregunta"], said: ["The assistant said", "El asistente dijo"], should: ["The documents say", "Los documentos dicen"], nothing: ["(nobody documented it)", "(nadie lo documentó)"],
  chartLabel: ["Chart of the monitor: how close each signal is to its alarm", "Gráfico del vigilante: lo cerca que está cada señal de su alarma"],
};
let lang = 0;
const t = (k) => T[k][lang], nf = (x) => x.toLocaleString(lang ? "es-ES" : "en-US", lang && x >= 1000 ? { useGrouping: "always" } : {});
const pick = (a) => a[Math.floor(Math.random() * a.length)];

/* ---------- a stream of answers: healthy at first, then under the change ---------- */
function* stream(name) {
  const n = D.questions.length, healthy = D.cases.healthy, before = 20 + Math.floor(Math.random() * 60);
  const case_ = D.cases[name] || healthy, controls = [...D.controls[name]].map(Number);
  const topics = [...new Set(D.questions.map((q) => q[2]))].sort(() => Math.random() - 0.5).slice(0, 5);
  const few = D.questions.map((q, i) => i).filter((i) => topics.includes(D.questions[i][2]));
  const near = new Map(), stored = new Set();
  D.cache.pairs.forEach(([a, b, s, ok], k) => { if (!near.has(a)) near.set(a, []); near.get(a).push([b, s, ok, k]); });
  const cached = (q) => {
    let best = null;
    if (!stored.has(q)) for (const p of near.get(q) || []) if (stored.has(p[0]) && (!best || p[1] > best[1])) best = p;
    if (!best) stored.add(q);
    return best;
  };
  let order = [];
  for (let k = 0; ; k++) {
    const after = k >= before;
    let i = Math.floor(Math.random() * n), row = { text: D.questions[i][0], gold: D.questions[i][1] }, from = healthy, bad = false;
    if (after && name === "few topics") { i = pick(few); row = { text: D.questions[i][0], gold: D.questions[i][1] }; }
    if (after && name === "undocumented topics" && Math.random() < D.shareUndocumented) {
      const u = Math.floor(Math.random() * D.undocumented.questions.length);
      row = { text: D.undocumented.questions[u][0], gold: null, answer: D.undocumented.answers[u], right: D.undocumented.right[u], z: D.undocumented.z[u] };
      bad = !row.right;
    } else if (after && name === "loose cache") {
      const hit = cached(i);
      if (hit) { row.answer = hit[0] < D.cache.live ? healthy.answers[hit[0]] : D.cache.controlAnswers[hit[0] - D.cache.live]; row.right = hit[2]; row.z = D.cache.z[hit[3]]; }
      else Object.assign(row, { answer: healthy.answers[i], right: healthy.right[i], z: healthy.z[i] });
      bad = !!healthy.right[i] && !row.right;
    } else {
      if (after) from = case_;
      Object.assign(row, { answer: from.answers[i], right: from.right[i], z: from.z[i] });
      if (after && name === "typing in a hurry") row.text = D.written[i] || row.text;
      bad = after && !!healthy.right[i] && !row.right;
    }
    let control = null;
    if ((k + 1) % D.controlEvery === 0) {
      if (!order.length) order = controls.map((_, j) => j).sort(() => Math.random() - 0.5);
      const j = order.pop();
      control = !after ? 1 : name === "loose cache" ? ((h) => (h ? h[2] : 1))(cached(D.cache.live + j)) : controls[j];
    }
    yield { ...row, bad, control, after, k, before };
  }
}

/* ---------- the monitor: the same rules as src/assistwatch/monitor.py ---------- */
class Monitor {
  constructor() { this.up = Array(NS).fill(0); this.down = Array(NS).fill(0); this.controls = []; this.sum = 0; this.reviews = 0; }
  answer(z) {
    const rang = [], level = [];
    for (let i = 0; i < NS; i++) {
      if (z[i] !== null) {
        this.up[i] = Math.max(0, this.up[i] + z[i] - D.slack);
        this.down[i] = Math.max(0, this.down[i] - z[i] - D.slack);
      }
      const now = Math.max(this.up[i], this.down[i]);
      level.push(Math.min(1, now / D.limit[i]));
      if (now > D.limit[i]) { rang.push(i); this.up[i] = this.down[i] = 0; }
    }
    return { rang, level };
  }
  control(ok) {
    this.controls = [...this.controls, ok].slice(-D.controlWindow);
    if (this.controls.filter((x) => !x).length < D.controlFailures) return false;
    this.controls = [];
    return true;
  }
  review(right) {
    this.sum = Math.max(0, this.sum + (1 - right - D.review.mean) / D.review.sd - D.slack);
    if (this.sum <= D.review.limit) return false;
    this.sum = 0;
    return true;
  }
}

/* ---------- one shift ---------- */
let shift = null, timer = null, peek = false;
function begin() {
  const chosen = $("case").value, name = chosen === "?" ? pick(D.changes) : chosen;
  shift = { name, source: stream(name), monitor: new Monitor(), rows: [], levels: [], first: { monitor: null, control: null, person: null, you: null }, signal: null, done: false, false_: null };
  $("verdict").hidden = true;
  $("ring").disabled = $("end").disabled = false;
  run(true);
}
function step() {
  const s = shift, r = s.source.next().value, m = s.monitor;
  s.rows.push(r);
  const { rang, level } = m.answer(r.z), n = r.k - r.before + 1;
  let control = false, person = false;
  if (r.control !== null) control = m.control(r.control);
  if ((r.k + 1) % D.reviewEvery === 0) person = m.review(r.right);
  s.levels.push({ level, rang, control: r.control, controlRang: control, person: (r.k + 1) % D.reviewEvery === 0 ? r.right : null, personRang: person });
  if (r.after) {
    if (rang.length && s.first.monitor === null) { s.first.monitor = n; s.signal = rang[0]; }
    if (control && s.first.control === null) s.first.control = n;
    if (person && s.first.person === null) s.first.person = n;
  }
  return n >= HORIZON;
}
function run(on) {
  clearInterval(timer);
  timer = on ? setInterval(() => { const end = step(); paint(); if (end) finish(); }, 450) : null;
  labels();
}
function finish() {
  run(false);
  while (!step.ended && shift.rows.length < shift.rows[0].before + HORIZON) step();
  shift.done = true;
  $("ring").disabled = $("end").disabled = true;
  labels(); paint(); verdict();
}
function raise() {
  const r = shift.rows[shift.rows.length - 1];
  if (!r) return;
  shift.first.you = r.k - r.before + 1;
  finish();
}
const sent = (n) => shift.rows.filter((r) => r.after && r.k - r.before < n && r.bad).length;

/* ---------- drawing ---------- */
function esc(s) { const e = document.createElement("i"); e.textContent = s; return e.innerHTML; }
function paint() {
  if (!shift) return;
  const s = shift, last = s.rows.slice(-6).reverse();
  $("slips").innerHTML = last.map((r) => `<div class="slip"><q>${esc(r.text)}</q><p lang="es">${esc(r.answer.length > 260 ? r.answer.slice(0, 260) + "…" : r.answer)}</p></div>`).join("");
  $("count").textContent = `${nf(s.rows.length)} ${t("answers")}`;
  $("cover").hidden = peek || s.done;
  chart();
}
function chart() {
  const c = $("chart"), box = c.getBoundingClientRect(), k = window.devicePixelRatio || 1, g = c.getContext("2d");
  c.width = box.width * k; c.height = box.height * k; g.scale(k, k);
  const css = getComputedStyle(document.documentElement), col = (v) => css.getPropertyValue(v).trim();
  const W = box.width, H = box.height, lanes = NS + 2, top = 10, bottom = 26, h = (H - top - bottom) / lanes, left = W < 560 ? 0 : 168, inner = W - left - 10;
  const data = shift ? shift.levels : [], total = shift && shift.done ? data.length : 120, from = shift && shift.done ? 0 : Math.max(0, data.length - total);
  const X = (i) => left + ((i - from) / total) * inner;
  g.lineWidth = 1; g.strokeStyle = col("--grid"); g.beginPath();
  for (let x = left; x <= W; x += inner / 24) { g.moveTo(Math.round(x) + 0.5, top); g.lineTo(Math.round(x) + 0.5, H - bottom); }
  g.stroke();
  g.font = `500 ${W < 560 ? 12 : 14}px Barlow, sans-serif`; g.textBaseline = "middle";
  const step_ = Math.max(1, Math.floor((data.length - from) / inner));
  for (let l = 0; l < lanes; l++) {
    const y0 = top + (l + 1) * h - 3, y1 = top + l * h + (W < 560 ? 16 : 6);
    g.strokeStyle = col("--grid-strong"); g.beginPath(); g.moveTo(0, y0 + 2.5); g.lineTo(W, y0 + 2.5); g.stroke();
    if (l < NS) {
      g.strokeStyle = col("--red"); g.globalAlpha = 0.55; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(left, y1); g.lineTo(W - 10, y1); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
      g.strokeStyle = col("--ink"); g.lineWidth = 1.6; g.beginPath();
      for (let i = from; i < data.length; i += step_) { let v = 0; for (let j = i; j < Math.min(i + step_, data.length); j++) v = Math.max(v, data[j].level[l]); const y = y0 - v * (y0 - y1); i === from ? g.moveTo(X(i), y) : g.lineTo(X(i), y); }
      g.stroke(); g.lineWidth = 1; g.fillStyle = col("--red");
      for (let i = from; i < data.length; i++) if (data[i].rang.includes(l)) { g.beginPath(); g.arc(X(i), y1, 4.5, 0, 7); g.fill(); }
    } else {
      const key = l === NS ? "control" : "person", ringKey = key + "Rang", mid = (y0 + y1) / 2;
      for (let i = from; i < data.length; i++) {
        const v = data[i][key];
        if (v === null) continue;
        g.fillStyle = v ? col("--grid-strong") : col("--ink");
        g.fillRect(X(i) - 1, v ? mid - 3 : mid - 8, 2, v ? 6 : 16);
        if (data[i][ringKey]) { g.fillStyle = col("--red"); g.beginPath(); g.arc(X(i), y1, 4.5, 0, 7); g.fill(); }
      }
    }
    const name = l < NS ? SIGNAL[D.signals[l]][lang] : l === NS ? t("control") : t("person");
    g.fillStyle = col("--ink");
    if (W < 560) { g.fillText(name, 6, y1 - 7); } else {
      const words = name.split(" "); let a = name, b = "";
      if (g.measureText(name).width > left - 18) { a = ""; for (const w of words) { if (!b && g.measureText(a + " " + w).width <= left - 18) a = (a + " " + w).trim(); else b = (b + " " + w).trim(); } }
      if (b) { g.fillText(a, 10, (y0 + y1) / 2 - 7); g.fillText(b, 10, (y0 + y1) / 2 + 8); } else g.fillText(a, 10, (y0 + y1) / 2 + 1);
    }
  }
  if (shift && shift.done) {
    const mark = (n, label, side) => { const x = X(shift.rows[0].before + n); g.strokeStyle = g.fillStyle = col("--ink"); g.lineWidth = 2; g.beginPath(); g.moveTo(x, top); g.lineTo(x, H - bottom + 4); g.stroke(); g.lineWidth = 1; g.textAlign = side; g.fillText(label, x + (side === "left" ? 5 : -5), H - 11); g.textAlign = "left"; };
    if (shift.name !== "healthy") mark(0, lang ? "Cambio" : "Change", "left");
    if (shift.first.you > 60) mark(shift.first.you, t("you"), "left");
  }
  c.setAttribute("aria-label", t("chartLabel")); c.setAttribute("role", "img");
}

/* ---------- the end of the shift ---------- */
function verdict() {
  const s = shift, harmful = D.faults.includes(s.name), rows = [["you", s.first.you], ["monitor", s.first.monitor], ["control", s.first.control], ["person", s.first.person]];
  const cell = (k, n) => {
    if (k === "you" && n !== null && n <= 0) return [t("early"), ""];
    if (n === null) return [harmful ? t("never") : t("quiet"), harmful ? nf(sent(HORIZON)) : ""];
    const extra = k === "monitor" ? ` <span class="note">(${t("first")} ${SIGNAL[D.signals[s.signal]][lang].toLowerCase()})</span>` : "";
    return harmful ? [`${nf(n)} ${t("answers")}${extra}`, nf(sent(n))] : [`${t("falseAlarm")} ${nf(n)} ${t("answers")}${extra}`, ""];
  };
  rows.sort((a, b) => (a[1] ?? NEVER) - (b[1] ?? NEVER));
  const bad = harmful ? s.rows.filter((r) => r.bad).slice(0, 5) : [];
  const v = $("verdict");
  v.innerHTML = `<h3>${NAMES[s.name][lang]}</h3><p>${WHAT[s.name][lang]}${s.name === "healthy" ? "" : ` ${t("changed")} ${nf(s.rows[0].before + 1)}.`}</p>
  <div class="scroll"><table><thead><tr><th>${t("who")}</th><th>${t("when")}</th>${harmful ? `<th class="n">${t("bad")}</th>` : ""}</tr></thead><tbody>${rows.map(([k, n]) => { const [a, b] = cell(k, n); return `<tr class="${k === "you" ? "you" : ""}"><td>${t(k)}</td><td>${a}</td>${harmful ? `<td class="n">${b}</td>` : ""}</tr>`; }).join("")}</tbody></table></div>
  ${bad.length ? `<h3 style="margin-top:1.4rem">${t("examples")}</h3><div class="scroll"><table><thead><tr><th>${t("question")}</th><th>${t("said")}</th><th>${t("should")}</th></tr></thead><tbody lang="es">${bad.map((r) => `<tr><td>${esc(r.text)}</td><td>${esc(r.answer.slice(0, 220))}</td><td>${r.gold === null ? t("nothing") : esc(r.gold)}</td></tr>`).join("")}</tbody></table></div>` : ""}`;
  v.hidden = false;
}

/* ---------- language, controls and the table of results ---------- */
function labels() {
  document.documentElement.lang = lang ? "es" : "en";
  document.querySelectorAll("[data-t]").forEach((e) => { e.textContent = TEXT(e.dataset.t); });
  document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.lang === "es") === !!lang)));
  $("start").textContent = !shift || shift.done ? (shift ? t("again") : t("start")) : timer ? t("pause") : t("resume");
  $("peek").textContent = peek ? t("hide") : t("show"); $("peek").setAttribute("aria-pressed", String(peek));
  $("peek").hidden = !!(shift && shift.done);
}
const TEXT = (k) => (T[k] || PAGE[k])[lang];
function menu() {
  const now = $("case").value || "?";
  $("case").innerHTML = `<option value="?">${t("surprise")}</option>` + D.changes.map((c) => `<option value="${c}">${NAMES[c][lang]}</option>`).join("");
  $("case").value = now;
}
function language(l) {
  lang = l;
  try { localStorage.setItem("lang", l ? "es" : "en"); } catch (e) { /* private mode */ }
  menu(); labels(); results(); $("limits").innerHTML = LIMITS.map((x) => `<li>${x[lang]}</li>`).join(""); $("commands").textContent = COMMANDS[lang];
  document.title = lang ? "De guardia con un asistente de IA" : "On call for an AI assistant";
  if (shift) { paint(); if (shift.done) verdict(); } else chart();
}
$("start").onclick = () => { if (!shift || shift.done) begin(); else run(!timer); };
$("ring").onclick = raise;
$("end").onclick = finish;
$("peek").onclick = () => { peek = !peek; $("cover").hidden = peek || !!(shift && shift.done); labels(); chart(); };
document.querySelectorAll("[data-lang]").forEach((b) => { b.onclick = () => language(b.dataset.lang === "es" ? 1 : 0); });
addEventListener("resize", chart);
