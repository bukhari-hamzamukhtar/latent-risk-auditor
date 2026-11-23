// The app shell: a hash router, the theme switch, result refresh and the shortcut sheet.

import { $, $$, api, toast, errorBox, loading, hideTip } from "./lib.js";

const ROUTES = [
  [/^\/?$/, "overview", () => import("./views/overview.js")],
  [/^\/site\/([^/]+)$/, "overview", () => import("./views/site.js")],
  [/^\/clip\/([^/]+)$/, "live", () => import("./views/clip.js")],
  [/^\/live(?:\/([^/]+))?$/, "live", () => import("./views/live.js")],
  [/^\/event\/([^/]+)\/(\d+)\/(\d+)\/([\d.]+)$/, "review", () => import("./views/event.js")],
  [/^\/review$/, "review", () => import("./views/review.js")],
  [/^\/find$/, "find", () => import("./views/find.js")],
  [/^\/compare(?:\/([^/]+))?$/, "overview", () => import("./views/compare.js")],
  [/^\/incident\/([^/]+)\/(\d+)\/(\d+)\/([\d.]+)$/, "find", () => import("./views/incident.js")],
  [/^\/add$/, "add", () => import("./views/add.js")],
  [/^\/jobs$/, "add", () => import("./views/jobs.js")],
  [/^\/clips$/, "clips", () => import("./views/clips.js")],
  [/^\/whatif(?:\/(site|run)\/([^/]+))?$/, "whatif", () => import("./views/whatif.js")],
  [/^\/about$/, "about", () => import("./views/about.js")],
];

let cleanup = null;
let seq = 0;

async function route() {
  const path = decodeURI(location.hash.replace(/^#/, "") || "/");
  const my = ++seq;
  hideTip();
  if (cleanup) { try { cleanup(); } catch (e) { console.error(e); } cleanup = null; }
  const main = $("#main");
  for (const [re, nav, load] of ROUTES) {
    const m = re.exec(path);
    if (!m) continue;
    $$(".nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === nav));
    main.replaceChildren(loading());
    try {
      const mod = await load();
      if (my !== seq) return;
      const params = m.slice(1).map((p) => (p == null ? p : decodeURIComponent(p)));
      const out = await mod.render(main, ...params);
      if (my !== seq) { if (typeof out === "function") out(); return; }
      cleanup = typeof out === "function" ? out : null;
      if (!history.state || history.state.path !== path) window.scrollTo(0, 0);
    } catch (e) {
      console.error(e);
      if (my === seq) main.replaceChildren(errorBox(e));
    }
    return;
  }
  main.replaceChildren(errorBox("No page at " + path));
}

// ---------------------------------------------------------------- theme
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("lra.theme", t); } catch (e) {}
  $("#btn-theme use").setAttribute("href", t === "dark" ? "#i-sun" : "#i-moon");
}
$("#btn-theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
setTheme(document.documentElement.dataset.theme || "dark");

// ---------------------------------------------------------------- results refresh
async function pollBuild(announce) {
  const btn = $("#btn-refresh"), st = $("#build-state");
  try {
    const s = await api.get("/api/status", { fresh: true });
    btn.classList.toggle("spin", s.building);
    st.hidden = !s.building;
    st.textContent = s.building ? "reading the latest results…" : "";
    if (s.building) return setTimeout(() => pollBuild(true), 1500);
    if (s.error) toast("Refreshing results failed: " + s.error, "bad");
    else if (announce) { api.forget(); toast("Results refreshed (" + s.built + ")", "good"); route(); }
  } catch (e) { /* server restarting */ }
}
$("#btn-refresh").addEventListener("click", async () => {
  await api.post("/api/rebuild");
  setTimeout(() => pollBuild(true), 400);
});

// ---------------------------------------------------------------- shortcuts
const dlg = $("#keys-dialog");
$("#btn-keys").addEventListener("click", () => dlg.showModal());
document.addEventListener("keydown", (e) => {
  if (e.target.closest("input, textarea, select, [contenteditable]")) return;
  if (e.key === "?") { e.preventDefault(); dlg.open ? dlg.close() : dlg.showModal(); }
});

// ---------------------------------------------------------------- teammates' changes
// In the team's shared copy several people work at once. Every 8 s the app asks what has changed
// (a finished audit, a verdict, a what-if) and redraws the page where that is safe: a list or a map,
// nobody typing, no dialog open. A page with a replay, a what-if lab or a form being filled is left
// alone, and a toast says new results are in.
const AUTO = { results: [/^\/?$/, /^\/site\//, /^\/find$/, /^\/compare/], reviews: [/^\/review$/], scenarios: [/^\/whatif$/] };
let seen = null;
async function watchTeam() {
  try {
    const { parts } = await api.get("/api/changes", { fresh: true });
    const changed = seen ? Object.keys(parts).filter((k) => parts[k] !== seen[k]) : [];
    seen = parts;
    if (changed.length) {
      if (changed.includes("results")) api.forget();
      if (changed.includes("reviews")) { api.forget("/api/reviews"); api.forget("/api/handreview"); }
      if (changed.includes("scenarios")) api.forget("/api/scenarios");
      if (changed.includes("cameras")) api.forget("/api/cameras");
      const path = decodeURI(location.hash.replace(/^#/, "") || "/");
      const busy = (document.activeElement && document.activeElement.closest("input, textarea, select, [contenteditable]")) || document.querySelector("dialog[open]");
      const redraw = !busy && changed.some((k) => (AUTO[k] || []).some((re) => re.test(path)));
      if (redraw) {
        const y = window.scrollY;
        await route();
        window.scrollTo(0, y);
      } else if (changed.includes("results")) {
        toast("New results are in from a finished audit. Press refresh to see them.", "good");
      }
    }
  } catch (e) { /* server restarting, or signed out */ }
  setTimeout(watchTeam, 8000);
}

window.addEventListener("hashchange", route);
route();
pollBuild(false);
setTimeout(watchTeam, 8000);
