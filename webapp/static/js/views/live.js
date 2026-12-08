// Control room: every camera of a city at once, replaying its recordings as if they were live,
// with an alert the moment a near miss happens. The inspector clicks an alert to review it.

import { h, api, icon, clock, secs, int, who, changeText, eventHref, queue, seg, store, SEV } from "../lib.js";
import { ClipPlayer } from "../player.js";

const GROUPS = {
  inD: { label: "Aachen", sub: "4 drone cameras" },
  DhaTraX: { label: "Dhaka", sub: "3 CCTV cameras" },
  OWN: { label: "Pakistan", sub: "Lahore and Wah Cantt CCTV" },
  FLUID: { label: "Xuancheng", sub: "3 drone cameras" },
  pNEUMA: { label: "Athens", sub: "drone swarm" },
};

export async function render(main, group) {
  const d = await api.get("/api/sites");
  const byDs = {};
  for (const s of d.sites) (byDs[s.ds] = byDs[s.ds] || []).push(s);
  const order = ["inD", "DhaTraX", "OWN", "FLUID", "pNEUMA"].filter((k) => byDs[k]).concat(Object.keys(byDs).filter((k) => !GROUPS[k]));
  if (!order.length) { main.replaceChildren(h("div.page", h("div.empty", "No audited sites yet."))); return; }
  group = group && (byDs[group] || group === "all") ? group : store("liveGroup") || order[0];
  if (!byDs[group] && group !== "all") group = order[0];
  store("liveGroup", group);
  const sites = group === "all" ? order.flatMap((k) => byDs[k]) : byDs[group].slice().sort((a, b) => a.site.localeCompare(b.site));

  let speed = store("liveSpeed") || 4;
  let paused = false;
  let nAlerts = 0, nCrit = 0;
  const feed = h("div.feed");
  const cnt = h("b", "0"), crit = h("b", "0");
  const counters = h("div.counters", h("div.counter", cnt, "alerts"), h("div.counter", crit, "within 0.1 s"));

  const tiles = [];
  const grid = h("div.tiles", { style: { "--cols": sites.length <= 1 ? 1 : sites.length <= 4 ? 2 : 3 } });
  sites.forEach((s, i) => {
    const screen = h("div.tile", { title: "Open this camera" });
    const bar = h("i");
    screen.append(h("div.tbar", bar));
    const cam = `CAM ${String(i + 1).padStart(2, "0")} · ${s.name}`;
    const p = new ClipPlayer(screen, { compact: true, speed, label: cam, interactive: false, onAlert: (e) => alert(e, s, cam) });
    const tile = { s, p, screen, bar, rec: 0 };
    p.onEnd = () => next(tile);
    p.onTime = (t) => { if (p.meta) bar.style.width = (100 * (t - p.meta.t0)) / (p.meta.t1 - p.meta.t0) + "%"; };
    screen.addEventListener("click", () => {
      store("seek." + p.file, p.t);
      location.hash = "#/clip/" + encodeURIComponent(p.file);
    });
    tiles.push(tile);
    grid.append(screen);
  });

  // an odd number of cameras on two columns leaves a gap: fill it with this session's tally
  const tally = new Map();
  const tallyBox = h("div", { style: { display: "grid", gap: "8px" } });
  const drawTally = () => tallyBox.replaceChildren(...tiles.map((t, i) => {
    const c = tally.get(t.s.key) || { n: 0, best: null };
    return h("div.camrow", h("span", `CAM ${String(i + 1).padStart(2, "0")} · ${t.s.name}`),
      h("b", c.n ? `${c.n} alert${c.n === 1 ? "" : "s"}${c.best ? " · closest " + secs(c.best.timing, 2) : ""}` : "quiet so far"));
  }));
  if (sites.length > 1 && sites.length % 2 === 1 && sites.length <= 4) {
    grid.append(h("div.tile-note", h("h3", "This session"), tallyBox,
      h("p.muted", { style: { margin: 0, fontSize: "12px" } }, "Click a camera to watch it on its own, with every near miss of the recording on its timeline.")));
  }

  async function start(tile, k) {
    const recs = tile.s.recordings;
    tile.rec = k % recs.length;
    const r = recs[tile.rec];
    // start a little before the recording's first near miss, so a demo is never a long wait
    const evs = (await api.get(`/api/site/${tile.s.key}/events`)).filter((e) => e.file === r.file).sort((a, b) => a.t - b.t);
    const t0 = evs.length ? Math.max(0, evs[0].t - 12 - Math.random() * 10) : null;
    await tile.p.load(r.file, t0);
    if (!paused) tile.p.play();
  }
  function next(tile) { start(tile, tile.rec + 1); }

  function alert(e, s, cam) {
    nAlerts++; if (e.sev === 3) nCrit++;
    const c = tally.get(s.key) || { n: 0, best: null };
    c.n++; if (!c.best || e.timing < c.best.timing) c.best = e;
    tally.set(s.key, c); drawTally();
    cnt.textContent = int(nAlerts); crit.textContent = int(nCrit);
    const el = h("button.alert.s" + e.sev, { type: "button", title: "Open the replay" }, h("i"),
      h("div.a-b",
        h("div.a-top", icon("video", "sm"), h("span", cam), h("span.ago", clock(e.t))),
        h("div.a-mid", h("span.sev.s" + e.sev, secs(e.timing, 2)), who(e.ac, e.a, { short: true }), h("span.muted", "&"), who(e.bc, e.b, { short: true })),
        h("div.a-low", changeText(e) + " would have hit")));
    el.addEventListener("click", () => {
      const ids = [...feed.querySelectorAll("[data-id]")].map((x) => x.dataset.id);
      queue.set(ids, "control room alerts");
      location.hash = eventHref(e);
    });
    el.dataset.id = e.id;
    feed.prepend(el);
    while (feed.children.length > 80) feed.lastChild.remove();
    empty.remove();
  }
  const empty = h("div.empty", { style: { padding: "26px" } }, "Alerts appear here the moment a camera shows a near miss.");
  feed.append(empty);

  const playBtn = h("button.btn", { onclick: () => setPaused(!paused) }, icon("pause"), "Pause all");
  function setPaused(v) {
    paused = v;
    for (const t of tiles) v ? t.p.pause() : t.p.play();
    playBtn.replaceChildren(icon(v ? "play" : "pause"), v ? "Play all" : "Pause all");
  }

  const page = h("div.page.wide",
    h("div.wall-bar",
      h("div", h("h1", "Control room"), h("div.muted", "Recorded footage replayed as live feeds. Every near miss raises an alert as it happens.")),
      h("div.right",
        seg([...order.map((k) => [k, (GROUPS[k]?.label || k)]), ["all", "All cameras"]], group, (v) => (location.hash = "#/live/" + v)),
        seg([[1, "1×"], [2, "2×"], [4, "4×"], [8, "8×"], [16, "16×"]], speed, (v) => { speed = v; store("liveSpeed", v); tiles.forEach((t) => t.p.setSpeed(v)); }, "sm"),
        playBtn, counters)),
    h("div.wall",
      grid,
      h("div",
        h("div.section-h", { style: { marginBottom: "10px" } }, h("h2", { style: { fontSize: "16px" } }, "Alerts"),
          h("span.muted", { style: { fontSize: "12px" } }, "newest first; click to review")),
        feed)));
  main.replaceChildren(page);

  drawTally();
  await Promise.all(tiles.map((t, i) => start(t, 0)));
  let raf = 0, frame = 0;
  const lastTick = tiles.map(() => performance.now());
  const loop = (now) => {
    frame++;
    // many canvases: draw each one every other frame, each with its own exact elapsed time
    for (let i = 0; i < tiles.length; i++) {
      if (tiles.length > 2 && (frame + i) % 2) continue;
      tiles[i].p.tick(Math.min(0.15, (now - lastTick[i]) / 1000));
      lastTick[i] = now;
    }
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  const keys = (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.code === "Space") { e.preventDefault(); setPaused(!paused); }
  };
  document.addEventListener("keydown", keys);
  return () => { cancelAnimationFrame(raf); document.removeEventListener("keydown", keys); tiles.forEach((t) => t.p.destroy()); };
}
