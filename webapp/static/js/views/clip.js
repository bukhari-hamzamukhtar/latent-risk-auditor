// One recording, watched like a camera feed, with its near misses flagged on the timeline.

import { h, api, icon, clock, secs, num, int, who, sevBadge, changeText, eventHref, queue, seg, store, showTip, hideTip, tipRows, clsLabel } from "../lib.js";
import { ClipPlayer } from "../player.js";

export async function render(main, file) {
  const screen = h("div.screen");
  const startAt = store("seek." + file);
  store("seek." + file, null);
  const player = new ClipPlayer(screen, { speed: store("clipSpeed") || 2 });
  const meta = await player.load(file, startAt);
  const s = meta.site, r = meta.recording, ev = meta.events;
  queue.set(ev.map((e) => e.id), r.name);

  // ------------------------------------------------ timeline
  const span = meta.t1 - meta.t0;
  const pos = (t) => (100 * (t - meta.t0)) / span + "%";
  const done = h("div.done"), knob = h("div.knob");
  const timeline = h("div.timeline", { role: "slider", "aria-label": "position in the recording", tabindex: "0" },
    h("div.rail"), done,
    ...ev.map((e) => {
      const tk = h("div.tick.s" + e.sev, { style: { left: pos(e.t) } });
      tk.addEventListener("mousemove", (m) => showTip(m.clientX, m.clientY, tipRows(`${clsLabel(e.ac)} and ${clsLabel(e.bc)}`, [["at", clock(e.t)], ["closest", secs(e.timing, 2)], ["what collides", changeText(e)]])));
      tk.addEventListener("mouseleave", hideTip);
      return tk;
    }),
    knob);
  const seekFrom = (clientX) => {
    const rr = timeline.getBoundingClientRect();
    player.seek(meta.t0 + Math.max(0, Math.min(1, (clientX - rr.left) / rr.width)) * span);
  };
  let dragging = false;
  timeline.addEventListener("pointerdown", (e) => { dragging = true; timeline.setPointerCapture(e.pointerId); seekFrom(e.clientX); });
  timeline.addEventListener("pointermove", (e) => dragging && seekFrom(e.clientX));
  timeline.addEventListener("pointerup", () => (dragging = false));

  const timeEl = h("span.time");
  const playBtn = h("button.play-btn", { title: "Play or pause (Space)", onclick: () => setPlay(!player.playing) }, icon("play"));
  function setPlay(on) {
    on ? player.play() : player.pause();
    playBtn.firstChild.firstChild.setAttribute("href", on ? "#i-pause" : "#i-play");
  }

  // ------------------------------------------------ the near misses of this recording
  const items = ev.map((e) => {
    const el = h("button.alert.s" + e.sev, { type: "button" }, h("i"),
      h("div.a-b",
        h("div.a-top", h("span", clock(e.t)), h("span.ago", sevBadge(e))),
        h("div.a-mid", who(e.ac, e.a), h("span.muted", "&"), who(e.bc, e.b)),
        h("div.a-low", changeText(e))));
    el.addEventListener("click", () => { player.seek(e.t - 3); setPlay(true); });
    el.addEventListener("dblclick", () => (location.hash = eventHref(e)));
    return { e, el };
  });
  const feed = h("div.feed", items.length ? items.map((x) => x.el) : h("div.empty", "No near misses in this recording."));
  let lastNow = null;
  player.onTime = (t) => {
    done.style.width = pos(t); knob.style.left = pos(t);
    timeEl.textContent = `${clock(t, meta.t1 > 3600)} / ${clock(meta.t1, meta.t1 > 3600)}`;
    let now = null;
    for (const it of items) {
      it.el.classList.toggle("passed", it.e.t < t - 2);
      if (Math.abs(it.e.t - t) <= 2.5) now = it;
      it.el.classList.toggle("now", it === now);
    }
    if (now && now !== lastNow) now.el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    lastNow = now;
  };
  player.onEnd = () => setPlay(false);

  // ------------------------------------------------ 3D: the same road users as blocks on the ground, a view you can turn
  let v3 = null;
  const btn3d = h("button.btn.sm", { type: "button", title: "3D view: drag to turn, scroll to zoom, right-drag to move" }, "3D");
  async function set3d(on) {
    btn3d.classList.toggle("on", on);
    store("clip3d", on);
    if (on && !v3) {
      const { View3D } = await import("../view3d.js");
      v3 = new View3D(screen);
      player.canvas.style.visibility = "hidden";
      player.osd.style.zIndex = "2";
      const now = player.stream.at(player.t, 0) || [];
      const xs = now.map((a) => a.x).sort((a, b) => a - b), ys = now.map((a) => a.y).sort((a, b) => a - b);
      const mid = xs.length ? [xs[xs.length >> 1], ys[ys.length >> 1]] : [0, 0];
      await v3.setBackground(player.meta.bg, mid);
    } else if (!on && v3) {
      v3.destroy(); v3 = null;
      player.canvas.style.visibility = "";
      player.scene.invalidate();
    }
  }
  btn3d.addEventListener("click", () => set3d(!v3));
  player.scene.onClick = (m) => { if (m) location.hash = eventHref(m.data); };
  player.scene.onHover = (m, e) => {
    if (!m) return hideTip();
    showTip(e.clientX, e.clientY, tipRows(`${clsLabel(m.data.ac)} and ${clsLabel(m.data.bc)}`, [["closest", secs(m.data.timing, 2)], ["click", "open the replay and what-ifs"]]));
  };

  const page = h("div.page",
    h("div.crumbs", h("a", { href: "#/" }, "Overview"), icon("right", "sm"), h("a", { href: "#/site/" + s.key }, s.name + ", " + s.city), icon("right", "sm"), r.name),
    h("div.site-head",
      h("div", h("h1", r.name, r.when ? h("span.muted", { style: { fontWeight: 500, fontSize: "18px", marginLeft: "10px" } }, r.when) : null),
        h("div.sub", h("span.chip", s.sensor), h("span", `${clock(r.duration)} · ${int(r.road_users)} road users · `), h("b", int(ev.length) + " near misses"),
          meta.bg && meta.bg.kind === "cctv" ? h("span.chip", "drawn through the camera's calibration") : null)),
      h("div.right", h("a.btn", { href: "#/site/" + s.key }, icon("map"), "Site report"))),
    h("div.player",
      h("div",
        screen,
        h("div.transport",
          playBtn,
          h("button.icon-btn", { title: "Back 10 s", onclick: () => player.seek(player.t - 10) }, icon("back")),
          h("button.icon-btn", { title: "Forward 10 s", onclick: () => player.seek(player.t + 10) }, icon("fwd")),
          timeEl, timeline,
          seg([[0.5, "½×"], [1, "1×"], [2, "2×"], [4, "4×"], [8, "8×"], [16, "16×"]], player.speed, (v) => { player.setSpeed(v); store("clipSpeed", v); }, "sm"),
          btn3d),
        h("p.muted", { style: { fontSize: "12.5px", marginTop: "10px" } },
          "Drawn from the tracks: each road user is its measured footprint, facing where it was going. ",
          "Rings mark the near misses as they happen. Click a ring, or double-click an item in the list, for the replay and the what-ifs. ",
          meta.site.licence)),
      h("div",
        h("div.section-h", { style: { marginBottom: "10px" } }, h("h2", { style: { fontSize: "16px" } }, "Near misses in this recording"), h("span.muted", int(ev.length))),
        feed)));
  main.replaceChildren(page);

  // ------------------------------------------------ loop and keys
  let raf = 0, last = performance.now();
  const loop = (now) => {
    player.tick(Math.min(0.1, (now - last) / 1000)); last = now;
    if (v3) {
      const t = player.t;
      v3.update(player.stream.at(t, 0) || [], player.events.filter((e) => t >= e.t - 2.5 && t <= e.t + 2.0), now);
      v3.render();
    }
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  player.onTime(player.t);
  setPlay(true);
  if (store("clip3d")) set3d(true);
  const keys = (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.code === "Space") { e.preventDefault(); setPlay(!player.playing); }
    else if (e.key === "ArrowLeft") player.seek(player.t - (e.shiftKey ? 5 : 0.5));
    else if (e.key === "ArrowRight") player.seek(player.t + (e.shiftKey ? 5 : 0.5));
    else if (e.key === "f") player.scene.fit(null);
  };
  document.addEventListener("keydown", keys);
  return () => { cancelAnimationFrame(raf); document.removeEventListener("keydown", keys); if (v3) v3.destroy(); player.destroy(); };
}
