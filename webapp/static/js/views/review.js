// Review: the team's hand review of near misses. Several people can review at once: "Start reviewing"
// asks the server for the next case of the sheet (results/review_sheet.csv) that nobody has judged and
// nobody else has open, and a verdict takes the case off everyone's list. Any near miss can also be
// judged from its own page; every verdict is listed here.

import { h, api, icon, num, clock, toast, queue, idToHref, seg, store } from "../lib.js";

const VERDICT = { real: "real", artefact: "tracking error", unsure: "unsure" };

export async function render(main) {
  const [cases, reviews, sites, claims, model] = await Promise.all([api.get("/api/handreview", { fresh: true }), api.get("/api/reviews", { fresh: true }),
    api.get("/api/sites"), api.get("/api/review/claims", { fresh: true }).catch(() => ({})), api.get("/api/review/model", { fresh: true }).catch(() => ({}))]);
  const siteName = Object.fromEntries(sites.sites.map((s) => [s.ds + "|" + s.site, `${s.name}, ${s.city}`]));
  const verdictOf = (c) => (c.id && reviews[c.id] && reviews[c.id].verdict) || null;
  const todo = cases.filter((c) => !verdictOf(c));
  const done = cases.filter(verdictOf);
  const count = (v) => cases.filter((c) => verdictOf(c) === v).length;
  let tab = store("reviewTab") || "todo";
  if (!["todo", "done", "all"].includes(tab)) tab = "todo";

  const start = async () => {
    try {
      const r = await api.post("/api/review/next", { by: store("reviewer") || "" });
      if (!r.id) return toast(r.left ? "Every case left is open by someone else right now. Try again in a minute." : "Every case of the sheet has a verdict.", "good");
      queue.set([r.id], "shared review");
      location.hash = idToHref(r.id);
    } catch (e) { toast(e.message, "bad"); }
  };
  const open = (c) => {
    if (!c.id) return toast("This case could not be matched to a near miss.", "bad");
    queue.set([c.id], "shared review");
    location.hash = idToHref(c.id);
  };
  const write = async () => {
    try {
      const r = await api.post("/api/handreview/write");
      toast(`Wrote ${r.written} verdicts into ${r.path}`, "good");
    } catch (e) { toast(e.message, "bad"); }
  };

  const caseCells = (c) => [
    h("td.mono", c.case),
    h("td.dim", siteName[c.ds + "|" + c.site] || `${c.ds} ${c.site}`),
    h("td", c.road_users.replace(/_/g, " ")),
    h("td.dim", c.change),
    h("td.n", c.gap ? num(+c.gap, 2) + " m" : "–"),
  ];
  const bar = (v, color) => h("i", { style: { width: (100 * count(v)) / Math.max(1, cases.length) + "%", background: color } });
  const body = h("div");
  function draw() {
    if (tab === "todo") {
      body.replaceChildren(todo.length ? h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "case"), h("th", "site"), h("th", "road users"), h("th", "the change that collides"), h("th.n", "closest"), h("th", "now"))),
        h("tbody", todo.map((c) => h("tr.go", { onclick: () => open(c) }, ...caseCells(c),
          h("td", claims[c.id] ? h("span.state.unsure", `open by ${claims[c.id]}`) : h("span.muted", "free"))))))) :
        h("div.empty", "Nothing left: every case of the sheet has a verdict."));
    } else if (tab === "done") {
      body.replaceChildren(done.length ? h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "case"), h("th", "verdict"), h("th", "site"), h("th", "road users"), h("th", "the change that collides"), h("th.n", "closest"), h("th", "by"), h("th", "when"))),
        h("tbody", done.map((c) => {
          const r = reviews[c.id];
          const [cs, site, ru, ch, gap] = caseCells(c);
          return h("tr.go", { onclick: () => open(c) }, cs, h("td", h("span.state." + r.verdict, VERDICT[r.verdict])), site, ru, ch, gap,
            h("td.dim", r.by || ""), h("td.muted", r.at || ""));
        })))) : h("div.empty", "No case of the sheet has a verdict yet."));
    } else {
      const rows = Object.entries(reviews).sort((x, y) => (y[1].at || "").localeCompare(x[1].at || ""));
      const all = rows.map(([k]) => k);
      body.replaceChildren(rows.length ? h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "verdict"), h("th", "recording"), h("th", "road users"), h("th.n", "time"), h("th", "note"), h("th", "by"), h("th", "when"))),
        h("tbody", rows.map(([k, v]) => {
          const [f, a, b, t] = k.split("|");
          return h("tr.go", { onclick: () => { queue.set(all, "every verdict"); location.hash = idToHref(k); } },
            h("td", h("span.state." + (v.verdict || "todo"), v.verdict ? VERDICT[v.verdict] : "note only")),
            h("td.mono", f), h("td.mono", `#${a} & #${b}`), h("td.n", clock(+t)), h("td.dim", v.note || ""), h("td.dim", v.by || ""), h("td.muted", v.at || ""));
        })))) : h("div.empty", "No verdicts yet. Open any near miss and press 1, 2 or 3."));
    }
  }

  const page = h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Hand review"), h("h1", "Are the near misses real?"),
        h("div.sub", "Watch each one, then say whether the two road users really came that close (real), whether the tracks are wrong (tracking error), or whether you cannot tell. ",
          "The whole team can review at once: each person gets a case nobody else has open, and a verdict takes it off everyone's list.")),
      h("div.right",
        h("button.btn.primary", { onclick: start }, icon("play", "sm"), todo.length ? (done.length ? "Continue reviewing" : "Start reviewing") : "All done"),
        h("button.btn", { onclick: write, title: "Copy the verdicts into results/review_sheet.csv" }, icon("save", "sm"), "Write to review sheet"),
        h("a.btn", { href: "/api/reviews.csv" }, icon("download", "sm"), "All verdicts (CSV)"))),
    h("div.card", { style: { marginBottom: "16px" } }, h("div.card-b",
      h("div", { style: { display: "flex", gap: "18px", alignItems: "baseline", flexWrap: "wrap", marginBottom: "10px" } },
        h("b", { style: { fontSize: "18px" } }, `${done.length} of ${cases.length} reviewed`),
        h("span.state.real", `${count("real")} real`), h("span.state.artefact", `${count("artefact")} tracking error`), h("span.state.unsure", `${count("unsure")} unsure`),
        Object.keys(claims).length ? h("span.muted", `${Object.keys(claims).length} open by someone right now`) : null,
        h("span.muted", { style: { marginLeft: "auto", fontSize: "12.5px" } }, "keys while reviewing: 1 real · 2 tracking error · 3 unsure · N next")),
      h("div.progress", bar("real", "var(--good)"), bar("artefact", "var(--muted)"), bar("unsure", "var(--near)")),
      h("p.muted", { style: { fontSize: "12.5px", margin: "10px 0 0" } }, model.usable
        ? `The verdict model has learnt from ${model.examples.real + model.examples.artefact} verdicts: right ${Math.round(100 * model.cv.accuracy)}% of the time on cases it did not see, against ${Math.round(100 * model.cv.always_commoner)}% for always guessing the commoner verdict. It hands out the cases it is least sure about first, and thinks ${model.likely_tracking_errors} of ${model.scored} near misses are tracking errors.`
        : model.examples ? `The verdict model starts learning once it has ${model.min_each} verdicts of each kind, real and tracking error (now ${model.examples.real} and ${model.examples.artefact}).`
        : "Every verdict also teaches a model which near misses are tracking errors; it starts once there are a few of each.")))),
    h("div", { style: { marginBottom: "12px" } }, seg([["todo", `To review (${todo.length})`], ["done", `Done (${done.length})`], ["all", `Every verdict (${Object.keys(reviews).length})`]],
      tab, (v) => { tab = v; store("reviewTab", v); draw(); })),
    body);
  draw();
  main.replaceChildren(page);
}
