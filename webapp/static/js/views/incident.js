// Incident report: one near miss as a printable file, for an investigator, an insurer or a city's
// files. Pictures of the moment, the distance between the two over time, every change that would
// have made it a collision, the assumptions, the data's source, and the reviewer's verdict.

import { h, api, icon, num, secs, clock, clsLabel, clsOf, realTime } from "../lib.js";
import { Scene } from "../scene.js";
import { gapChart } from "../charts.js";

export async function render(main, file, a, b, t) {
  a = +a; b = +b; t = +t;
  const id = `${file}|${a}|${b}|${t.toFixed(2)}`;
  const [ev, reviews] = await Promise.all([api.get(`/api/event?file=${encodeURIComponent(file)}&a=${a}&b=${b}&t=${t}`), api.get("/api/reviews", { fresh: true })]);
  const n = ev.agents[0] ? ev.agents[0].x.length : 0;
  const T = Array.from({ length: n }, (_, i) => ev.t0 + i / ev.hz);
  const A = ev.agents.find((g) => g.role === "A"), B = ev.agents.find((g) => g.role === "B");
  const role = { A, B };
  const nameOf = (r) => `${clsLabel(role[r].cls)} #${role[r].id}`;
  const tb = ev.changes.filter((c) => c.change === "shift" || c.change === "brake").sort((x, y) => x.amount - y.amount);
  const chosen = tb[0];
  const rv = reviews[id] || {};

  // ------------------------------------------------ pictures of three moments
  const idx = (tt) => (tt - ev.t0) * ev.hz;
  const sample = (g, tt) => {
    const u = idx(tt), i0 = Math.max(0, Math.min(n - 1, Math.floor(u))), i1 = Math.min(n - 1, i0 + 1), f = Math.max(0, Math.min(1, u - i0));
    if (g.x[i0] == null) return null;
    const x1 = g.x[i1] ?? g.x[i0], y1 = g.y[i1] ?? g.y[i0];
    return [g.x[i0] + (x1 - g.x[i0]) * f, g.y[i0] + (y1 - g.y[i0]) * f, g.h[i0] || 0];
  };
  const holder = h("div", { style: { position: "absolute", left: "-10000px", top: "0", width: "520px", height: "360px" } });
  document.body.append(holder);
  async function snapshot(tt, whatif) {
    const cv = h("canvas", { style: { width: "520px", height: "360px" } });
    holder.replaceChildren(cv);
    const S = new Scene(cv, { interactive: false, dim: 0.92 });
    await S.setBackground(ev.bg);
    const pts = [];
    for (const g of [A, B, ev.changed].filter(Boolean)) for (let i = Math.max(0, Math.round(idx(-2))); i <= Math.min(n - 1, Math.round(idx(1.5))); i += 2) if (g.x[i] != null) pts.push([g.x[i], g.y[i]]);
    S.focusWorld(pts, ev.bg && ev.bg.kind === "cctv" ? 2.5 : 6);
    S.paint = (ctx, Sc) => {
      for (const g of ev.agents) {
        if (g.role) continue;
        const p = sample(g, tt); if (p) Sc.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { alpha: 0.85 });
      }
      for (const r of ["A", "B"]) {
        const g = role[r];
        const useWhat = whatif && ev.changed && ev.changed.role === r;
        const path = useWhat ? ev.changed : g;
        const pts2 = [];
        for (let i = Math.max(0, Math.floor(idx(tt)) - 25); i <= Math.floor(idx(tt)); i++) pts2.push([path.x[i], path.y[i]]);
        Sc.trail(pts2, useWhat ? "#ff5ca8" : clsOf(g.cls).color, { alpha: 0.9, width: 2.2 });
        const p = sample(path, tt);
        if (p) { const q = Sc.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { highlight: true }); if (q) Sc.chip(q[0], q[1], useWhat ? r + " · what-if" : `${r} · ${clsLabel(g.cls)} #${g.id}`, { dy: r === "A" ? -22 : 24, border: useWhat ? "#ff5ca8" : null }); }
      }
      if (whatif && ev.changed && ev.contact != null) {
        const pr = sample(ev.changed, ev.contact), po = sample(role[ev.changed.role === "A" ? "B" : "A"], ev.contact);
        if (pr && po) { Sc.ring((pr[0] + po[0]) / 2, (pr[1] + po[1]) / 2, 2.2, "#ff4d5e", { width: 3 }); }
      }
    };
    S.render();
    const url = cv.toDataURL("image/jpeg", 0.9);
    S.destroy();
    return url;
  }
  const shots = [];
  shots.push(["2 s before the closest moment", await snapshot(-2, false)]);
  shots.push(["the closest moment", await snapshot(0, false)]);
  if (ev.changed && ev.contact != null) shots.push([`the what-if, at contact (${secs(Math.abs(ev.contact), 1)} ${ev.contact >= 0 ? "after" : "before"})`, await snapshot(ev.contact, true)]);
  holder.remove();

  const chart = gapChart({ t: T, real: ev.gap_real || [], whatif: ev.gap_changed || null, contact: ev.contact });
  chart.setNow(0);
  const FAM = { shift: "arriving", brake: "braking later", speed: "going", steer: "drifting" };
  const now = new Date();
  const doc = h("div.report",
    h("div.rep-head", h("img", { src: "/static/img/mark.svg", width: 30, height: 30, alt: "" }),
      h("div", h("b", "Latent Risk Auditor"), h("div.muted", "Incident report")),
      h("div.muted", { style: { marginLeft: "auto", textAlign: "right", fontSize: "12px" } }, `Generated ${now.toLocaleString("en-GB")}`, h("br"), h("span.mono", id))),
    h("h1", `Near miss between ${nameOf("A")} and ${nameOf("B")}`),
    h("p.lead", `${ev.site.name}, ${ev.site.city}, ${ev.site.country}. ${ev.recording.name}${ev.recording.when ? " (" + ev.recording.when + ")" : ""}, ${clock(ev.t_star)} into the recording${realTime(ev.recording, ev.t_star) ? ", at " + realTime(ev.recording, ev.t_star) : ""}. Recorded by ${ev.site.sensor}.`),
    h("div.rep-box",
      chosen ? h("p", h("b", nameOf(chosen.who)), chosen.change === "shift" ? ` arriving ${num(chosen.amount, 2)} s ${chosen.direction}` : ` braking ${num(chosen.amount, 2)} s later`,
        " would have hit ", h("b", nameOf(chosen.who === "A" ? "B" : "A")), ". ",
        `In reality they came within ${num(ev.gap, 2)} m. `, ev.seen === "neither" ? "Neither time to collision nor post-encroachment time flags this encounter." : `It is flagged by ${ev.seen}.`)
        : h("p", "No timing or braking change within the search limit makes these two touch."),
      h("table.t.rep-facts", h("tbody",
        h("tr", h("th", "type"), h("td", ev.type || "–"), h("th", "closest real gap"), h("td", num(ev.gap, 2) + " m")),
        h("tr", h("th", "lowest TTC"), h("td", secs(ev.ttc, 2)), h("th", "PET"), h("td", secs(ev.pet, 2)))))),
    h("div.rep-shots", shots.map(([cap, url]) => h("figure", h("img", { src: url, alt: cap }), h("figcaption", cap)))),
    h("h2", "Distance between them"),
    h("p.muted", "Solid: what happened. Dashed: the smallest change that collides. The dotted line marks the closest moment."),
    chart.el,
    h("h2", "Every change that would have caused a collision"),
    h("table.t", h("thead", h("tr", h("th", "road user"), h("th", "change"), h("th.n", "smallest size"), h("th.n", "contact"))),
      h("tbody", ev.changes.map((c) => h("tr", h("td", nameOf(c.who)), h("td", c.change === "shift" ? `arriving ${c.direction}` : c.change === "speed" ? c.direction : FAM[c.change]),
        h("td.n", c.change === "speed" ? num(c.amount, 1) + " km/h" : num(c.amount, 2) + " s"), h("td.n", c.contact == null ? "–" : (c.contact >= 0 ? "+" : "") + num(c.contact, 1) + " s"))))),
    Object.values(ev.flags || {}).some(Boolean) ? h("p.note.warn", "Data quality: this encounter was set aside by the audit's gates (", Object.entries(ev.flags).filter(([, v]) => v).map(([k]) => k.replace("_", " ")).join(", "), ").") : null,
    h("h2", "How to read it"),
    h("p", "The audit changes one road user and replays the other exactly as recorded. ", ev.assume ? `Assumption: ${ev.assume}. ` : "",
      "So the result measures how close the encounter came; it does not predict what would have happened, because in reality the other road user might have reacted. ",
      "Road users are drawn from their tracks; no video, face or number plate is used."),
    h("h2", "Review"),
    h("p", rv.verdict ? `Verdict: ${{ real: "a real near miss", artefact: "a tracking error", unsure: "unsure" }[rv.verdict]}${rv.by ? ", by " + rv.by : ""}${rv.at ? " on " + rv.at : ""}.` : "Not reviewed yet.",
      rv.note ? ` Note: ${rv.note}` : ""),
    h("h2", "Source"),
    h("p.muted", `Data: ${ev.site.licence}. Recording ${ev.recording.file}. The full evidence record of this recording (every change tried, every contact decision) is in the evidence file.`));
  main.replaceChildren(h("div.page",
    h("div.no-print", { style: { display: "flex", gap: "8px", marginBottom: "14px" } },
      h("a.btn", { href: `#/event/${encodeURIComponent(file)}/${a}/${b}/${t}` }, icon("left", "sm"), "Back to the near miss"),
      h("button.btn.primary", { onclick: () => window.print() }, icon("download", "sm"), "Print or save as PDF"),
      h("a.btn.ghost", { href: `/api/evidence/${encodeURIComponent(file)}` }, icon("download", "sm"), "Evidence file")),
    doc));
}
