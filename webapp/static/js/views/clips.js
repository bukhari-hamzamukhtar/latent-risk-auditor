// Clips: every recording that has arrived, and how far the audit has got with it, as an inspector's
// inbox. While an audit runs this page follows it live.

import { h, api, icon, int, num, clock, toast, store } from "../lib.js";

const NAMES = { ind: ["Aachen", "inD drone cameras"], dhatrax: ["Dhaka", "DhaTraX CCTV"], fluid: ["Xuancheng", "FLUID drone flights"],
  pneuma: ["Athens", "pNEUMA drone swarm"], own: ["Pakistan", "own footage"] };
const DS = { ind: "inD", dhatrax: "DhaTraX", fluid: "FLUID", pneuma: "pNEUMA", own: "OWN" };
const STATE = { audited: "audited", replaying: "replaying what-ifs", scanning: "scanning encounters", waiting: "waiting" };
const ORDER = ["ind", "dhatrax", "fluid", "pneuma", "own"];

export async function render(main) {
  const holder = h("div");
  const page = h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Inbox"), h("h1", "Clips received"),
        h("div.sub", "Every recording as it moves through the audit: find every close encounter, search the smallest change that collides, sweep the what-ifs.")),
      h("div.right", h("button.btn", { onclick: refresh }, icon("refresh", "sm"), "Refresh results"))),
    holder);
  main.replaceChildren(page);
  let sites = await api.get("/api/sites");
  const open = store("clipsOpen") || {};

  async function draw() {
    const rows = await api.get("/api/pipeline", { fresh: true });
    const info = {};
    for (const s of sites.sites) for (const r of s.recordings) info[r.file] = { r, s };
    const groups = {};
    for (const r of rows) (groups[r.folder] = groups[r.folder] || []).push(r);
    const keys = Object.keys(groups).sort((a, b) => {
      const busy = (k) => groups[k].some((r) => r.state !== "audited") ? 0 : 1;
      return busy(a) - busy(b) || ORDER.indexOf(a) - ORDER.indexOf(b);
    });
    holder.replaceChildren(...keys.map((k) => {
      const list = groups[k];
      const n = list.filter((r) => r.state === "audited").length;
      const busy = n < list.length;
      const isOpen = open[k] ?? busy;
      const shown = isOpen ? list : list.slice(0, 6);
      const [city, what] = NAMES[k] || [k, ""];
      const near = list.reduce((a, r) => a + (info[r.file]?.r.near || 0), 0);
      return h("section.section",
        h("div.section-h",
          h("h2", city), h("p", `${what} · ${n} of ${list.length} audited${near ? ` · ${int(near)} near misses` : ""}`),
          h("div.right", { style: { gap: "12px" } },
            busy ? h("span.state.replaying", "audit running") : h("span.state.audited", "done"),
            h("div.progress", { style: { width: "180px" } }, h("i", { style: { width: (100 * n) / list.length + "%", background: busy ? "var(--accent)" : "var(--good)" } })))),
        h("div.clipgrid", shown.map((r) => card(r, info[r.file], k))),
        list.length > 6 ? h("div", { style: { marginTop: "10px" } }, h("button.btn.sm.ghost", {
          onclick: () => { open[k] = !isOpen; store("clipsOpen", open); draw(); },
        }, isOpen ? "Show fewer" : `Show all ${list.length}`)) : null);
    }));
    return rows.some((r) => r.state !== "audited");
  }

  function card(r, inf, k) {
    const built = !!inf;
    const bg = inf?.r.bg ? `/bg/${inf.r.bg}_thumb.jpg` : inf?.s.bg ? `/bg/${inf.s.bg}_thumb.jpg` : "";
    const title = inf ? inf.r.name : r.file;
    const el = h(built ? "a.clipcard" : "div.clipcard", built ? { href: "#/clip/" + encodeURIComponent(r.file) } : {},
      h("div.thumb", { style: { backgroundImage: bg ? `url(${bg})` : "" } },
        h("span.state." + r.state, STATE[r.state]),
        built ? h("span.play", icon("play", "sm")) : null),
      h("div.meta",
        h("b", title),
        h("span.muted", inf ? `${inf.s.name}${inf.r.when ? " · " + inf.r.when : ""}` : DS[k] || k),
        h("div.nums", inf ? [h("span", h("b", int(inf.r.near)), " near misses"), h("span", clock(inf.r.duration))]
          : r.state === "audited" ? h("span.muted", "refresh results to watch") : h("span.muted", "in the queue"))));
    return el;
  }

  async function refresh() {
    await api.post("/api/rebuild");
    toast("Reading the latest results…");
    const wait = async () => {
      const st = await api.get("/api/status", { fresh: true });
      if (st.building) return setTimeout(wait, 1200);
      api.forget("/api/sites");
      sites = await api.get("/api/sites");
      draw();
    };
    setTimeout(wait, 800);
  }
  let timer = null;
  const tick = async () => { try { if (await draw()) timer = setTimeout(tick, 6000); } catch (e) { holder.replaceChildren(h("div.error", e.message)); } };
  await tick();
  return () => clearTimeout(timer);
}
