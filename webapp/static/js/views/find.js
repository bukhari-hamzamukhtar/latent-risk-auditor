// Find near misses across every site: by place, road users, how close, which measure missed it.
// For an investigator looking into one kind of incident, or a researcher pulling a sample.

import { h, api, icon, int, secs, clock, num, who, sevBadge, changeText, eventHref, queue, seg, store, CLS } from "../lib.js";

export async function render(main) {
  const sites = (await api.get("/api/sites")).sites;
  const st = store("findState") || { sites: [], cls: [], sev: 0, seen: "", q: "", vru: false };
  const body = h("tbody"), count = h("span.muted"), csv = h("a.btn.sm", { href: "#" }, icon("download", "sm"), "Download these as CSV");
  const siteChips = h("div.chips");
  const clsChips = h("div.chips");

  function query() {
    const p = new URLSearchParams();
    if (st.sites.length) p.set("sites", st.sites.join(","));
    if (st.cls.length) p.set("cls", st.cls.join(","));
    if (st.sev) p.set("sev", st.sev);
    if (st.seen) p.set("seen", st.seen);
    if (st.q) p.set("q", st.q);
    if (st.vru) p.set("vru", "true");
    return p.toString();
  }
  async function run() {
    store("findState", st);
    const qs = query();
    csv.href = "/api/search.csv?" + qs;
    const r = await api.get("/api/search?" + qs + "&limit=400", { fresh: true });
    count.textContent = `${int(r.total)} near miss${r.total === 1 ? "" : "es"}${r.total > r.events.length ? `, the closest ${r.events.length} shown` : ""}`;
    const ids = r.events.map((e) => e.id);
    body.replaceChildren(...r.events.map((e) => h("tr.go", { onclick: () => { queue.set(ids, "search"); location.hash = eventHref(e); } },
      h("td", sevBadge(e)),
      h("td", h("b", e.site_name), h("div.muted", { style: { fontSize: "12px" } }, `${e.city}, ${e.country}`)),
      h("td", h("div", { style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" } }, who(e.ac, e.a), h("span.muted", "&"), who(e.bc, e.b))),
      h("td.dim", changeText(e)),
      h("td.n", secs(e.ttc, 1)), h("td.n", secs(e.pet, 1)),
      h("td", e.seen === "neither" ? h("span.badge.info", "neither") : h("span.muted", e.seen)),
      h("td.dim", e.type || ""), h("td.dim.mono", `${e.file} · ${clock(e.t)}`))));
    if (!r.events.length) body.replaceChildren(h("tr", h("td", { colspan: 9 }, h("div.empty", "Nothing matches. Loosen a filter."))));
  }
  function chips() {
    siteChips.replaceChildren(...sites.map((s) => h("button.chip.click" + (st.sites.includes(s.key) ? ".on" : ""), {
      onclick: () => { st.sites = st.sites.includes(s.key) ? st.sites.filter((k) => k !== s.key) : [...st.sites, s.key]; chips(); run(); },
    }, `${s.name}, ${s.city}`)));
    clsChips.replaceChildren(...Object.entries(CLS).filter(([k]) => k !== "other").map(([k, c]) => h("button.chip.click" + (st.cls.includes(k) ? ".on" : ""), {
      onclick: () => { st.cls = st.cls.includes(k) ? st.cls.filter((x) => x !== k) : [...st.cls, k]; chips(); run(); },
    }, h("i.dot", { style: { background: c.color } }), c.label)));
  }
  const qIn = h("input", { type: "search", placeholder: "a road user's number, a recording, rear end, cyclist…", value: st.q });
  let t = null;
  qIn.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { st.q = qIn.value; run(); }, 250); });

  main.replaceChildren(h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Find"), h("h1", "Find near misses"),
        h("div.sub", "Across every site: pick places, the kinds of road user involved, how close it came, and whether TTC or PET would have flagged it.")),
      h("div.right", csv)),
    h("div.card", { style: { marginBottom: "14px" } }, h("div.card-b", { style: { display: "grid", gap: "12px" } },
      h("div.frow", h("span.flab", "Places"), siteChips),
      h("div.frow", h("span.flab", "Involving"), clsChips),
      h("div.frow", h("span.flab", "How close"), seg([[0, "within 0.5 s"], [2, "within 0.25 s"], [3, "within 0.1 s"]], st.sev, (v) => { st.sev = v; run(); }, "sm"),
        h("span.flab", { style: { marginLeft: "18px" } }, "Flagged by"), seg([["", "any"], ["TTC", "TTC"], ["PET", "only PET"], ["neither", "neither"]], st.seen, (v) => { st.seen = v; run(); }, "sm")),
      h("div.frow", h("span.flab", "Search"), qIn,
        h("button.btn.sm.ghost", { onclick: () => { Object.assign(st, { sites: [], cls: [], sev: 0, seen: "", q: "", vru: false }); qIn.value = ""; render(main); } }, "Clear all")))),
    h("div.section-h", h("h2", { style: { fontSize: "16px" } }, "Results"), count),
    h("div.table-wrap", h("table.t",
      h("thead", h("tr", h("th", "closest"), h("th", "place"), h("th", "road users"), h("th", "the change that collides"), h("th.n", "TTC"), h("th.n", "PET"),
        h("th", "flagged by"), h("th", "type"), h("th", "recording"))), body))));
  chips();
  await run();
}
