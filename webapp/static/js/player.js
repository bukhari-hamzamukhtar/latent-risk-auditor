// ClipPlayer: plays one recording on the picture of its place, as a camera feed, from the tracks.
// Near misses light up as the playhead reaches them and are announced through onAlert.

import { h, api, clock, clsLabel, secs, SEV, realTime } from "./lib.js";
import { Scene, ClipStream } from "./scene.js";

export class ClipPlayer {
  constructor(screen, { compact = false, speed = 1, label = "", onAlert = null, onEnd = null, onTime = null, interactive = true } = {}) {
    this.screen = screen;
    this.compact = compact;
    this.speed = speed;
    this.onAlert = onAlert; this.onEnd = onEnd; this.onTime = onTime;
    this.playing = false;
    this.t = 0;
    this.meta = null;
    this.label = label;
    this.flashUntil = 0;
    this.canvas = h("canvas");
    // one strip at the top left: CCTV pictures carry their own burned-in clock at the top right
    // and the camera's name at the bottom left, so nothing of ours goes there
    this.osd = h("div.osd",
      h("div.tl", this.camEl = h("span.cam", label), this.recEl = h("span.rec", "REPLAY"),
        this.clockEl = h("span.cam", "--:--"), this.subEl = h("span.cam", { hidden: compact }, ""), this.infoEl = h("span.cam", { hidden: true }, "")));
    screen.append(this.canvas, this.osd);
    this.scene = new Scene(this.canvas, { dim: compact ? 0.82 : 0.86, interactive });
    this.scene.paint = (ctx, S) => this._paint(ctx, S);
    this._last = 0;
    this._fired = new Set();
  }

  async load(file, t = null) {
    this.file = file;
    this.meta = await api.get("/api/clip/" + encodeURIComponent(file));
    this.stream = new ClipStream(file, { hz: this.compact ? 4 : 6, span: this.compact ? 30 : 24 });
    this.events = this.meta.events;
    this._fired = new Set();
    this.t = t == null ? this.meta.t0 : Math.max(this.meta.t0, Math.min(this.meta.t1, t));
    for (const e of this.events) if (e.t < this.t) this._fired.add(e.id);
    this.stream.prefetch(this.t);
    await this.scene.setBackground(this.meta.bg);
    const r = this.meta.recording;
    this.subEl.textContent = `${r.name}${r.when ? " · " + r.when : ""}`;
    if (!this.label) this.camEl.textContent = `${this.meta.site.name} · ${this.meta.site.city}`;
    await this.stream.wait(this.t);
    this.scene.invalidate();
    return this.meta;
  }

  play() { this.playing = true; this._last = 0; }
  pause() { this.playing = false; this.scene.invalidate(); }
  toggle() { this.playing ? this.pause() : this.play(); return this.playing; }
  seek(t) {
    if (!this.meta) return;
    this.t = Math.max(this.meta.t0, Math.min(this.meta.t1, t));
    this._fired = new Set(this.events.filter((e) => e.t < this.t).map((e) => e.id));
    this.stream.prefetch(this.t);
    this.scene.invalidate();
    if (this.onTime) this.onTime(this.t);
  }
  setSpeed(k) { this.speed = k; }

  /** Advance the clock by real time `dtReal` seconds (called by the page's animation loop). */
  tick(dtReal) {
    if (!this.meta) return;
    if (this.playing) {
      const next = this.t + dtReal * this.speed;
      if (!this.stream.ready(next)) {                 // wait for the data instead of skipping it
        this.stream.prefetch(next);
        this.infoEl.hidden = false;
        this.infoEl.textContent = "loading…";
      } else {
        for (const e of this.events) {
          if (e.t > this.t && e.t <= next && !this._fired.has(e.id)) {
            this._fired.add(e.id);
            this.flashUntil = performance.now() + 1600;
            this.flashEvent = e;
            if (this.onAlert) this.onAlert(e, this);
          }
        }
        this.t = next;
        this.infoEl.hidden = this.speed === 1;
        this.infoEl.textContent = this.speed + "×";
        if (this.t >= this.meta.t1) {
          this.t = this.meta.t1;
          this.playing = false;
          if (this.onEnd) this.onEnd(this);
        }
      }
      if (this.onTime) this.onTime(this.t);
    }
    this.scene.render();
  }

  _paint(ctx, S) {
    if (!this.meta) return;
    const t = this.t;
    const real = realTime(this.meta.recording, t, { short: true });
    this.clockEl.textContent = real && this.meta.recording.start_has_time ? real : clock(t, this.meta.t1 > 3600);
    const agents = this.stream.at(t, this.compact ? 1.6 : 2.4);
    // near misses around now: a ring from 2.5 s before to 2 s after the riskiest moment
    const live = this.events.filter((e) => t >= e.t - 2.5 && t <= e.t + 2.0);
    const hot = new Set();
    for (const e of live) { hot.add(e.a); hot.add(e.b); }
    if (agents) {
      for (const a of agents) {
        if (a.trail && a.trail.length > 1 && !this.compact) S.trail(a.trail, "rgba(255,255,255,.55)", { alpha: 0.5, width: 1.4 });
      }
      for (const a of agents) S.agent(a.x, a.y, a.h, a.L, a.W, a.c, { highlight: hot.has(a.id), minR: this.compact ? 1.8 : 2.4 });
    }
    for (const e of live) {
      const k = (t - (e.t - 2.5)) / 4.5;                       // 0 -> 1 over the window
      const pulse = 0.5 + 0.5 * Math.sin(performance.now() / 160);
      const col = SEV[e.sev].color;
      const near = Math.abs(t - e.t) < 0.6;
      S.ring(e.x, e.y, 4.5 + 2.5 * pulse, col, { width: near ? 3 : 2, alpha: 0.55 + 0.45 * (1 - Math.abs(k - 0.55)), dash: near ? null : [6, 4] });
      const p = S.project(e.x, e.y);
      if (p && !this.compact) {
        S.chip(p[0], p[1], `${secs(e.timing, 2)} · ${clsLabel(e.ac)} & ${clsLabel(e.bc)}`, { bg: "rgba(10,13,17,.9)", border: col, dy: -Math.max(26, 5.5 * S.pxPerM(e.x, e.y)) });
      }
      if (p) S.markers.push({ cx: p[0], cy: p[1], r: Math.max(14, 5 * S.pxPerM(e.x, e.y)), data: e });
    }
    if (this.compact && performance.now() < this.flashUntil && this.flashEvent) {
      this.screen.classList.add("alarm");
    } else this.screen.classList.remove("alarm");
  }

  destroy() { this.playing = false; this.scene.destroy(); }
}
