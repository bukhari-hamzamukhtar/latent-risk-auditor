// Review: the team's hand review of near misses. The 60-case sheet (results/review_sheet.csv) comes
// first; any near miss can be reviewed from its own page, and every verdict is listed here.

import { h, api, icon, int, num, secs, clock, toast, queue, idToHref, seg, store } from "../lib.js";

export async function render(main) {
  const [cases, reviews, sites] = await Promise.all([api.get("/api/handreview", { fresh: true }), api.get("/api/reviews", { fresh: true }), api.get("/api/sites")]);
  const siteName = Object.fromEntries(sites.sites.map((s) => [s.ds + "|" + s.site, `${s.name}, ${s.city}`]));
  const verdictOf = (c) => (c.id && reviews[c.id] && reviews[c.id].verdict) || null;
  const done = cases.filter(verdictOf);
  const count = (v) => cases.filter((c) => verdictOf(c) === v).length;
  let tab = store("reviewTab") || "sheet";

  const ids = cases.filter((c) => c.id).map((c) => c.id);
  const startAt = () => {
    const first = cases.find((c) => c.id && !verdictOf(c)) || cases.find((c) => c.id);
    if (!first) return toast("No case of the sheet could be matched to a near miss.", "bad");
    queue.set(ids, "hand review");
    location.hash = idToHref(first.id);
  };
  const write = async () => {
    try {
      const r = await api.post("/api/handreview/write");
      toast(`Wrote ${r.written} verdicts into ${r.path}`, "good");
    } catch (e) { toast(e.message, "bad"); }
  };

  const bar = (v, color) => h("i", { style: { width: (100 * count(v)) / Math.max(1, cases.length) + "%", background: color } });
  const body = h("div");
  function draw() {
    if (tab === "sheet") {
      body.replaceChildren(h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "case"), h("th", "your verdict"), h("th", "site"), h("th", "road users"), h("th", "the change that collides"),
          h("th.n", "closest"), h("th", "flagged by"), h("th", "first pass, from the drawing"))),
        h("tbody", cases.map((c) => {
          const v = verdictOf(c);
          return h("tr.go", { onclick: () => { if (!c.id) return toast("This case could not be matched to a near miss.", "bad"); queue.set(ids, "hand review"); location.hash = idToHref(c.id); } },
            h("td.mono", c.case),
            h("td", h("span.state." + (v || "todo"), v ? { real: "real", artefact: "tracking error", unsure: "unsure" }[v] : "to do")),
            h("td.dim", siteName[c.ds + "|" + c.site] || `${c.ds} ${c.site}`),
            h("td", c.road_users.replace(/_/g, " ")),
            h("td.dim", c.change),
            h("td.n", c.gap ? num(+c.gap, 2) + " m" : "–"),
            h("td.dim", c.flagged_by),
            h("td.muted", { style: { fontSize: "12px" } }, (c.prereview || "").replace(/^real: /, "")));
        })))));
    } else {
      const rows = Object.entries(reviews).sort((x, y) => (y[1].at || "").localeCompare(x[1].at || ""));
      const all = rows.map(([k]) => k);
      body.replaceChildren(rows.length ? h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "verdict"), h("th", "recording"), h("th", "road users"), h("th.n", "time"), h("th", "note"), h("th", "by"), h("th", "when"))),
        h("tbody", rows.map(([k, v]) => {
          const [f, a, b, t] = k.split("|");
          return h("tr.go", { onclick: () => { queue.set(all, "my verdicts"); location.hash = idToHref(k); } },
            h("td", h("span.state." + (v.verdict || "todo"), v.verdict ? { real: "real", artefact: "tracking error", unsure: "unsure" }[v.verdict] : "note only")),
            h("td.mono", f), h("td.mono", `#${a} & #${b}`), h("td.n", clock(+t)), h("td.dim", v.note || ""), h("td.dim", v.by || ""), h("td.muted", v.at || ""));
        })))) : h("div.empty", "No verdicts yet. Open any near miss and press 1, 2 or 3."));
    }
  }

  const page = h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Hand review"), h("h1", "Are the near misses real?"),
        h("div.sub", "Watch each one, then say whether the two road users really came that close (real), whether the tracks are wrong (tracking error), or whether you cannot tell. ",
          "Verdicts are saved as you go; write them into the review sheet when you are done.")),
      h("div.right",
        h("button.btn.primary", { onclick: startAt }, icon("play", "sm"), done.length ? "Continue" : "Start reviewing"),
        h("button.btn", { onclick: write, title: "Copy the verdicts into results/review_sheet.csv" }, icon("save", "sm"), "Write to review sheet"),
        h("a.btn", { href: "/api/reviews.csv" }, icon("download", "sm"), "All verdicts (CSV)"))),
    h("div.card", { style: { marginBottom: "16px" } }, h("div.card-b",
      h("div", { style: { display: "flex", gap: "18px", alignItems: "baseline", flexWrap: "wrap", marginBottom: "10px" } },
        h("b", { style: { fontSize: "18px" } }, `${done.length} of ${cases.length} reviewed`),
        h("span.state.real", `${count("real")} real`), h("span.state.artefact", `${count("artefact")} tracking error`), h("span.state.unsure", `${count("unsure")} unsure`),
        h("span.muted", { style: { marginLeft: "auto", fontSize: "12.5px" } }, "keys while reviewing: 1 real · 2 tracking error · 3 unsure · N next · P previous")),
      h("div.progress", bar("real", "var(--good)"), bar("artefact", "var(--muted)"), bar("unsure", "var(--near)")))),
    h("div", { style: { marginBottom: "12px" } }, seg([["sheet", `Review sheet (${cases.length})`], ["mine", `Every verdict (${Object.keys(reviews).length})`]], tab, (v) => { tab = v; store("reviewTab", v); draw(); })),
    body);
  draw();
  main.replaceChildren(page);
}
