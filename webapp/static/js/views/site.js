// One site: where the near misses happen (on the picture of the place), how, between whom, and when.

import { h, api, int, num, secs, clock, icon, who, sevBadge, changeText, eventHref, queue, seg, showTip, hideTip, tipRows, clsLabel, MECH, SEV } from "../lib.js";
import { Scene } from "../scene.js";
import { barList, shareBar, columns } from "../charts.js";

export async function render(main, key) {
  const [d, events] = await Promise.all([api.get("/api/site/" + key), api.get(`/api/site/${key}/events`)]);
  const s = d.site;
  const recName = Object.fromEntries(s.recordings.map((r) => [r.file, r]));
  // busy sites start with only the closest calls on the map, or the dots hide the place
  const state = { layer: "both", sev: events.length > 400 ? 3 : 0, vru: false };

  // ------------------------------------------------ map
  const canvas = h("canvas", { "aria-label": "map of near misses at " + s.name });
  const wrap = h("div.map-wrap", canvas,
    h("div.map-tools",
      seg([["both", "Both", "layers"], ["heat", "Risk map"], ["dots", "Near misses"]], state.layer, (v) => { state.layer = v; sc.invalidate(); }),
      seg([[0, "All"], [2, "≤ 0.25 s"], [3, "≤ 0.1 s"]], state.sev, (v) => { state.sev = v; sc.invalidate(); upd(); })),
    h("div.map-zoom",
      h("button", { title: "Zoom in", onclick: () => sc.zoomAt(sc.w / 2, sc.h / 2, 1.4) }, "+"),
      h("button", { title: "Zoom out", onclick: () => sc.zoomAt(sc.w / 2, sc.h / 2, 1 / 1.4) }, "−"),
      h("button", { title: "Fit", onclick: () => sc.fit(null) }, icon("fit", "sm"))),
    h("div.map-legend",
      h("span", "risk per hour"), h("span.ramp"),
      ...[3, 2, 1].map((k) => h("span", { style: { display: "inline-flex", gap: "5px", alignItems: "center" } },
        h("i", { style: { width: "9px", height: "9px", borderRadius: "50%", background: SEV[k].color, display: "inline-block" } }), SEV[k].word))),
    h("div.map-credit", d.bg ? d.bg.credit : ""));
  const sc = new Scene(canvas, { dim: 0.78 });
  const heat = d.heat || { cells: [], cell: 2 };
  const visible = () => events.filter((e) => e.sev >= state.sev && (!state.vru || isVru(e)));
  let focus = null;   // a problem's hot spot from "What to look at first", ringed on the map
  sc.paint = (ctx, S) => {
    if (state.layer !== "dots") S.heat(heat.cells, heat.cell, s.ds === "DhaTraX" ? 0.75 : 0.9);
    if (focus) S.ring(focus.x, focus.y, focus.radius_m, "#2f7df6", { width: 3, dash: [6, 4] });
    if (state.layer !== "heat") {
      const ev = visible().slice().sort((a, b) => a.sev - b.sev);    // critical drawn last, on top
      const k = Math.max(0.8, Math.min(1.6, S.s * 1.6));             // dots grow a little as you zoom in
      for (const e of ev) {
        S.marker(e.x, e.y, (e.sev === 3 ? 3.6 : e.sev === 2 ? 2.9 : 2.3) * k, e, { fill: SEV[e.sev].color, stroke: "rgba(0,0,0,.8)", width: 1 });
      }
    }
  };
  sc.onHover = (m, ev) => {
    if (!m) return hideTip();
    const e = m.data;
    showTip(ev.clientX, ev.clientY, tipRows(`${clsLabel(e.ac)} and ${clsLabel(e.bc)}`, [
      ["closest to contact", secs(e.timing, 2)], ["what collides", changeText(e)], ["when", (recName[e.file]?.name || e.file) + ", " + clock(e.t)],
      ["TTC / PET", `${secs(e.ttc, 1)} / ${secs(e.pet, 1)}`], ["click", "open the replay"]]));
  };
  sc.onClick = (m) => {
    if (!m) return;
    queue.set(visible().map((e) => e.id), s.name);
    location.hash = eventHref(m.data);
  };
  sc.setBackground(d.bg);

  // ------------------------------------------------ the riskiest list
  const urgentBox = h("div.urgent");
  const upd = () => {
    const ev = visible();
    urgentBox.replaceChildren(...ev.slice(0, 12).map((e) => h("a", {
      href: eventHref(e), onclick: () => queue.set(ev.map((x) => x.id), s.name),
    },
      sevBadge(e),
      h("div", { style: { minWidth: 0 } },
        h("div.pair", who(e.ac, e.a, { short: true }), h("span.muted", "&"), who(e.bc, e.b, { short: true })),
        h("div.what", changeText(e))),
      h("div.when", (recName[e.file]?.name || "").replace("Recording ", "Rec ") + " · " + clock(e.t)))));
    if (!ev.length) urgentBox.replaceChildren(h("div.empty", "No near misses at this setting."));
    tableBody(ev);
  };

  // ------------------------------------------------ what to look at first (src/action_sheet.py)
  const actBox = h("section.section");
  api.get(`/api/site/${key}/actions`).then((a) => { if (a && a.problems) actBox.replaceChildren(...actionSection(a)); }).catch(() => {});
  function actionSection(a) {
    const cards = a.problems.map((p, i) => h("div.card", h("div.card-h", h("h3", `${i + 1}. ${p.title}`)),
      h("div.card-b",
        h("p", h("b", int(p.n)), ` near misses (${num(p.share_pct, 0)}% of all here${p.per_hour != null ? ", " + num(p.per_hour, 1) + " an hour" : ""}); `
          + `${int(p.closest)} within a tenth of a second; typical closing speed ${num(p.closing_kmh, 0)} km/h. `
          + `${num(p.missed_by_ttc_pet_pct, 0)}% missed by TTC and PET.${p.peak_hour ? " Most around " + String(p.peak_hour.hour).padStart(2, "0") + ":00." : ""}`),
        h("p", h("b", "Check on site: "), p.check),
        h("p", { style: { marginBottom: "4px" } }, h("b", "Measures engineers usually look at:")),
        h("ul", { style: { margin: "0 0 10px 18px", padding: 0 } }, p.options.map((o) => h("li", o))),
        h("button.btn.sm", { onclick: () => { focus = p.hot_spot; sc.invalidate(); wrap.scrollIntoView({ behavior: "smooth", block: "center" }); } },
          icon("map", "sm"), `Show where (${num(p.hot_spot.share_pct, 0)}% of them)`))));
    const out = [h("div.section-h", h("h2", "What to look at first"),
      h("p", "the three biggest problems, ranked by how many near misses and how hard they would hit (people on foot and cyclists count double)"),
      h("div.right", h("a.btn", { href: `/api/site/${key}/action_sheet`, target: "_blank", title: "One printable page for the people who can change the road" }, icon("download"), "Action sheet"))),
      h("div.cols-3", ...cards)];
    if (a.crashes) {
      const c = a.crashes;
      out.push(h("div.card", { style: { marginTop: "14px" } }, h("div.card-h", h("h3", "Crashes the police recorded here")),
        h("div.card-b", h("p", `${c.sentence} By traffic alone, ${int(c.top_quarter_traffic)} would.`),
          h("p.muted", `With a cyclist: ${num(c.with_bicycle_pct, 0)}% of crashes, ${num(c.near_with_bicycle_pct, 0)}% of near misses. `
            + `With a person on foot: ${num(c.with_pedestrian_pct, 0)}% of crashes, ${num(c.near_with_pedestrian_pct, 0)}% of near misses.`),
          h("img", { src: "/api/crashmap/" + c.map.split("/").pop(), alt: "police-recorded crashes over the near-miss map", style: { maxWidth: "100%", borderRadius: "6px" } }),
          h("p.muted", { style: { fontSize: "12px" } }, "Source: " + c.source))));
    }
    if (a.possible_crashes && a.possible_crashes.length) {
      out.push(h("div.card", { style: { marginTop: "14px" } }, h("div.card-h", h("h3", "Possible crashes, for a person to check")),
        h("div.card-b",
          h("p.muted", "Boxes that came together fast, one road user stopped abruptly and the other was jolted. Not confirmed: look at the footage."),
          ...a.possible_crashes.map((c) => h("div", { style: { marginBottom: "10px" } },
            h("p", { style: { margin: "0 0 4px" } }, h("a", { href: "#/clip/" + encodeURIComponent(c.file) },
              `${clsLabel(c.ac)} #${c.a} and ${clsLabel(c.bc)} #${c.b} at ${clock(c.t)} (closing ${num(c.closing_kmh, 0)} km/h)`)),
            c.prevent ? h("p", { style: { margin: "0 0 4px" } }, h("b", "What would have prevented it. "), c.prevent) : null,
            c.ways_out && c.ways_out.length ? h("p.muted", { style: { fontSize: "12px", margin: 0 } },
              "Other ways out, most ordinary first: " + c.ways_out.join("; ") + ".") : null)))));
    }
    out.push(h("p.muted", { style: { fontSize: "12px" } }, a.not_this.join(" ")));
    return out;
  }

  // ------------------------------------------------ the table of every near miss
  let sortKey = "timing", sortDir = 1, limit = 60, filter = "";
  const tbody = h("tbody");
  const moreBtn = h("button.btn.sm", { onclick: () => { limit += 120; upd(); } }, "Show more");
  function tableBody(ev) {
    const q = filter.toLowerCase();
    let rows = ev.filter((e) => !q || `${e.ac} ${e.bc} ${e.a} ${e.b} ${recName[e.file]?.name} ${e.type}`.toLowerCase().includes(q));
    rows = rows.slice().sort((a, b) => ((a[sortKey] ?? 1e9) > (b[sortKey] ?? 1e9) ? 1 : -1) * sortDir);
    tbody.replaceChildren(...rows.slice(0, limit).map((e) => h("tr.go", { onclick: () => { queue.set(rows.map((x) => x.id), s.name); location.hash = eventHref(e); } },
      h("td", sevBadge(e)),
      h("td", h("div.pair", { style: { display: "flex", gap: "6px", alignItems: "center" } }, who(e.ac, e.a), h("span.muted", "&"), who(e.bc, e.b))),
      h("td.dim", changeText(e)),
      h("td.n", e.speed == null ? "–" : num(e.speed, 1) + " km/h"),
      h("td.n", secs(e.ttc, 1)), h("td.n", secs(e.pet, 1)),
      h("td", e.seen === "neither" ? h("span.badge.info", "neither") : h("span.muted", e.seen)),
      h("td.dim", e.type || ""),
      h("td.dim", (recName[e.file]?.name || e.file) + " · " + clock(e.t)))));
    moreBtn.hidden = rows.length <= limit;
    countEl.textContent = `${int(rows.length)} near miss${rows.length === 1 ? "" : "es"}`;
  }
  const countEl = h("span.muted");
  const th = (label, k, cls = "") => {
    const el = h("th.sort" + cls, label);
    el.addEventListener("click", () => { sortDir = sortKey === k ? -sortDir : 1; sortKey = k; upd(); });
    return el;
  };

  // ------------------------------------------------ page
  const recRows = s.recordings.map((r) => ({ label: `${r.name}${r.when ? " · " + r.when : ""}`, short: r.name.replace("Recording ", "").replace("Flight ", "F"),
    value: r.hours ? r.near / r.hours : 0, sub: `${int(r.near)} near misses in ${num(r.duration / 60, 0)} min`, file: r.file }));
  const shareRows = Object.entries(MECH).map(([k, m]) => ({ label: m.label, value: s.risk_share?.[k] || 0, color: m.color }));
  const pairs = (s.by_road_users || []).map(([lbl, v]) => ({ label: lbl.replace(/three wheeler/g, "three-wheeler").replace(/bicycle/g, "cyclist"), value: v }));
  const pairTot = pairs.reduce((a, r) => a + r.value, 0) || 1;

  const page = h("div.page",
    h("div.crumbs", h("a", { href: "#/" }, "Overview"), icon("right", "sm"), s.city, icon("right", "sm"), s.name),
    h("div.site-head",
      h("div", h("h1", s.name),
        h("div.sub", h("span.chip", s.city + ", " + s.country), h("span.chip", s.sensor), h("span.chip", s.ds),
          h("span", `${s.recordings.length} recording${s.recordings.length === 1 ? "" : "s"}, ${num(s.hours, 1)} hours`))),
      h("div.right",
        h("a.btn", { href: "#/clip/" + encodeURIComponent(s.recordings[0].file) }, icon("video"), "Watch the footage"),
        h("a.btn", { href: "#/whatif/site/" + s.key, title: "Run this place again with part of its traffic slowed down" }, icon("sparkle"), "What if"),
        h("a.btn", { href: "#/compare/" + s.key, title: "Set this site beside others" }, icon("layers"), "Compare"),
        h("a.btn", { href: `/api/site/${s.key}/near_misses.csv`, title: "Every near miss of this site as a spreadsheet" }, icon("download"), "CSV"),
        h("button.btn", { onclick: () => window.print() }, icon("download"), "Print report"))),
    h("div.kpis", { style: { marginBottom: "16px" } },
      kpi("Near misses", int(s.near), `${num(s.near_per_hour, 0)} an hour`),
      kpi("Encounters examined", int(s.examined), `${int(s.encounters)} replayed`),
      kpi("Missed by TTC and PET", s.near ? Math.round((100 * s.neither) / s.near) + "%" : "–", `${int(s.neither)} near misses`),
      kpi("Crash what-ifs found", int(s.crash_worlds), s.swept ? `in ${int(s.with_crash_world)} of ${int(s.swept)} encounters` : ""),
      kpi("Risk score", num(s.risk_per_hour, 0), "per hour, from the sweep")),
    h("div.site-grid",
      h("div.card.map-card", wrap),
      h("div.card",
        h("div.card-h", h("h3", "Closest to a collision"),
          h("label.chip.click", { style: { marginLeft: "auto" } }, h("input", { type: "checkbox", style: { margin: 0 }, onchange: (e) => { state.vru = e.target.checked; upd(); sc.invalidate(); } }), "on foot or by bicycle")),
        h("div.card-b", urgentBox))),
    actBox,
    h("section.section.cols-3",
      h("div.card", h("div.card-h", h("h3", "What would have caused the crash")), h("div.card-b",
        barList(shareRows, { fmt: (v) => num(v, 0) + "%", max: 100 }),
        h("p.muted", { style: { fontSize: "12px", margin: "12px 0 0" } }, "Share of the what-if crash risk produced by each kind of small change."))),
      h("div.card", h("div.card-h", h("h3", "Between whom")), h("div.card-b",
        barList(pairs.map((r) => ({ ...r, value: (100 * r.value) / pairTot })), { fmt: (v) => num(v, 0) + "%" }))),
      h("div.card", h("div.card-h", h("h3", "When"), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, "near misses per hour, per recording")),
        h("div.card-b", columns(recRows, { unit: "near misses per hour", fmt: (v) => num(v, 0), onClick: (r) => (location.hash = "#/clip/" + encodeURIComponent(r.file)) })))),
    h("section.section",
      h("div.section-h", h("h2", "Recordings"), h("p", "watch any of them as the camera saw it, with every near miss flagged")),
      h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "recording"), h("th", "when"), h("th.n", "length"), h("th.n", "road users"), h("th.n", "encounters"), h("th.n", "near misses"), h("th.n", "per hour"), h("th", ""))),
        h("tbody", s.recordings.map((r) => h("tr.go", { onclick: () => (location.hash = "#/clip/" + encodeURIComponent(r.file)) },
          h("td", h("b", r.name)), h("td.dim", r.when || ""), h("td.n", clock(r.duration)), h("td.n", int(r.road_users)), h("td.n", int(r.encounters)),
          h("td.n", int(r.near)), h("td.n", r.hours ? num(r.near / r.hours, 0) : "–"),
          h("td", h("span.btn.sm.ghost", icon("video", "sm"), "Watch")))))))),
    h("section.section",
      h("div.section-h", h("h2", "Every near miss"), countEl,
        h("div.right", h("input", { type: "search", placeholder: "Filter: cyclist, 1587, rear end…", oninput: (e) => { filter = e.target.value; limit = 60; upd(); } }))),
      h("div.table-wrap", h("table.t",
        h("thead", h("tr", th("closest", "timing"), h("th", "road users"), h("th", "the change that collides"), th("speed change", "speed", ".n"),
          th("TTC", "ttc", ".n"), th("PET", "pet", ".n"), h("th", "flagged by"), h("th", "type"), th("when", "t"))),
        tbody)),
      h("div", { style: { marginTop: "10px", display: "flex", justifyContent: "center" } }, moreBtn)),
    h("p.muted", { style: { fontSize: "12px", marginTop: "24px" } }, "Data: ", s.licence));

  main.replaceChildren(page);
  upd();
  return () => sc.destroy();
}

function isVru(e) {
  return ["pedestrian", "bicycle"].includes(e.ac) || ["pedestrian", "bicycle"].includes(e.bc);
}
function kpi(label, value, sub) {
  return h("div.kpi", h("span", label), h("b", value), sub ? h("small", sub) : null);
}
