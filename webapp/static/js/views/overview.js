// Overview: every audited site, ranked by near misses per hour.

import { h, api, int, num, icon, MECH } from "../lib.js";
import { shareBar, columns } from "../charts.js";

export async function render(main) {
  const d = await api.get("/api/sites");
  const T = d.totals, sites = d.sites;
  if (!sites.length) {
    main.replaceChildren(h("div.page", h("div.empty", "No audited sites yet. Run an audit (python -E -P src/audit.py dataset FLUID), then press refresh at the top.")));
    return;
  }
  const countries = [...new Set(sites.map((s) => s.country))];
  const share = (k) => sites.reduce((a, s) => a + (s.risk_share?.[k] || 0) * (s.risk_per_hour || 0) * (s.hours || 0), 0);
  const tot = Object.keys(MECH).reduce((a, k) => a + share(k), 0) || 1;
  const overall = Object.fromEntries(Object.keys(MECH).map((k) => [k, (100 * share(k)) / tot]));

  const page = h("div.page",
    h("section.hero",
      h("div",
        h("div.eyebrow", `Near-miss audit · ${countries.length} countries · ${T.sites} sites`),
        h("h1", "In ", int(T.hours), " hours of traffic, ", h("em", int(T.near) + " moments"), " came within half a second of a collision."),
        h("p", "Every close encounter in the footage is replayed with small changes: arriving a little earlier or later, ",
          "going a little faster or slower, braking a little later, drifting a little sideways. A near miss is an encounter where ",
          "a change of at most half a second in timing or braking would have made the two touch."),
        h("div", { style: { display: "flex", gap: "10px", marginTop: "18px", flexWrap: "wrap" } },
          h("a.btn.primary", { href: "#/live" }, icon("radio"), "Open the control room"),
          h("a.btn", { href: "#/review" }, icon("checks"), "Review near misses"),
          h("a.btn.ghost", { href: "#/about" }, icon("info"), "How it works"))),
      h("div.kpis",
        kpi("Hours of footage", num(T.hours, 1), `${int(T.recordings)} recordings`),
        kpi("Near misses", int(T.near), `${num(T.near_per_hour, 0)} an hour on average`),
        kpi("Encounters examined", int(T.examined), `${int(T.encounters)} replayed`),
        kpi("Missed by TTC and PET", T.near ? Math.round((100 * T.neither) / T.near) + "%" : "–", `${int(T.neither)} near misses that the usual measures do not flag`))),

    h("section.section",
      h("div.section-h", h("h2", "What brings you here?"), h("p", "a starting point for each kind of user")),
      h("div.roles", ROLES.map(([ic, title, text, acts]) => h("div.role", h("h3", icon(ic), title), h("p", text),
        h("div.acts", acts.map(([label, href]) => h("a", { href }, icon("right", "sm"), label))))))),

    h("section.section",
      h("div.section-h", h("h2", "Sites, riskiest first"), h("p", "ranked by near misses per hour of footage"),
        h("div.right", h("div.legend", Object.entries(MECH).map(([k, m]) => h("span", h("i", { style: { background: m.color } }), m.label))))),
      h("div.sites", sites.map((s, i) => siteCard(s, i + 1)))),

    h("section.section.cols-2",
      h("div.card", h("div.card-h", h("h3", "Near misses per hour, by site")),
        h("div.card-b", columns(sites.map((s) => ({ label: `${s.name}, ${s.city}`, short: s.name.split(" ")[0].slice(0, 9), value: s.near_per_hour || 0,
          sub: `${int(s.near)} in ${num(s.hours, 1)} h`, key: s.key })), { unit: "near misses per hour", height: 170, onClick: (r) => (location.hash = "#/site/" + r.key) }))),
      h("div.card", h("div.card-h", h("h3", "What would have turned them into crashes"), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, "all sites, weighted by risk")),
        h("div.card-b", shareBar(overall, { legend: true }),
          h("p.muted", { style: { fontSize: "12.5px", margin: "12px 0 0" } },
            "Each encounter is replayed under up to 120 small changes. The share is how much of the resulting crash risk each kind of change produces, ",
            "with small changes weighted more than large ones.")))),

    h("p.muted", { style: { fontSize: "12px", marginTop: "28px" } },
      "Data: ", sites.map((s) => s.licence).filter((v, i, a) => a.indexOf(v) === i).join(" · "), ". Results built ", d.built, "."));
  main.replaceChildren(page);
}

// the end users named in the scope document, each with the shortest way to what they need
const ROLES = [
  ["map", "I look after a city's roads", "Traffic engineers and Safe City operators: which places and moments come closest to crashes, and why.",
    [["Sites ranked by risk", "#/"], ["Watch the cameras in the control room", "#/live"], ["Audit one of your own cameras", "#/add"]]],
  ["search", "I investigate a crash or a claim", "Insurers and accident investigators: find an encounter by place, time and vehicles, and keep a report of it.",
    [["Find a near miss", "#/find"], ["Example incident report", "#/incident/FI_20250121_video-1/1587/1600/793.6"]]],
  ["alert", "I keep a plant or a yard safe", "Industrial and plant safety officers: near misses between people and vehicles in your own camera's view.",
    [["Add your footage", "#/add"], ["See how it reads a site", "#/about"]]],
  ["layers", "I study road safety", "Researchers and consultants: compare places, check the method, and take the data with you.",
    [["Compare sites", "#/compare"], ["Find and download near misses", "#/find"], ["Method", "#/about"]]],
  ["sparkle", "I study causal reasoning", "Researchers in causal and physical reasoning: change one thing in a real encounter and see what follows, with every decision on record.",
    [["Try a what-if on a near miss", "#/event/FI_20250121_video-1/1587/1600/793.6"], ["The engine's interface", "/api/docs"]]],
];

function kpi(label, value, sub) {
  return h("div.kpi", h("span", label), h("b", value), sub ? h("small", sub) : null);
}

function siteCard(s, rank) {
  const thumb = s.bg ? `/bg/${s.bg}_thumb.jpg` : "";
  return h("a.site-card", { href: "#/site/" + s.key },
    h("div.pic", { style: { backgroundImage: thumb ? `url(${thumb})` : "" } },
      h("div.tags", h("span.chip", s.city + ", " + s.country), h("span.chip", s.sensor)),
      h("div.rank", "#" + rank),
      h("div.title", h("h3", s.name), h("span", `${s.ds} · ${s.recordings.length} recording${s.recordings.length === 1 ? "" : "s"} · ${num(s.hours, 1)} h`))),
    h("div.body",
      h("div.big", h("b", num(s.near_per_hour, 0)), h("span", "near misses an hour")),
      h("div.facts",
        h("div", h("b", int(s.near)), "near misses"),
        h("div", h("b", int(s.examined)), "encounters"),
        h("div", { title: "near misses flagged by neither TTC nor PET" }, h("b", s.near ? Math.round((100 * s.neither) / s.near) + "%" : "–"), "TTC, PET miss")),
      shareBar(s.risk_share || {})));
}
