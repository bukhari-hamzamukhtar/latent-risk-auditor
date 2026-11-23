// Compare sites side by side: for an engineer choosing where to act first, or a consultant
// writing up several places at once.

import { h, api, icon, int, num, MECH } from "../lib.js";
import { barList, shareBar } from "../charts.js";

export async function render(main, keys) {
  const all = (await api.get("/api/sites")).sites;
  let chosen = (keys || "").split(",").filter((k) => all.some((s) => s.key === k));
  if (!chosen.length) chosen = all.slice(0, 3).map((s) => s.key);
  const picker = h("div.chips");
  const grid = h("div");
  function drawPicker() {
    picker.replaceChildren(...all.map((s) => h("button.chip.click" + (chosen.includes(s.key) ? ".on" : ""), {
      onclick: () => {
        chosen = chosen.includes(s.key) ? chosen.filter((k) => k !== s.key) : [...chosen, s.key].slice(-4);
        history.replaceState(null, "", "#/compare/" + chosen.join(","));
        drawPicker(); drawGrid();
      },
    }, `${s.name}, ${s.city}`)));
  }
  function drawGrid() {
    const ss = chosen.map((k) => all.find((s) => s.key === k));
    if (!ss.length) { grid.replaceChildren(h("div.empty", "Pick up to four sites above.")); return; }
    const row = (label, f, fmt = (v) => v) => h("tr", h("th", label), ss.map((s) => h("td.n", fmt(f(s)))));
    const maxPer = Math.max(...ss.map((s) => s.near_per_hour || 0));
    grid.replaceChildren(
      h("div.table-wrap", h("table.t.cmp",
        h("thead", h("tr", h("th", ""), ss.map((s) => h("th.n", h("a", { href: "#/site/" + s.key }, s.name), h("div.muted", `${s.city}, ${s.country}`))))),
        h("tbody",
          row("camera", (s) => s.sensor), row("hours of footage", (s) => num(s.hours, 1)), row("recordings", (s) => int(s.recordings.length)),
          row("encounters examined", (s) => int(s.examined)), row("near misses", (s) => int(s.near)),
          row("near misses an hour", (s) => num(s.near_per_hour, 0)),
          row("flagged by neither TTC nor PET", (s) => (s.near ? Math.round((100 * s.neither) / s.near) + "%" : "–")),
          row("risk score an hour", (s) => num(s.risk_per_hour, 0))))),
      h("div.cols-" + Math.min(ss.length, 3), { style: { marginTop: "16px" } }, ss.map((s) => h("div.card",
        h("div.card-h", h("h3", s.name), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, s.city)),
        h("div.card-b", { style: { display: "grid", gap: "14px" } },
          h("div", h("div.muted", { style: { fontSize: "12px", marginBottom: "6px" } }, "near misses an hour"),
            h("div.progress", h("i", { style: { width: (100 * (s.near_per_hour || 0)) / (maxPer || 1) + "%", background: "var(--accent)" } })),
            h("b", { style: { fontSize: "22px" } }, num(s.near_per_hour, 0))),
          h("div", h("div.muted", { style: { fontSize: "12px", marginBottom: "6px" } }, "what would have caused the crash"), shareBar(s.risk_share || {}, { legend: true })),
          h("div", h("div.muted", { style: { fontSize: "12px", marginBottom: "6px" } }, "between whom"),
            barList((s.by_road_users || []).slice(0, 5).map(([l, v]) => ({ label: l.replace(/three wheeler/g, "three-wheeler").replace(/bicycle/g, "cyclist"), value: v })),
              { fmt: (v) => num(v, 0) })))))));
  }
  main.replaceChildren(h("div.page",
    h("div.site-head", h("div", h("div.eyebrow", "Compare"), h("h1", "Compare sites"),
      h("div.sub", "Up to four places side by side. Drone and pole-camera sites measure differently, so compare like with like where you can."))),
    h("div.card", { style: { marginBottom: "14px" } }, h("div.card-b", picker)), grid));
  drawPicker(); drawGrid();
}
