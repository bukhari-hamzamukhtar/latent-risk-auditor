// Small shared helpers: DOM building, the API, formatting, road-user classes, severity, tooltips.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** h("div.card#x", {onclick, style, ...}, ...children) builds an element. */
export function h(tag, props, ...kids) {
  const m = /^([a-z0-9]+)?((?:[.#][\w-]+)*)$/i.exec(tag);
  const el = document.createElement((m && m[1]) || "div");
  if (m && m[2]) {
    for (const part of m[2].match(/[.#][\w-]+/g)) {
      if (part[0] === ".") el.classList.add(part.slice(1)); else el.id = part.slice(1);
    }
  }
  if (props && (typeof props !== "object" || props instanceof Node || Array.isArray(props))) { kids.unshift(props); props = null; }
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k === "html") el.innerHTML = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "class") el.className = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  for (const k of kids) {
    if (k == null || k === false) continue;
    if (Array.isArray(k)) add(el, k);
    else el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}

export function icon(name, cls = "") {
  const ns = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(ns, "svg");
  s.setAttribute("class", ("i " + cls).trim());
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(ns, "use");
  u.setAttribute("href", "#i-" + name);
  s.append(u);
  return s;
}

// ---------------------------------------------------------------- the API

const cache = new Map();
export const api = {
  async get(path, { fresh = false } = {}) {
    if (!fresh && cache.has(path)) return cache.get(path);
    const p = fetch(path).then(async (r) => {
      if (r.status === 401) { location.href = "/login"; throw new Error("sign in first"); }
      if (!r.ok) throw new Error(await errText(r));
      return r.json();
    });
    cache.set(path, p);
    p.catch(() => cache.delete(path));
    return p;
  },
  async post(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    if (r.status === 401) { location.href = "/login"; throw new Error("sign in first"); }
    if (!r.ok) throw new Error(await errText(r));
    return r.json();
  },
  forget(prefix) { for (const k of [...cache.keys()]) if (!prefix || k.startsWith(prefix)) cache.delete(k); },
};
async function errText(r) {
  try { const j = await r.json(); return j.detail || r.statusText; } catch (e) { return r.statusText || "request failed"; }
}

// ---------------------------------------------------------------- formatting

const nf0 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 0 });
export const int = (n) => (n == null || !isFinite(n) ? "–" : nf0.format(Math.round(n)));
export const num = (n, d = 1) => (n == null || !isFinite(n) ? "–" : Number(n).toFixed(d));
export const pct = (a, b) => (b ? Math.round((100 * a) / b) + "%" : "–");
export const secs = (s, d = 2) => (s == null || !isFinite(s) ? "–" : Number(s).toFixed(d) + " s");
export function clock(s, withHours) {
  if (s == null || !isFinite(s)) return "–";
  s = Math.max(0, s);
  const hh = Math.floor(s / 3600), mm = Math.floor((s % 3600) / 60), ss = Math.floor(s % 60);
  const two = (v) => String(v).padStart(2, "0");
  return hh || withHours ? `${hh}:${two(mm)}:${two(ss)}` : `${two(mm)}:${two(ss)}`;
}
export function signed(s, d = 1) {
  if (s == null || !isFinite(s)) return "–";
  const v = Number(s).toFixed(d);
  return (s > 0 ? "+" : s < 0 ? "" : "±") + v + " s";
}
export function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------------------------------------------------------------- road users

export const CLS = {
  car: { label: "car", color: "#5b9dff" },
  bus: { label: "bus", color: "#a78bfa" },
  truck: { label: "truck", color: "#22d3ee" },
  motorcycle: { label: "motorcycle", color: "#34d399" },
  bicycle: { label: "cyclist", color: "#4ade80" },
  three_wheeler: { label: "three-wheeler", color: "#fbbf24" },
  pedestrian: { label: "pedestrian", color: "#f1f5f9" },
  other: { label: "other", color: "#94a3b8" },
};
export const clsOf = (c) => CLS[c] || CLS.other;
export const clsLabel = (c) => clsOf(c).label;
export function who(cls, id, { short = false } = {}) {
  const c = clsOf(cls);
  const ic = icon(CLS[cls] ? cls : "other");
  ic.style.color = c.color;
  return h("span.who", ic, short ? h("b", c.label) : [h("b", c.label), " ", h("span.muted.mono", "#" + id)]);
}

export const SEV = {
  3: { name: "critical", word: "within 0.1 s", color: "#ff4d5e" },
  2: { name: "serious", word: "within 0.25 s", color: "#ff8f3f" },
  1: { name: "near miss", word: "within 0.5 s", color: "#ffc94a" },
};
export function sevBadge(e, big = false) {
  return h("span" + (big ? ".badge.s" + e.sev : ".sev.s" + e.sev), secs(e.timing, 2));
}

/** One line saying which change collides, from a near miss as stored in events/<site>.json. */
export function changeText(e) {
  const nameOf = (id) => {
    id = parseInt(id, 10);
    return (id === e.a ? clsLabel(e.ac) : id === e.b ? clsLabel(e.bc) : "road user") + " #" + id;
  };
  if (e.by === "brake" && e.brake != null) {
    return `${nameOf(e.brake_who)} braking ${num(e.brake, 2)} s later`;
  }
  const m = /(\d+)\s+(later|earlier)/.exec(e.shift_who || "");
  if (m) return `${nameOf(m[1])} arriving ${num(e.shift, 2)} s ${m[2]}`;
  return `a change of ${num(e.timing, 2)} s`;
}

export const MECH = {
  "arriving earlier or later": { label: "timing", color: "#6ea8ff" },
  "faster or slower": { label: "speed", color: "#a78bfa" },
  "drifting sideways": { label: "drift", color: "#2dd4bf" },
  "braking later": { label: "braking", color: "#ff8f3f" },
};

// ---------------------------------------------------------------- UI bits

export function toast(msg, kind = "") {
  const t = h("div.toast" + (kind ? "." + kind : ""), icon(kind === "bad" ? "alert" : kind === "good" ? "check" : "info"), h("div", msg));
  $("#toasts").append(t);
  setTimeout(() => t.remove(), kind === "bad" ? 7000 : 3800);
}

const tip = () => $("#tooltip");
export function showTip(x, y, content) {
  const t = tip();
  t.replaceChildren(content);
  t.hidden = false;
  const r = t.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  t.style.left = Math.max(8, left) + "px";
  t.style.top = Math.max(8, top) + "px";
}
export function hideTip() { tip().hidden = true; }
export function tipRows(title, rows) {
  return h("div", h("div.tt-h", title), rows.filter(Boolean).map(([k, v]) => h("div.tt-r", h("span", k), h("b", v))));
}

export function loading(text = "Loading") {
  return h("div.loading", h("div.spinner"), h("div", text));
}
export function errorBox(err) {
  return h("div.page", h("div.error", h("b", "Something went wrong. "), String(err && err.message ? err.message : err)));
}

export function seg(options, value, onChange, cls = "") {
  const el = h("div.seg" + (cls ? "." + cls : ""), { role: "group" });
  for (const [v, label, ic] of options) {
    const b = h("button", { type: "button", "aria-pressed": String(v === value), class: v === value ? "on" : "" }, ic ? icon(ic, "sm") : null, label);
    b.addEventListener("click", () => {
      for (const x of el.children) { x.classList.remove("on"); x.setAttribute("aria-pressed", "false"); }
      b.classList.add("on");
      b.setAttribute("aria-pressed", "true");
      onChange(v);
    });
    el.append(b);
  }
  return el;
}

export function store(key, value) {
  try {
    if (value === undefined) return JSON.parse(localStorage.getItem("lra." + key));
    localStorage.setItem("lra." + key, JSON.stringify(value));
  } catch (e) { return null; }
  return value;
}

/** The list a near miss was opened from, so N and P can walk it. */
export const queue = {
  set(ids, label) { try { sessionStorage.setItem("lra.queue", JSON.stringify({ ids, label })); } catch (e) {} },
  get() { try { return JSON.parse(sessionStorage.getItem("lra.queue")) || { ids: [] }; } catch (e) { return { ids: [] }; } },
};

export function eventHref(e) {
  return `#/event/${encodeURIComponent(e.file)}/${e.a}/${e.b}/${e.t}`;
}
export function idToHref(id) {
  const [f, a, b, t] = id.split("|");
  return `#/event/${encodeURIComponent(f)}/${a}/${b}/${t}`;
}

export function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

/** The real clock time of a moment t seconds into a recording, when the data says when it started:
 *  "08:13:22, Mon 20 Apr 2026", or just the day when only the day is known. null otherwise. */
export function realTime(rec, t, { short = false } = {}) {
  if (!rec || !rec.start) return null;
  const d = new Date(new Date(rec.start).getTime() + (rec.start_has_time ? t * 1000 : 0));
  if (isNaN(d)) return null;
  const day = d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  if (!rec.start_has_time) return day;
  const tm = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return short ? tm : `${tm}, ${day}`;
}
