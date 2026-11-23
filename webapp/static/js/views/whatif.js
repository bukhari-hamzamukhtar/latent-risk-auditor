// What if: run a scene again with part of its traffic changed, every road user reacting, and
// compare the near misses of the two worlds. For a traffic engineer or police officer asking
// "would slowing the motorcycles here help, or only move the risk somewhere else?"

import { h, api, icon, int, num, clock, toast, seg, store, clsLabel, who, secs, showTip, hideTip, tipRows } from "../lib.js";
import { ClipPlayer } from "../player.js";

const CLASSES = [["motorcycle", "motorcycles"], ["car", "cars"], ["bus", "buses"], ["truck", "trucks"], ["three_wheeler", "three-wheelers"],
  ["bicycle", "cyclists"], ["pedestrian", "pedestrians"], ["all", "everyone"]];
const CHANGES = [["kmh", "Slower by"], ["cap_kmh", "Speed limit"], ["factor", "Share of their speed"]];

export async function render(main, kind, value) {
  if (kind === "run") return result(main, value);
  return lab(main, kind === "site" ? value : null);
}

// ---------------------------------------------------------------- the lab: set up a what-if

async function lab(main, siteKey) {
  const [sitesResp, past, status] = await Promise.all([api.get("/api/sites"), api.get("/api/scenarios", { fresh: true }), api.get("/api/status", { fresh: true })]);
  const sites = sitesResp.sites.filter((s) => s.recordings && s.recordings.length);
  const st = store("whatif.form") || {};
  let site = sites.find((s) => s.key === (siteKey || st.site)) || sites[0];
  let rec = site.recordings.find((r) => r.file === st.file) || busiest(site);
  let who_ = st.who || "motorcycle", how = st.how || "kmh", amount = st.amount != null ? st.amount : 5, minutes = st.minutes || 5;
  let start = st.file === rec.file && st.start != null ? st.start : suggestStart(site, rec);

  const form = h("div.card-b", { style: { display: "grid", gap: "16px" } });
  const progress = h("div");
  const pastBox = h("div");
  main.replaceChildren(h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "What if"), h("h1", "What if part of the traffic behaved differently?"),
        h("div.sub", "Pick a place, a stretch of its footage and a change, for example every motorcycle 5 km/h slower. ",
          "The scene is run twice by the world model, once as it was and once with the change, and every other road user reacts to it: ",
          "the car behind a slower motorcycle brakes, and a motorcycle that arrives later meets different traffic. Then the near misses of the two worlds are compared."))),
    h("div.cols-2", { style: { alignItems: "start" } },
      h("div.card", h("div.card-h", h("h3", "Set up the what-if")), form),
      h("div", { style: { display: "grid", gap: "14px" } }, progress, howItWorks())),
    h("div", { style: { marginTop: "22px" } }, pastBox)));

  function save() { store("whatif.form", { site: site.key, file: rec.file, who: who_, how, amount, minutes, start }); }

  function draw() {
    const siteSel = h("select", { onchange: (e) => { site = sites.find((s) => s.key === e.target.value); rec = busiest(site); start = suggestStart(site, rec); save(); draw(); } },
      sites.map((s) => h("option", { value: s.key, selected: s.key === site.key }, `${s.name}, ${s.city} (${s.country})`)));
    const recSel = h("select", { onchange: (e) => { rec = site.recordings.find((r) => r.file === e.target.value); start = suggestStart(site, rec); save(); draw(); } },
      site.recordings.map((r) => h("option", { value: r.file, selected: r.file === rec.file }, `${r.name}${r.when ? " · " + r.when : ""} · ${clock(r.duration, r.duration > 3600)} · ${int(r.near)} near misses`)));
    const maxStart = Math.max(0, Math.floor((rec.duration - 60 * minutes) / 60));
    const startIn = h("input", { type: "range", min: 0, max: Math.max(1, Math.floor(rec.duration / 60) - 1), step: 1, value: Math.round(start / 60),
      oninput: (e) => { start = 60 * Number(e.target.value); startLab.textContent = clock(start) + " to " + clock(Math.min(rec.duration, start + 60 * minutes)); save(); } });
    const startLab = h("b", clock(start) + " to " + clock(Math.min(rec.duration, start + 60 * minutes)));
    const amountIn = h("input", { type: "text", value: String(amount), style: { width: "90px" },
      oninput: (e) => { amount = Number(e.target.value); save(); } });
    const unit = { kmh: "km/h", cap_kmh: "km/h at most", factor: "% of their own speed" }[how];
    form.replaceChildren(
      field("Place", siteSel),
      field("Recording", recSel),
      field("Stretch of footage", h("div", { style: { display: "grid", gap: "6px" } },
        seg([[2, "2 min"], [5, "5 min"], [10, "10 min"]], minutes, (v) => { minutes = v; save(); draw(); }, "sm"),
        startIn, h("div.muted", { style: { fontSize: "12.5px" } }, "from ", startLab,
          maxStart < Math.round(start / 60) ? " (the recording ends sooner, so the stretch is shorter)" : ""))),
      field("Who changes", seg(CLASSES, who_, (v) => { who_ = v; save(); }, "sm.wrap")),
      field("The change", h("div", { style: { display: "grid", gap: "8px" } },
        seg(CHANGES, how, (v) => { how = v; amount = { kmh: 5, cap_kmh: 30, factor: 80 }[v]; save(); draw(); }, "sm"),
        h("div", { style: { display: "flex", gap: "8px", alignItems: "center" } }, amountIn, h("span.muted", unit)),
        h("div.muted", { style: { fontSize: "12.5px" } },
          "Only changes that slow traffic down: on the path it really took, a faster road user cannot overtake the one in front, so a world where it speeds up would be made up."))),
      h("div", { style: { display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" } },
        h("button.btn.primary", { onclick: startRun, disabled: !!status.public }, icon("play", "sm"), "Run both worlds"),
        h("span.muted", { style: { fontSize: "12.5px" } }, status.public ? "Running a what-if works on the local version of the app." :
          `Takes about ${minutes <= 2 ? "3 to 5" : minutes <= 5 ? "5 to 10" : "10 to 20"} minutes on this laptop: both worlds are simulated and then audited in full.`)));
  }

  async function startRun() {
    const body = { file: rec.file, t0: start, minutes, who: who_ };
    if (how === "kmh") body.kmh = -Math.abs(amount);
    else if (how === "cap_kmh") body.cap_kmh = amount;
    else body.factor = amount / 100;
    try {
      const j = await api.post("/api/scenarios", body);
      if (j.done) { location.hash = "#/whatif/run/" + encodeURIComponent(j.tag); return; }
      follow(j.id, j.tag);
    } catch (e) { toast(e.message, "bad"); }
  }

  let timer = null;
  function follow(jid, tag) {
    const tick = async () => {
      let j;
      try { j = await api.get("/api/jobs/" + jid, { fresh: true }); } catch (e) { timer = setTimeout(tick, 3000); return; }
      progress.replaceChildren(h("div.card", h("div.card-b", { style: { display: "grid", gap: "8px" } },
        h("b", "Running: " + (j.params.who === "all" ? "everyone" : "every " + clsLabel(j.params.who))),
        h("div", { style: { display: "flex", justifyContent: "space-between", fontSize: "13px" } }, h("span", j.stage_label || (j.state === "queued" ? "Waiting its turn" : "Starting")), h("span.muted", j.state)),
        h("div.progress", h("i", { style: { width: ({ world1: 25, world2: 65, compare: 90, done: 100 }[j.stage] || 8) + "%", background: "var(--accent)" } })),
        j.log && j.log.length ? h("pre.log", j.log.slice(-6).join("\n")) : null,
        h("button.btn.sm", { onclick: async () => { await api.post(`/api/jobs/${jid}/cancel`); clearTimeout(timer); progress.replaceChildren(); } }, icon("x", "sm"), "Cancel"))));
      if (j.state === "done") { location.hash = "#/whatif/run/" + encodeURIComponent(tag); return; }
      if (j.state === "failed" || j.state === "cancelled" || j.state === "interrupted") { toast("The what-if stopped: " + j.state, "bad"); return; }
      timer = setTimeout(tick, 2500);
    };
    tick();
  }

  function drawPast() {
    if (!past.length) { pastBox.replaceChildren(); return; }
    pastBox.replaceChildren(
      h("div.section-h", h("h2", "What-ifs already run"), h("span.muted", int(past.length))),
      h("div.table-wrap", h("table.t",
        h("thead", h("tr", h("th", "change"), h("th", "place"), h("th", "stretch"), h("th.n", "near misses as it was"), h("th.n", "with the change"),
          h("th.n", "new"), h("th.n", "gone"), h("th", "verdict"))),
        h("tbody", past.map((p) => h("tr.go", { onclick: () => (location.hash = "#/whatif/run/" + encodeURIComponent(p.tag)) },
          h("td", h("b", cap(p.label))), h("td", `${p.site_name}, ${p.city}`), h("td.muted", `${p.recording}, ${clock(p.t0)} to ${clock(p.t1)}`),
          h("td.n", int(p.base)), h("td.n", int(p.change)), h("td.n", int(p.new)), h("td.n", int(p.gone)), h("td", verdictChip(p.base, p.change, p.p))))))));
  }
  draw(); drawPast();
  return () => clearTimeout(timer);
}

function field(label, control) {
  return h("label", { style: { display: "grid", gap: "6px" } }, h("span.muted", { style: { fontSize: "12.5px", fontWeight: 600 } }, label), control);
}

function busiest(site) {
  return [...site.recordings].sort((a, b) => (b.near || 0) - (a.near || 0))[0];
}

function suggestStart(site, rec) {
  // a stretch around the place's riskiest moment in this recording, else the start
  const m = (site.top_moments || []).find((x) => x.file === rec.file);
  return m ? Math.max(0, Math.floor((m.t0 - 60) / 60) * 60) : 0;
}

function howItWorks() {
  return h("div.card", h("div.card-h", h("h3", "How the two worlds are made")), h("div.card-b", { style: { display: "grid", gap: "8px", fontSize: "13px" } },
    h("p", "Every road user keeps the path it really took. Along it, it keeps to its own recorded timetable as long as nobody is in its way; with no change at all, the world is the recording to the centimetre."),
    h("p", "With the change, those changed follow their recorded speed made slower. Everyone looks up to 3 seconds ahead: one catching up follows the one in front, and at a crossing whoever gets there first goes while the other waits. Once the way is clear it speeds up again and carries on with its own timetable, a little later."),
    h("p", "Both worlds then go through the same audit as the real footage, and their near misses are compared pair by pair, because the road users are the same people in both."),
    h("p.muted", "One stretch of one place is one measurement. The page says how likely a difference this size is by chance, so a small difference is not read as a finding.")));
}

function verdictChip(base, change, p) {
  if (p < 0.05 && change < base) return h("span.badge.good", "fewer, clearly");
  if (p < 0.05 && change > base) return h("span.badge.s2", "more, clearly");
  return h("span.badge.info", "no clear difference");
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// ---------------------------------------------------------------- the result: both worlds

async function result(main, tag) {
  const d = await api.get("/api/scenario/" + encodeURIComponent(tag), { fresh: true });
  const B = d.worlds.base, C = d.worlds.change, cmp = d.compare;

  const screenA = h("div.screen"), screenB = h("div.screen");
  const pA = new ClipPlayer(screenA, { label: "As it was (world model, no change)" });
  const pB = new ClipPlayer(screenB, { label: "With the change: " + d.label });
  await Promise.all([pA.load(B.track_file), pB.load(C.track_file)]);
  const t0 = Math.max(pA.meta.t0, pB.meta.t0), t1 = Math.min(pA.meta.t1, pB.meta.t1);
  let t = t0, playing = false, speed = store("whatifSpeed") || 2;

  // ------------------------------------------------ headline
  const diff = C.near_misses - B.near_misses;
  const verdict = cmp.sign_test_p < 0.05
    ? (diff < 0 ? `Fewer near misses with the change: ${int(cmp.gone)} are gone and ${int(cmp.new)} are new. A split this uneven would come about by chance ${chance(cmp.sign_test_p)}.`
      : `More near misses with the change: ${int(cmp.new)} are new and ${int(cmp.gone)} are gone. A split this uneven would come about by chance ${chance(cmp.sign_test_p)}.`)
    : `No clear difference in this stretch: ${int(cmp.new)} near misses are new and ${int(cmp.gone)} are gone, a split that comes about by chance ${chance(cmp.sign_test_p)}. A longer stretch, or another time of day, says more.`;
  const pace = (w, g) => (w.pace_kmh && w.pace_kmh[g] != null ? num(w.pace_kmh[g], 1) + " km/h" : "–");
  const changedName = d.who === "all" ? "everyone" : (CLASSES.find((c) => c[0] === d.who) || [0, d.who])[1];

  // ------------------------------------------------ shared transport
  const span = t1 - t0;
  const pos = (x) => (100 * (x - t0)) / span + "%";
  const done = h("div.done"), knob = h("div.knob");
  const ticks = [
    ...pB.events.filter((e) => e.status === "new").map((e) => tickEl(e, "new", "#ff8f3f")),
    ...pA.events.filter((e) => e.status === "gone").map((e) => tickEl(e, "gone", "#34d399")),
  ];
  function tickEl(e, kind, col) {
    const el = h("div.tick", { style: { left: pos(e.t), background: col } });
    el.addEventListener("mousemove", (m) => showTip(m.clientX, m.clientY, tipRows(`${clsLabel(e.ac)} and ${clsLabel(e.bc)}`,
      [["", kind === "new" ? "new with the change" : "gone with the change"], ["at", clock(e.t)], ["closest", secs(e.timing, 2)]])));
    el.addEventListener("mouseleave", hideTip);
    return el;
  }
  const timeline = h("div.timeline", { role: "slider", "aria-label": "position in both worlds", tabindex: "0" }, h("div.rail"), done, ...ticks, knob);
  const seekFrom = (clientX) => { const rr = timeline.getBoundingClientRect(); seek(t0 + Math.max(0, Math.min(1, (clientX - rr.left) / rr.width)) * span); };
  let dragging = false;
  timeline.addEventListener("pointerdown", (e) => { dragging = true; timeline.setPointerCapture(e.pointerId); seekFrom(e.clientX); });
  timeline.addEventListener("pointermove", (e) => dragging && seekFrom(e.clientX));
  timeline.addEventListener("pointerup", () => (dragging = false));
  const timeEl = h("span.time");
  const playBtn = h("button.play-btn", { title: "Play or pause both (Space)", onclick: () => setPlay(!playing) }, icon("play"));
  function setPlay(on) { playing = on; playBtn.firstChild.firstChild.setAttribute("href", on ? "#i-pause" : "#i-play"); }
  function seek(x) {
    t = Math.max(t0, Math.min(t1, x));
    pA.seek(t); pB.seek(t);
    upd();
  }
  function upd() {
    done.style.width = pos(t); knob.style.left = pos(t);
    timeEl.textContent = `${clock(t)} / ${clock(t1)}`;
  }

  // ------------------------------------------------ lists
  const row = (it, kind) => {
    const el = h("button.alert.s" + sevOf(it), { type: "button" }, h("i"),
      h("div.a-b",
        h("div.a-top", h("span", clock(it.t)), h("span.ago", h("span.sev.s" + sevOf(it), secs(timingOf(it), 2)))),
        h("div.a-mid", who(it.a_cls, it.a), h("span.muted", "&"), who(it.b_cls, it.b)),
        h("div.a-low", kind === "new" ? "new with the change" : "gone with the change", it.involves_changed ? "" : " · neither of them was changed")));
    el.addEventListener("click", () => { seek(it.t - 3); setPlay(true); });
    return el;
  };
  const newItems = C.items.filter((i) => i.status === "new").sort((a, b) => a.t - b.t);
  const goneItems = B.items.filter((i) => i.status === "gone").sort((a, b) => a.t - b.t);
  const pairs = [...new Set([...Object.keys(B.by_pair), ...Object.keys(C.by_pair)])]
    .sort((a, b) => (C.by_pair[b] || 0) + (B.by_pair[b] || 0) - (C.by_pair[a] || 0) - (B.by_pair[a] || 0));

  main.replaceChildren(h("div.page",
    h("div.crumbs", h("a", { href: "#/whatif" }, "What if"), icon("right", "sm"), h("a", { href: "#/site/" + d.site.key }, d.site.name + ", " + d.site.city), icon("right", "sm"), d.recording_name),
    h("div.site-head",
      h("div", h("div.eyebrow", "What if"), h("h1", cap(d.label)),
        h("div.sub", h("span.chip", d.site.sensor), h("span", `${d.site.name}, ${d.site.city}, ${d.recording_name}, ${clock(d.t0)} to ${clock(d.t1)}`))),
      h("div.right", h("a.btn", { href: "#/whatif/site/" + d.site.key }, icon("sparkle", "sm"), "Another what-if here"))),
    h("div.note", { style: { marginBottom: "14px", fontSize: "14px" } }, verdict),
    C.contacts - B.contacts >= 3 ? h("div.note.warn", { style: { marginBottom: "14px" } },
      `Read this one with care: with the change the world model could not avoid ${int(C.contacts)} contacts (${int(B.contacts)} without it). `,
      "Road users can brake and move up to 1.5 m sideways off the path they really took, but a car may not pull out to pass a slowed vehicle straight ahead of it. ",
      "Where vehicles weave past each other, as in lane-less traffic, some near misses here may really be a pass the model could not make.") : null,
    h("div.kpis", { style: { marginBottom: "16px" } },
      kpi("Near misses as it was", int(B.near_misses), `${int(B.encounters)} encounters examined`),
      kpi("With the change", int(C.near_misses), (diff > 0 ? "+" : "") + int(diff) + " against as it was"),
      kpi("New and gone", `${int(cmp.new)} / ${int(cmp.gone)}`, `${int(cmp.kept)} the same pairs in both`),
      kpi(`Speed of ${changedName}`, pace(C, "changed"), "was " + pace(B, "changed")),
      kpi("Speed of everyone else", pace(C, "others"), "was " + pace(B, "others")),
      kpi("Contacts the model could not avoid", `${int(B.contacts)} / ${int(C.contacts)}`, "as it was / with the change")),
    h("div.cols-2", screenA, screenB),
    h("div.transport",
      playBtn,
      h("button.icon-btn", { title: "Back 10 s", onclick: () => seek(t - 10) }, icon("back")),
      h("button.icon-btn", { title: "Forward 10 s", onclick: () => seek(t + 10) }, icon("fwd")),
      timeEl, timeline,
      seg([[0.5, "½×"], [1, "1×"], [2, "2×"], [4, "4×"], [8, "8×"]], speed, (v) => { speed = v; store("whatifSpeed", v); }, "sm")),
    h("p.muted", { style: { fontSize: "12.5px", marginTop: "8px" } },
      "Both worlds play on one clock. Marks on the timeline: orange, a near miss that only happens with the change; green, one the change takes away. ",
      "Rings in the pictures mark each world's near misses as they happen."),
    h("div.cols-2", { style: { marginTop: "18px", alignItems: "start" } },
      h("div",
        h("div.section-h", h("h2", { style: { fontSize: "16px" } }, "New with the change"), h("span.muted", int(newItems.length))),
        h("div.feed", newItems.length ? newItems.map((i) => row(i, "new")) : h("div.empty", "None."))),
      h("div",
        h("div.section-h", h("h2", { style: { fontSize: "16px" } }, "Gone with the change"), h("span.muted", int(goneItems.length))),
        h("div.feed", goneItems.length ? goneItems.map((i) => row(i, "gone")) : h("div.empty", "None.")))),
    h("div.cols-2", { style: { marginTop: "18px", alignItems: "start" } },
      h("div.card", h("div.card-h", h("h3", "Between whom")), h("div.card-b", { style: { overflowX: "auto" } },
        h("table.t", h("thead", h("tr", h("th", "pair"), h("th.n", "as it was"), h("th.n", "with the change"), h("th.n", "difference"))),
          h("tbody", pairs.map((p) => h("tr", h("td", p.replace(/three_wheeler/g, "three-wheeler").replace(/bicycle/g, "cyclist")),
            h("td.n", int(B.by_pair[p] || 0)), h("td.n", int(C.by_pair[p] || 0)), h("td.n", signedInt((C.by_pair[p] || 0) - (B.by_pair[p] || 0))))))))),
      h("div.card", h("div.card-h", h("h3", "What would have caused the crash")), h("div.card-b", { style: { overflowX: "auto" } },
        h("table.t", h("thead", h("tr", h("th", "kind"), h("th.n", "as it was"), h("th.n", "with the change"))),
          h("tbody", [["timing", "arriving a little earlier or later"], ["braking", "braking a little later"], ["both", "either"]].map(([k, l]) =>
            h("tr", h("td", l), h("td.n", int(B.by_kind[k] || 0)), h("td.n", int(C.by_kind[k] || 0)))))),
        h("p.muted", { style: { fontSize: "12.5px", marginTop: "10px" } },
          `Boxes in this footage overlap by up to ${num(100 * (d.accepted_overlap_m || 0), 0)} cm when road users squeeze past each other, so the world model only treats a deeper overlap as a crash to avoid. `,
          "A contact the model could not avoid is counted, not hidden: it means the model's reaction was not enough there.")))),
    h("div.note", { style: { marginTop: "18px", fontSize: "12.5px" } },
      "What the world model cannot do: road users keep close to the paths they really took (they may move up to 1.5 m sideways to avoid a conflict, within their turning limit), so nobody changes lane or overtakes; the change applies from the start of the stretch; ",
      "and it reacts the way the fitted car-following model says, not the way one particular driver would. Both worlds share these limits, so the difference between them is the change.")));
  upd();

  // ------------------------------------------------ one clock for both
  let raf = 0, last = performance.now();
  const loop = (now) => {
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (playing) {
      const next = t + dt * speed;
      if (pA.stream.ready(next) && pB.stream.ready(next)) {
        t = Math.min(t1, next);
        pA.t = t; pB.t = t;
        if (t >= t1) setPlay(false);
        upd();
      } else { pA.stream.prefetch(next); pB.stream.prefetch(next); }
    }
    pA.tick(0); pB.tick(0);
    raf = requestAnimationFrame(loop);
  };
  pA.seek(t); pB.seek(t);
  raf = requestAnimationFrame(loop);
  setPlay(true);
  const keys = (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.code === "Space") { e.preventDefault(); setPlay(!playing); }
    else if (e.key === "ArrowLeft") seek(t - (e.shiftKey ? 5 : 0.5));
    else if (e.key === "ArrowRight") seek(t + (e.shiftKey ? 5 : 0.5));
  };
  document.addEventListener("keydown", keys);
  return () => { cancelAnimationFrame(raf); document.removeEventListener("keydown", keys); pA.destroy(); pB.destroy(); };
}

function kpi(label, value, small) {
  return h("div.kpi", h("span", label), h("b", value), small ? h("small", small) : null);
}
function timingOf(it) {
  const v = [it.shift_s, it.brake_s].filter((x) => x != null);
  return v.length ? Math.min(...v) : null;
}
function sevOf(it) {
  const x = timingOf(it);
  return x == null ? 1 : x <= 0.1 ? 3 : x <= 0.25 ? 2 : 1;
}
function signedInt(v) { return (v > 0 ? "+" : "") + int(v); }
function chance(p) {
  if (p >= 0.5) return "more often than not";
  if (p >= 0.2) return `about 1 time in ${Math.round(1 / p)}`;
  if (p >= 0.001) return `about 1 time in ${Math.round(1 / p)}`;
  return "less than 1 time in 1000";
}
