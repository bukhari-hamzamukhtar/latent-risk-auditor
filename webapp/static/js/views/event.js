// One near miss: what happened beside the smallest change that makes it a crash, a what-if lab
// that replays any change through the audit's own engine, and the reviewer's verdict.

import { h, api, icon, num, secs, signed, clock, who, clsLabel, clsOf, seg, store, queue, idToHref, toast, debounce, SEV, realTime } from "../lib.js";
import { Scene } from "../scene.js";
import { gapChart } from "../charts.js";

const RANGE = { shift: [0, 1.5, 0.01, "s"], brake: [0, 1.5, 0.01, "s"], speed: [0, 15, 0.1, "km/h"], steer: [0, 1.5, 0.05, "m"] };
const DIRS = { shift: [["later", "later"], ["earlier", "earlier"]], brake: [["later", "later"]], speed: [["faster", "faster"], ["slower", "slower"]], steer: [["left", "to the left"], ["right", "to the right"]] };
const VERB = { shift: "arriving", brake: "braking", speed: "going", steer: "drifting" };

export async function render(main, file, a, b, t) {
  a = +a; b = +b; t = +t;
  const id = `${file}|${a}|${b}|${t.toFixed(2)}`;
  const [ev, reviews] = await Promise.all([api.get(`/api/event?file=${encodeURIComponent(file)}&a=${a}&b=${b}&t=${t}`), api.get("/api/reviews", { fresh: true })]);
  const n = ev.agents[0] ? ev.agents[0].x.length : 0;
  const T = Array.from({ length: n }, (_, i) => ev.t0 + i / ev.hz);
  const tEnd = T[n - 1];
  const A = ev.agents.find((g) => g.role === "A"), B = ev.agents.find((g) => g.role === "B");
  const role = { A, B };
  const sev = ev.timing <= 0.1 ? 3 : ev.timing <= 0.25 ? 2 : ev.timing <= 0.5 ? 1 : 0;
  const nameOf = (r) => `${clsLabel(role[r].cls)} #${role[r].id}`;

  // the audit's smallest change: the smallest timing or braking change, on either road user
  const tb = ev.changes.filter((c) => c.change === "shift" || c.change === "brake").sort((x, y) => x.amount - y.amount);
  const chosen = tb[0] || ev.changes[0] || { change: "shift", who: "A", amount: 0.3, direction: "later" };
  const st = {
    t: ev.t0, playing: true, speed: store("evSpeed") || 0.5,
    mode: store("evMode") || "side",
    lab: { who: chosen.who, change: chosen.change, direction: chosen.direction, amount: Math.min(RANGE[chosen.change][1], Math.max(0, chosen.amount || 0)) },
    wi: ev.changed ? { path: ev.changed, gap: ev.gap_changed, hit: ev.contact != null, contact: ev.contact, min_gap: 0 } : null,
  };

  // ------------------------------------------------ the two views
  const cvReal = h("canvas"), cvWhat = h("canvas");
  const flash = h("div.verdict-flash", { hidden: true });
  const whatLabel = h("span", "");
  const viewReal = h("div.view.real", cvReal, h("div.vlabel", h("i.dot", { style: { background: "#e9edf2" } }), "What happened"));
  const viewWhat = h("div.view.whatif", cvWhat, h("div.vlabel", h("i.dot", { style: { background: "#ff5ca8" } }), whatLabel), flash);
  const views = h("div.views" + (st.mode === "overlay" ? ".overlay" : ""), viewReal, viewWhat);
  const sReal = new Scene(cvReal, { dim: 0.92 }), sWhat = new Scene(cvWhat, { dim: 0.92 });
  sReal.link(sWhat);
  const flashReal = h("div.verdict-flash", { hidden: true });
  viewReal.append(flashReal);

  const idx = (tt) => (tt - ev.t0) * ev.hz;
  const sample = (g, tt) => {
    const u = idx(tt), i0 = Math.max(0, Math.min(n - 1, Math.floor(u))), i1 = Math.min(n - 1, i0 + 1), f = Math.max(0, Math.min(1, u - i0));
    const x0 = g.x[i0], x1 = g.x[i1], y0 = g.y[i0], y1 = g.y[i1];
    if (x0 == null || y0 == null) return null;
    const xx = x1 == null ? x0 : x0 + (x1 - x0) * f, yy = y1 == null ? y0 : y0 + (y1 - y0) * f;
    let h0 = g.h[i0] || 0, h1 = g.h[i1] == null ? h0 : g.h[i1];
    let dh = h1 - h0; if (dh > Math.PI) dh -= 2 * Math.PI; if (dh < -Math.PI) dh += 2 * Math.PI;
    return [xx, yy, h0 + dh * f];
  };
  const trailOf = (g, tt, back = 3) => {
    const pts = [], i1 = Math.floor(idx(tt));
    for (let i = Math.max(0, i1 - back * ev.hz); i <= Math.min(n - 1, i1); i++) pts.push([g.x[i], g.y[i]]);
    const p = sample(g, tt); if (p) pts.push([p[0], p[1]]);
    return pts;
  };

  function drawCommon(S, { whatif }) {
    const tt = st.t;
    for (const g of ev.agents) {                             // everyone else, as recorded
      if (g.role) continue;
      const p = sample(g, tt);
      if (p) S.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { alpha: 0.85 });
    }
    const changed = whatif && st.wi ? st.wi.path.role : null;
    for (const r of ["A", "B"]) {
      const g = role[r];
      if (!g) continue;
      if (r === changed) {
        const pw = st.wi.path;
        const real = sample(g, tt);
        if (real) S.agent(real[0], real[1], real[2], g.L, g.W, g.cls, { ghost: true, alpha: 0.55 });
        S.trail(trailOf(pw, tt), "#ff5ca8", { alpha: 0.9, width: 2.4 });
        const p = sample(pw, tt);
        if (p) { const q = S.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { highlight: true }); if (q) S.chip(q[0], q[1], r + " · what-if", { border: "#ff5ca8", dy: r === "A" ? -22 : 24 }); }
      } else {
        S.trail(trailOf(g, tt), clsOf(g.cls).color, { alpha: 0.85, width: 2.2 });
        const p = sample(g, tt);
        if (p) { const q = S.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { highlight: true }); if (q) S.chip(q[0], q[1], `${r} · ${clsLabel(g.cls)} #${g.id}`, { dy: r === "A" ? -22 : 24 }); }
      }
    }
  }
  function drawContact(S, path, contact) {
    if (contact == null || st.t < contact - 0.05) return;
    const pr = sample(path, contact), other = role[path.role === "A" ? "B" : "A"], po = sample(other, contact);
    if (!pr || !po) return;
    const x = (pr[0] + po[0]) / 2, y = (pr[1] + po[1]) / 2;
    const k = Math.min(1, (st.t - contact) / 0.8);
    S.ring(x, y, 1 + 3.5 * k, "#ff4d5e", { width: 3, alpha: 1 - 0.6 * k });
    S.ring(x, y, 0.6, "#ff4d5e", { fill: "rgba(255,77,94,.55)", width: 1.5 });
  }
  sReal.paint = (ctx, S) => {
    drawCommon(S, { whatif: false });
    if (st.mode === "overlay" && st.wi) {
      const g = role[st.wi.path.role];
      S.trail(trailOf(st.wi.path, st.t), "#ff5ca8", { alpha: 0.9, width: 2.2, dash: [5, 4] });
      const p = sample(st.wi.path, st.t);
      if (p && g) S.agent(p[0], p[1], p[2], g.L, g.W, g.cls, { ghost: true });
      if (st.wi.hit) drawContact(S, st.wi.path, st.wi.contact);
    }
  };
  sWhat.paint = (ctx, S) => {
    drawCommon(S, { whatif: true });
    if (st.wi && st.wi.hit) drawContact(S, st.wi.path, st.wi.contact);
  };

  // ------------------------------------------------ transport
  const time = h("span.time");
  const done = h("div.done"), knob = h("div.knob");
  const pos = (tt) => (100 * (tt - ev.t0)) / (tEnd - ev.t0) + "%";
  const hitMark = h("div.mark.hit", h("span", { style: { top: "34px" } }, "contact"));
  const timeline = h("div.timeline", h("div.rail"), done, h("div.mark.star", { style: { left: pos(0) } }, h("span", "closest")), hitMark, knob);
  const seekFrom = (cx) => { const r = timeline.getBoundingClientRect(); seek(ev.t0 + Math.max(0, Math.min(1, (cx - r.left) / r.width)) * (tEnd - ev.t0)); };
  let drag = false;
  timeline.addEventListener("pointerdown", (e) => { drag = true; timeline.setPointerCapture(e.pointerId); seekFrom(e.clientX); setPlay(false); });
  timeline.addEventListener("pointermove", (e) => drag && seekFrom(e.clientX));
  timeline.addEventListener("pointerup", () => (drag = false));
  const playBtn = h("button.play-btn", { title: "Play or pause (Space)", onclick: () => setPlay(!st.playing) }, icon("pause"));
  function setPlay(v) {
    st.playing = v;
    if (v && st.t >= tEnd - 1e-6) st.t = ev.t0;
    playBtn.firstChild.firstChild.setAttribute("href", v ? "#i-pause" : "#i-play");
  }
  function seek(tt) { st.t = Math.max(ev.t0, Math.min(tEnd, tt)); redraw(); }

  // ------------------------------------------------ the gap chart
  const chart = gapChart({ t: T, real: ev.gap_real || [], whatif: st.wi ? st.wi.gap : null, contact: st.wi && st.wi.hit ? st.wi.contact : null, onSeek: (tt) => { setPlay(false); seek(tt); } });

  // ------------------------------------------------ what-if lab
  const resultEl = h("div.result.wait", "…");
  const amountOut = h("output");
  const slider = h("input", { type: "range", "aria-label": "size of the change" });
  const whoSeg = h("div"), changeSeg = h("div"), dirSeg = h("div");
  const assume = h("p.muted", { style: { fontSize: "12px", margin: 0 } });
  function syncLab() {
    const L = st.lab, [lo, hi, step, unit] = RANGE[L.change];
    whoSeg.replaceChildren(seg([["A", "A · " + nameOf("A")], ["B", "B · " + nameOf("B")]], L.who, (v) => { L.who = v; run(); }, "sm"));
    changeSeg.replaceChildren(seg([["shift", "Timing"], ["brake", "Braking"], ["speed", "Speed"], ["steer", "Drift"]], L.change, (v) => {
      L.change = v; L.direction = DIRS[v][0][0];
      L.amount = Math.min(RANGE[v][1], v === "speed" ? 3 : v === "steer" ? 0.5 : 0.3);
      syncLab(); run();
    }, "sm"));
    dirSeg.replaceChildren(seg(DIRS[L.change], L.direction, (v) => { L.direction = v; run(); }, "sm"));
    Object.assign(slider, { min: lo, max: hi, step });
    slider.value = L.amount;
    amountOut.textContent = num(L.amount, step < 0.05 ? 2 : 1) + " " + unit;
    assume.textContent = "";
    for (const b of changeList.querySelectorAll("button")) b.classList.toggle("on", b.dataset.k === `${L.change}|${L.who}|${L.direction}` && Math.abs(+b.dataset.v - L.amount) < 1e-6);
  }
  slider.addEventListener("input", () => {
    const [, , step, unit] = RANGE[st.lab.change];
    st.lab.amount = +slider.value;
    amountOut.textContent = num(st.lab.amount, step < 0.05 ? 2 : 1) + " " + unit;
    run();
  });
  let reqN = 0;
  const run = debounce(async () => {
    const L = st.lab, my = ++reqN;
    resultEl.className = "result wait"; resultEl.replaceChildren(h("div.spinner", { style: { width: "16px", height: "16px", borderWidth: "2px" } }), "replaying…");
    try {
      const r = await api.post("/api/whatif", { file, a, b, t, who: L.who, change: L.change, amount: L.amount, direction: L.direction });
      if (my !== reqN) return;
      applyWhatif(r);
    } catch (e) { resultEl.className = "result wait"; resultEl.textContent = e.message; }
  }, 110);
  function applyWhatif(r) {
    st.wi = { path: r.path, gap: r.gap, hit: r.hit, contact: r.contact, min_gap: r.min_gap, why: r.why };
    const L = st.lab, unit = RANGE[L.change][3];
    const desc = `${nameOf(L.who)} ${VERB[L.change]} ${num(L.amount, unit === "s" ? 2 : 1)} ${unit} ${L.change === "steer" ? (L.direction === "left" ? "to the left" : "to the right") : L.change === "speed" ? L.direction : L.direction}`;
    whatLabel.textContent = "What if: " + desc;
    if (r.why) { resultEl.className = "result wait"; resultEl.replaceChildren(icon("info", "sm"), r.why); }
    else if (r.hit) { resultEl.className = "result hit"; resultEl.replaceChildren(icon("alert", "sm"), `They collide, ${secs(Math.abs(r.contact), 1)} ${r.contact >= 0 ? "after" : "before"} the closest moment`); }
    else { resultEl.className = "result miss"; resultEl.replaceChildren(icon("check", "sm"), `No contact. Closest ${num(r.min_gap, 2)} m`); }
    chart.setWhatif(r.gap, r.hit ? r.contact : null);
    hitMark.hidden = !r.hit;
    if (r.hit) hitMark.style.left = pos(r.contact);
    flash.hidden = false;
    flash.className = "verdict-flash " + (r.hit ? "hit" : "miss");
    flash.textContent = r.hit ? "collision" : r.why ? "change not possible" : `clear by ${num(r.min_gap, 2)} m`;
    syncLabButtons();
    redraw();
  }
  function syncLabButtons() {
    const L = st.lab;
    for (const b of changeList.querySelectorAll("button")) b.classList.toggle("on", b.dataset.k === `${L.change}|${L.who}|${L.direction}` && Math.abs(+b.dataset.v - L.amount) < 1e-6);
  }

  // every change the audit found that collides
  const FAM = { shift: "arriving", brake: "braking later", speed: "speed", steer: "drift" };
  const changeList = h("div.changes", ev.changes.length ? ev.changes.map((c) => {
    const unit = RANGE[c.change][3];
    const b = h("button", { type: "button", dataset: { k: `${c.change}|${c.who}|${c.direction}`, v: c.amount } },
      h("span", who(role[c.who].cls, role[c.who].id), h("span.muted", " " + (c.change === "shift" ? `arriving ${c.direction}` : c.change === "speed" ? c.direction : FAM[c.change]))),
      h("span.v", num(c.amount, unit === "s" ? 2 : 1) + " " + unit),
      icon("right", "sm"));
    b.addEventListener("click", () => { Object.assign(st.lab, { who: c.who, change: c.change, direction: c.direction, amount: c.amount }); syncLab(); run(); setPlay(true); st.t = ev.t0; });
    return b;
  }) : h("div.muted", "No change up to the search limits collides."));

  // plain English
  const askIn = h("input", { type: "text", placeholder: "e.g. what if the cyclist came half a second earlier?", "aria-label": "ask a what-if" });
  const askOut = h("div.ask-out");
  async function ask() {
    const text = askIn.value.trim();
    if (!text) return;
    askOut.textContent = "reading…";
    try {
      const r = await api.post("/api/ask", { file, a, b, t, text, who: st.lab.who });
      if (!r.ok) { askOut.textContent = r.message; return; }
      Object.assign(st.lab, { who: r.who, change: r.change, direction: r.direction, amount: Math.min(RANGE[r.change][1], r.amount) });
      syncLab();
      applyWhatif(r);
      askOut.replaceChildren("Read as ", h("b", r.read_as), ` (${r.parser}).`);
      st.t = ev.t0; setPlay(true);
    } catch (e) { askOut.textContent = e.message; }
  }
  askIn.addEventListener("keydown", (e) => { if (e.key === "Enter") ask(); });

  // ------------------------------------------------ review
  const saved = h("span.saved");
  const note = h("textarea", { placeholder: "Note (optional): what you saw, why it is or is not real", rows: 2 });
  const byIn = h("input", { type: "text", placeholder: "Your name", value: store("reviewer") || "", style: { maxWidth: "160px" } });
  byIn.addEventListener("change", () => store("reviewer", byIn.value.trim()));
  const mine = reviews[id] || {};
  note.value = mine.note || "";
  const VER = [["real", "Real near miss", "they really came this close", "1"], ["artefact", "Tracking error", "the tracks are wrong", "2"], ["unsure", "Unsure", "cannot tell", "3"]];
  const vbtns = VER.map(([k, label, sub, key]) => {
    const b = h("button." + k, { type: "button", title: `${label} (${key})` }, h("b", label), h("small", sub));
    b.addEventListener("click", () => verdict(k));
    return b;
  });
  const showVerdict = (v) => { vbtns.forEach((b, i) => b.classList.toggle("on", VER[i][0] === v)); };
  showVerdict(mine.verdict);
  if (mine.at) saved.textContent = `Saved ${mine.at}${mine.by ? " by " + mine.by : ""}`;
  const current = () => { const i = vbtns.findIndex((b) => b.classList.contains("on")); return i >= 0 ? VER[i][0] : null; };
  async function save(value) {
    const r = await api.post("/api/reviews", { id, verdict: value, note: note.value, by: byIn.value.trim() });
    showVerdict(value);
    saved.textContent = r ? `Saved ${r.at}${r.by ? " by " + r.by : ""}` : "Cleared";
    api.forget("/api/reviews");
    return r;
  }
  async function verdict(v) {
    const value = current() === v ? null : v;          // pressing the same verdict again clears it
    try {
      await save(value);
      if (value && shared) setTimeout(nextShared, 450);
      else if (value && qi >= 0 && qi < q.ids.length - 1 && store("autoNext") !== false) setTimeout(() => go(1), 450);
    } catch (e) { toast(e.message, "bad"); }
  }
  note.addEventListener("change", () => save(current()).catch((e) => toast(e.message, "bad")));

  // ------------------------------------------------ the list we came from
  const q = queue.get();
  const qi = q.ids.findIndex((x) => { const [f, aa, bb, tt] = x.split("|"); return f === file && +aa === a && +bb === b && Math.abs(+tt - t) < 0.011; });
  const go = (d) => { const j = qi + d; if (qi >= 0 && j >= 0 && j < q.ids.length) location.hash = idToHref(q.ids[j]); };
  // the team's shared review: the server hands out the next case nobody has judged or has open
  const shared = q.label === "shared review";
  const holder = h("span.muted", { style: { fontSize: "12.5px" } });
  async function nextShared() {
    try {
      const r = await api.post("/api/review/next", { after: id, by: byIn.value.trim() });
      if (r.id) { queue.set([r.id], "shared review"); location.hash = idToHref(r.id); }
      else toast("That was the last one: every case of the sheet has a verdict.", "good");
    } catch (e) { toast(e.message, "bad"); }
  }
  const claim = async (release) => {
    try {
      const r = await api.post("/api/review/claim", { id, by: byIn.value.trim(), release });
      if (!release) holder.textContent = r.mine ? "" : `${r.held_by} has this one open right now`;
    } catch (e) { /* signed out or offline: nothing to hold */ }
  };
  let renew = 0;
  if (shared) { claim(false); renew = setInterval(() => claim(false), 180000); }
  if (!byIn.value) api.get("/api/me").then((m) => { if (m.name && !byIn.value) byIn.value = m.name; }).catch(() => {});
  const nav = shared ? h("div", { style: { display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" } },
    h("span.muted", { style: { fontSize: "12.5px" } }, "Shared review"), holder,
    h("button.btn.sm", { onclick: nextShared, title: "Skip to the next case nobody has judged (N)" }, "Next", icon("right", "sm")))
    : qi >= 0 ? h("div", { style: { display: "flex", gap: "6px", alignItems: "center" } },
    h("button.btn.sm", { onclick: () => go(-1), disabled: qi <= 0, title: "Previous (P)" }, icon("left", "sm")),
    h("span.muted", { style: { fontSize: "12.5px" } }, `${qi + 1} of ${q.ids.length}${q.label ? " · " + q.label : ""}`),
    h("button.btn.sm", { onclick: () => go(1), disabled: qi >= q.ids.length - 1, title: "Next (N)" }, icon("right", "sm"))) : null;

  // ------------------------------------------------ facts
  const iStar = Math.round(idx(0));
  const speedAt = (g) => {
    const i0 = Math.max(0, iStar - 2), i1 = Math.min(n - 1, iStar + 2);
    if (g.x[i0] == null || g.x[i1] == null) return null;
    return (3.6 * Math.hypot(g.x[i1] - g.x[i0], g.y[i1] - g.y[i0])) / ((i1 - i0) / ev.hz);
  };
  const flags = Object.entries(ev.flags).filter(([, v]) => v).map(([k]) => ({ touching: "the boxes already touch in the recording", reverses: "a track turns back on itself", fragment: "a track is a short fragment", close_call: "closer than the boxes can be measured" }[k]));
  const story = chosen.amount != null && (chosen.change === "shift" || chosen.change === "brake")
    ? h("p.story", h("b", nameOf(chosen.who)), chosen.change === "shift" ? ` arriving ${num(chosen.amount, 2)} s ${chosen.direction}` : ` braking ${num(chosen.amount, 2)} s later`,
      " would have hit ", h("b", nameOf(chosen.who === "A" ? "B" : "A")), ".")
    : h("p.story", "No timing or braking change of up to the search limit makes these two touch.");

  const page = h("div.page",
    h("div.crumbs", h("a", { href: "#/" }, "Overview"), icon("right", "sm"), h("a", { href: "#/site/" + ev.site.key }, ev.site.name + ", " + ev.site.city), icon("right", "sm"),
      h("a", { href: "#/clip/" + encodeURIComponent(file), onclick: () => store("seek." + file, ev.t_star - 6) }, ev.recording.name), icon("right", "sm"), clock(ev.t_star)),
    h("div.ev-head",
      h("div",
        h("h1", sev ? h("span.badge.s" + sev, secs(ev.timing, 2)) : h("span.badge.good", "not a near miss"), who(A.cls, A.id), h("span.muted", "and"), who(B.cls, B.id)),
        h("div.sub", `${ev.recording.name}${ev.recording.when ? " (" + ev.recording.when + ")" : ""}, ${clock(ev.t_star)} into the recording${realTime(ev.recording, ev.t_star) ? " (" + realTime(ev.recording, ev.t_star) + ")" : ""} · ${ev.type || "encounter"} · ${ev.site.sensor}`)),
      h("div.right",
        h("a.btn.sm", { href: `#/incident/${encodeURIComponent(file)}/${a}/${b}/${t}`, title: "A printable report of this near miss" }, icon("download", "sm"), "Incident report"),
        nav)),
    h("div.ev-grid",
      h("div",
        views,
        h("div.transport",
          playBtn,
          h("button.icon-btn", { title: "Back half a second (←)", onclick: () => seek(st.t - 0.5) }, icon("back")),
          h("button.icon-btn", { title: "Forward half a second (→)", onclick: () => seek(st.t + 0.5) }, icon("fwd")),
          time, timeline,
          seg([[0.25, "¼×"], [0.5, "½×"], [1, "1×"]], st.speed, (v) => { st.speed = v; store("evSpeed", v); }, "sm"),
          seg([["side", "Side by side"], ["overlay", "Overlaid"]], st.mode, (v) => setMode(v), "sm"),
          h("button.icon-btn", { title: "Fit (F)", onclick: () => focus() }, icon("fit"))),
        h("div.card", { style: { marginTop: "14px" } },
          h("div.card-h", h("h3", "Distance between them"), h("span.muted", { style: { fontSize: "12px", marginLeft: "auto" } },
            h("span", { style: { color: "var(--text)" } }, "━ what happened"), "  ", h("span", { style: { color: "#ff5ca8" } }, "╍ what-if"))),
          h("div.card-b", chart.el)),
        h("p.muted", { style: { fontSize: "12px", marginTop: "10px" } }, "Assumption of the what-if: ", (ev.assume || "the changed road user follows its recorded path; the other does what it did").replace(/\.?$/, "."), " Data: ", ev.site.licence, ".")),
      h("div.side",
        h("div.card", h("div.card-b",
          story,
          h("div.facts", { style: { marginTop: "12px" } },
            fact("Closest they really came", num(ev.gap, 2) + " m"),
            fact("Flagged by", ev.seen === "neither" ? "neither TTC nor PET" : ev.seen),
            fact("Lowest TTC", secs(ev.ttc, 2)),
            fact("PET", secs(ev.pet, 2)),
            fact(`Speed of A`, speedAt(A) == null ? "–" : num(speedAt(A), 0) + " km/h"),
            fact(`Speed of B`, speedAt(B) == null ? "–" : num(speedAt(B), 0) + " km/h")),
          flags.length ? h("div.note.warn", { style: { marginTop: "12px" } }, icon("alert", "sm"), " Data quality: ", flags.join("; "), ".") : null)),
        h("div.card", h("div.card-h", h("h3", "Your verdict"), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, "keys 1, 2, 3")),
          h("div.card-b", { style: { display: "grid", gap: "10px" } },
            ev.model ? h("p.muted", { style: { fontSize: "12.5px", margin: "0 0 6px" } },
              `Learnt from ${ev.model.verdicts} team verdicts (right ${Math.round(100 * ev.model.accuracy)}% of the time on cases it did not see): `,
              h("b", `${Math.round(100 * ev.model.p_tracking_error)}% chance this is a tracking error`)) : null,
            h("div.verdicts", vbtns), note,
            h("div", { style: { display: "flex", gap: "8px", alignItems: "center" } }, byIn, saved))),
        h("div.card", h("div.card-h", h("h3", "Every change that collides"), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, "smallest size found")),
          h("div.card-b", { style: { paddingTop: "8px" } }, changeList)),
        h("div.card", h("div.card-h", h("h3", "Try a what-if"), icon("sparkle", "sm")),
          h("div.card-b.lab",
            h("div.row", h("label", "who"), whoSeg),
            h("div.row", h("label", "change"), changeSeg),
            h("div.row", h("label", "direction"), dirSeg),
            h("div.amount", slider, amountOut),
            resultEl,
            h("div.ask", askIn, h("button.btn", { onclick: ask, title: "Ask" }, icon("send", "sm"))),
            askOut, assume)))));
  main.replaceChildren(page);

  function setMode(v) {
    st.mode = v; store("evMode", v);
    views.classList.toggle("overlay", v === "overlay");
    requestAnimationFrame(() => { sReal._resize(); sWhat._resize(); focus(); });
  }
  function focus() {
    const pts = [];
    const i0 = Math.max(0, Math.round(idx(-2))), i1 = Math.min(n - 1, Math.round(idx(1.5)));
    for (const g of [A, B, st.wi && st.wi.path].filter(Boolean)) {
      for (let i = i0; i <= i1; i += 2) if (g.x[i] != null) pts.push([g.x[i], g.y[i]]);
    }
    sReal.focusWorld(pts, ev.bg && ev.bg.kind === "cctv" ? 2.5 : 6);
  }
  function redraw() {
    sReal.invalidate(); sWhat.invalidate();
    done.style.width = pos(st.t); knob.style.left = pos(st.t);
    time.textContent = signed(st.t, 1) + "  ·  " + clock(ev.t_star + st.t);
    chart.setNow(st.t);
  }

  await Promise.all([sReal.setBackground(ev.bg), sWhat.setBackground(ev.bg)]);
  focus();
  syncLab();
  if (st.wi) applyWhatif({ path: ev.changed, gap: ev.gap_changed, hit: ev.contact != null, contact: ev.contact, min_gap: 0, why: null });
  else run();
  hitMark.hidden = !(st.wi && st.wi.hit);

  // ------------------------------------------------ loop and keys
  let raf = 0, last = performance.now(), holdUntil = 0;
  const loop = (now) => {
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (st.playing) {
      if (holdUntil) {                                  // a short pause on the last frame, then loop
        if (now >= holdUntil) { holdUntil = 0; st.t = ev.t0; redraw(); }
      } else {
        st.t += dt * st.speed;
        if (st.t >= tEnd) { st.t = tEnd; holdUntil = now + 1100; }
        redraw();
      }
    }
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  const keys = (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.code === "Space") { e.preventDefault(); setPlay(!st.playing); }
    else if (e.key === "ArrowLeft") { setPlay(false); seek(st.t - (e.shiftKey ? 2 : 0.5)); }
    else if (e.key === "ArrowRight") { setPlay(false); seek(st.t + (e.shiftKey ? 2 : 0.5)); }
    else if (e.key === "1") verdict("real");
    else if (e.key === "2") verdict("artefact");
    else if (e.key === "3") verdict("unsure");
    else if (e.key === "n" || e.key === "N") (shared ? nextShared() : go(1));
    else if (e.key === "p" || e.key === "P") go(-1);
    else if (e.key === "o" || e.key === "O") setMode(st.mode === "side" ? "overlay" : "side");
    else if (e.key === "f" || e.key === "F") focus();
  };
  document.addEventListener("keydown", keys);
  return () => {
    cancelAnimationFrame(raf); document.removeEventListener("keydown", keys); sReal.destroy(); sWhat.destroy();
    clearInterval(renew);
    if (shared && !current()) claim(true);              // left without a verdict: free it for the others
  };
}

function fact(label, value) { return h("div", h("span", label), h("b", value)); }
