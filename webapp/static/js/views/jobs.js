// Audits running: every job started from "Add footage", following it live.

import { h, api, icon, num, toast } from "../lib.js";

const STATE = { queued: "waiting its turn", running: "running", done: "finished", failed: "stopped with an error",
  cancelled: "cancelled", interrupted: "interrupted (the app was closed)" };

export async function render(main) {
  const list = h("div", { style: { display: "grid", gap: "12px" } });
  main.replaceChildren(h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Audits"), h("h1", "Audits running"),
        h("div.sub", "One audit runs at a time, because each uses every core; the rest wait their turn. You can close the app: a running audit carries on.")),
      h("div.right", h("a.btn.primary", { href: "#/add" }, icon("video", "sm"), "Add footage"))),
    list));
  let timer = null;
  async function draw() {
    const jobs = await api.get("/api/jobs", { fresh: true });
    if (!jobs.length) {
      list.replaceChildren(h("div.empty", "No audits yet. ", h("a", { href: "#/add" }, "Add footage"), " to start one."));
      return false;
    }
    list.replaceChildren(...jobs.map(card));
    return jobs.some((j) => j.state === "running" || j.state === "queued");
  }
  function card(j) {
    const p = j.params || {};
    const pct = j.state === "done" ? 100 : j.percent;
    const el = h("div.card", h("div.card-b", { style: { display: "grid", gap: "8px" } },
      h("div", { style: { display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" } },
        h("b", { style: { fontSize: "15px" } }, j.kind === "scenario" ? "What if: " + (p.who === "all" ? "everyone" : p.who) + " slowed" : p.name),
        h("span.chip", { video: "video", live: "live camera", tracks: "tracks", scenario: "what-if" }[j.kind] || j.kind),
        h("span.state." + ({ running: "replaying", done: "audited", queued: "waiting", failed: "artefact", cancelled: "artefact", interrupted: "unsure" }[j.state] || "waiting"), STATE[j.state] || j.state),
        h("span.muted", { style: { marginLeft: "auto", fontSize: "12.5px" } }, elapsed(j))),
      j.state === "running" || j.state === "done" ? h("div",
        h("div", { style: { display: "flex", justifyContent: "space-between", fontSize: "13px", marginBottom: "5px" } },
          h("span", j.stage_label || "Starting"), h("span.muted", pct != null ? num(pct, 0) + "%" + (j.fps ? `, ${num(j.fps, 1)} frames a second` : "") : "")),
        h("div.progress", h("i", { style: { width: (pct != null ? pct : 8) + "%", background: j.state === "done" ? "var(--good)" : "var(--accent)" } }))) : null,
      h("div", { style: { display: "flex", gap: "8px", flexWrap: "wrap" } },
        j.state === "done" && j.kind === "scenario" ? h("a.btn.sm.primary", { href: "#/whatif/run/" + encodeURIComponent(p.tag) }, icon("sparkle", "sm"), "Open the two worlds") : null,
        j.state === "done" && j.kind !== "scenario" ? h("a.btn.sm.primary", { href: "#/site/OWN__" + encodeURIComponent(p.site) }, icon("map", "sm"), "Open the site's results") : null,
        j.state === "running" || j.state === "queued" ? h("button.btn.sm", { onclick: async () => { await api.post(`/api/jobs/${j.id}/cancel`); toast("Cancelled"); draw(); } }, icon("x", "sm"), "Cancel") : null,
        j.state === "interrupted" || j.state === "failed" || j.state === "cancelled" ? h("span.muted", { style: { fontSize: "12.5px" } },
          "Start it again from Add footage: the audit skips every step it already finished.") : null),
      j.log && j.log.length ? h("details", h("summary.muted", { style: { fontSize: "12.5px", cursor: "pointer" } }, "What it is doing"),
        h("pre.log", j.log.join("\n"))) : null));
    return el;
  }
  const tick = async () => { try { if (await draw()) timer = setTimeout(tick, 2000); } catch (e) { list.replaceChildren(h("div.error", e.message)); } };
  await tick();
  return () => clearTimeout(timer);
}

function elapsed(j) {
  const t0 = j.started || j.created, t1 = j.ended || Date.now() / 1000;
  const s = Math.max(0, t1 - t0);
  const m = Math.floor(s / 60);
  return (j.started ? "" : "waiting for ") + (m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : m ? `${m} min` : `${Math.round(s)} s`);
}
