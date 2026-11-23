// Scene: draws road users on the picture of a place. The picture comes with a 3x3 matrix H that
// maps ground metres to picture pixels. For a drone photo H is affine; for a CCTV camera it is the
// inverse of the camera's homography, so footprints come out as the camera saw them. Every shape is
// projected corner by corner, so one code path serves both.

import { clsOf } from "./lib.js";

const TAU = Math.PI * 2;
const images = new Map();
// Photos are toned down once, when loaded: less colour and a little darker, so the road users drawn
// on top read first and the vehicles that happen to be in the photo itself recede.
const TONE = { aerial: "grayscale(0.55) brightness(0.82) contrast(1.05)", cctv: "grayscale(0.7) brightness(0.68) contrast(1.05)", map: "none" };
function loadImage(url, kind) {
  const key = url + "|" + kind;
  if (!images.has(key)) {
    images.set(key, new Promise((res, rej) => {
      const im = new Image();
      im.decoding = "async";
      im.onload = () => {
        const f = TONE[kind] || "none";
        if (f === "none") return res(im);
        const c = document.createElement("canvas");
        c.width = im.naturalWidth; c.height = im.naturalHeight;
        const x = c.getContext("2d");
        x.filter = f;
        x.drawImage(im, 0, 0);
        res(c);
      };
      im.onerror = () => rej(new Error("could not load " + url));
      im.src = url;
    }));
  }
  return images.get(key);
}

export class Scene {
  constructor(canvas, { interactive = true, dim = 0.84, minScale = 0.2 } = {}) {
    this.cv = canvas;
    this.ctx = canvas.getContext("2d");
    this.dim = dim;
    this.minScale = minScale;
    this.s = 1; this.tx = 0; this.ty = 0;
    this.img = null; this.bg = null;
    this.H = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    this.iw = 1000; this.ih = 700;
    this.markers = [];
    this.paint = null;
    this.linked = [];
    this.focus = null;               // image-pixel box the view fits to (null: whole picture)
    this.userMoved = false;
    this._raf = 0;
    this._ro = new ResizeObserver(() => this._resize());
    this._ro.observe(canvas);
    this._resize();
    if (interactive) this._interact();
  }

  destroy() { this._ro.disconnect(); cancelAnimationFrame(this._raf); this.paint = null; }

  async setBackground(bg) {
    this.bg = bg;
    if (!bg) { this.img = null; this.invalidate(); return; }
    this.H = bg.H; this.iw = bg.w; this.ih = bg.h;
    if (!this.userMoved) this.fit(this.focus);
    try { this.img = await loadImage(bg.url, bg.kind); } catch (e) { this.img = null; }
    if (!this.userMoved) this.fit(this.focus);
    this.invalidate();
  }

  // ------------------------------------------------------------ geometry
  toImg(x, y) {
    const H = this.H;
    const w = H[2][0] * x + H[2][1] * y + H[2][2];
    if (w <= 1e-9) return null;
    return [(H[0][0] * x + H[0][1] * y + H[0][2]) / w, (H[1][0] * x + H[1][1] * y + H[1][2]) / w];
  }
  toCanvas(u, v) { return [u * this.s + this.tx, v * this.s + this.ty]; }
  project(x, y) {
    const p = this.toImg(x, y);
    return p ? [p[0] * this.s + this.tx, p[1] * this.s + this.ty] : null;
  }
  /** canvas pixels per metre around a ground point (perspective views shrink with distance) */
  pxPerM(x, y) {
    const a = this.project(x - 0.5, y), b = this.project(x + 0.5, y), c = this.project(x, y - 0.5), d = this.project(x, y + 0.5);
    if (!a || !b || !c || !d) return 0;
    return (Math.hypot(b[0] - a[0], b[1] - a[1]) + Math.hypot(d[0] - c[0], d[1] - c[1])) / 2;
  }
  inView(p, pad = 40) { return p && p[0] > -pad && p[1] > -pad && p[0] < this.w + pad && p[1] < this.h + pad; }

  _resize() {
    const r = this.cv.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(r.width)), hh = Math.max(1, Math.round(r.height));
    if (w === this.w && hh === this.h && dpr === this.dpr) return;
    const first = !this.w;
    this.w = w; this.h = hh; this.dpr = dpr;
    this.cv.width = Math.round(w * dpr); this.cv.height = Math.round(hh * dpr);
    if (first || !this.userMoved) this.fit(this.focus);
    this.invalidate();
  }

  /** Fit a picture box [u0, v0, u1, v1] (default: the whole picture) into the canvas. */
  fit(box = null, pad = 0) {
    this.focus = box;
    const [u0, v0, u1, v1] = box || [0, 0, this.iw, this.ih];
    const bw = Math.max(1, u1 - u0), bh = Math.max(1, v1 - v0);
    const s = Math.min((this.w - 2 * pad) / bw, (this.h - 2 * pad) / bh);
    this.s = s;
    this.tx = (this.w - bw * s) / 2 - u0 * s;
    this.ty = (this.h - bh * s) / 2 - v0 * s;
    this.userMoved = false;
    this._sync();
    this.invalidate();
  }
  /** Fit ground points (metres) with a margin in metres. */
  focusWorld(points, marginM = 8) {
    const pts = [];
    for (const [x, y] of points) {
      for (const [dx, dy] of [[-marginM, -marginM], [marginM, -marginM], [marginM, marginM], [-marginM, marginM]]) {
        const p = this.toImg(x + dx, y + dy);
        if (p) pts.push(p);
      }
    }
    if (!pts.length) return this.fit(null);
    let u0 = Infinity, v0 = Infinity, u1 = -Infinity, v1 = -Infinity;
    for (const [u, v] of pts) { u0 = Math.min(u0, u); v0 = Math.min(v0, v); u1 = Math.max(u1, u); v1 = Math.max(v1, v); }
    // never zoom past the picture's own edges by much, and keep the box inside it where possible
    u0 = Math.max(u0, -this.iw * 0.05); v0 = Math.max(v0, -this.ih * 0.05);
    u1 = Math.min(u1, this.iw * 1.05); v1 = Math.min(v1, this.ih * 1.05);
    this.fit([u0, v0, u1, v1]);
  }
  zoomAt(cx, cy, k) {
    const s2 = Math.min(Math.max(this.s * k, this.minScale * Math.min(this.w / this.iw, this.h / this.ih)), 40);
    k = s2 / this.s;
    this.tx = cx - (cx - this.tx) * k;
    this.ty = cy - (cy - this.ty) * k;
    this.s = s2;
    this.userMoved = true;
    this._sync();
    this.invalidate();
  }
  link(other) { this.linked.push(other); other.linked.push(this); }
  _sync() {
    for (const o of this.linked) {
      if (o.s === this.s && o.tx === this.tx && o.ty === this.ty) continue;
      o.s = this.s; o.tx = this.tx; o.ty = this.ty; o.userMoved = this.userMoved; o.focus = this.focus;
      o.invalidate();
    }
  }

  _interact() {
    const cv = this.cv;
    let drag = null, moved = false;
    cv.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = cv.getBoundingClientRect();
      this.zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-e.deltaY * 0.0016));
    }, { passive: false });
    cv.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, tx: this.tx, ty: this.ty };
      moved = false;
      cv.setPointerCapture(e.pointerId);
    });
    cv.addEventListener("pointermove", (e) => {
      const r = cv.getBoundingClientRect();
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 3) { moved = true; cv.classList.add("drag"); }
        if (moved) {
          this.tx = drag.tx + dx; this.ty = drag.ty + dy; this.userMoved = true;
          this._sync(); this.invalidate();
        }
        return;
      }
      const m = this.hit(e.clientX - r.left, e.clientY - r.top);
      cv.style.cursor = m ? "pointer" : "";
      if (this.onHover) this.onHover(m, e);
    });
    const end = (e) => {
      if (!drag) return;
      cv.classList.remove("drag");
      if (!moved && this.onClick) {
        const r = cv.getBoundingClientRect();
        this.onClick(this.hit(e.clientX - r.left, e.clientY - r.top), e);
      }
      drag = null;
    };
    cv.addEventListener("pointerup", end);
    cv.addEventListener("pointercancel", () => { drag = null; cv.classList.remove("drag"); });
    cv.addEventListener("pointerleave", () => { if (this.onHover) this.onHover(null); });
    cv.addEventListener("dblclick", () => this.fit(this.focus));
  }

  hit(cx, cy) {
    let best = null, bd = Infinity;
    for (const m of this.markers) {
      const d = Math.hypot(m.cx - cx, m.cy - cy);
      if (d <= m.r + 4 && d < bd) { bd = d; best = m; }
    }
    return best;
  }

  // ------------------------------------------------------------ drawing
  invalidate() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this.render(); });
  }
  render() {
    const c = this.ctx;
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    c.fillStyle = "#07090c";
    c.fillRect(0, 0, this.w, this.h);
    if (this.img) {
      c.imageSmoothingEnabled = true;
      c.imageSmoothingQuality = "high";
      c.drawImage(this.img, this.tx, this.ty, this.iw * this.s, this.ih * this.s);
      if (this.dim < 1) {
        c.fillStyle = `rgba(6,9,13,${1 - this.dim})`;
        c.fillRect(this.tx, this.ty, this.iw * this.s, this.ih * this.s);
      }
    }
    this.markers = [];
    if (this.paint) this.paint(c, this);
  }

  poly(points, fill, stroke, lw = 1, dash = null) {
    const c = this.ctx;
    const pp = [];
    for (const [x, y] of points) {
      const p = this.project(x, y);
      if (!p) return false;
      pp.push(p);
    }
    c.beginPath();
    pp.forEach(([u, v], i) => (i ? c.lineTo(u, v) : c.moveTo(u, v)));
    c.closePath();
    if (fill) { c.fillStyle = fill; c.fill(); }
    if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw; c.setLineDash(dash || []); c.stroke(); c.setLineDash([]); }
    return pp;
  }

  /** One road user: its footprint, facing its heading. */
  agent(x, y, yaw, L, W, cls, o = {}) {
    if (x == null || y == null || !isFinite(x) || !isFinite(y)) return null;
    const c = this.ctx;
    const col = o.color || clsOf(cls).color;
    const p = this.project(x, y);
    if (!this.inView(p, 80)) return null;
    const ppm = this.pxPerM(x, y);
    const small = cls === "pedestrian" || (L < 1.1 && W < 1.1);
    c.globalAlpha = o.alpha == null ? 1 : o.alpha;
    if (small || L * ppm < 4) {
      const r = Math.max(small ? 0.38 * ppm : 0.5 * Math.max(L, W) * ppm * 0.6, o.minR || 2.6);
      c.beginPath(); c.arc(p[0], p[1], r, 0, TAU);
      c.fillStyle = o.ghost ? "rgba(255,92,168,.25)" : col; c.fill();
      c.lineWidth = o.ghost ? 1.8 : 1.1;
      c.setLineDash(o.ghost ? [3, 2] : []);
      c.strokeStyle = o.ghost ? "#ff5ca8" : o.highlight ? "#ffffff" : "rgba(0,0,0,.7)";
      c.stroke(); c.setLineDash([]);
      if (o.highlight && !o.ghost) { c.beginPath(); c.arc(p[0], p[1], r + 3, 0, TAU); c.strokeStyle = "rgba(255,255,255,.9)"; c.lineWidth = 1.6; c.stroke(); }
    } else {
      const cs = Math.cos(yaw || 0), sn = Math.sin(yaw || 0);
      const hl = L / 2, hw = W / 2;
      const corner = (lx, ly) => [x + cs * lx - sn * ly, y + sn * lx + cs * ly];
      const pts = [corner(hl, hw), corner(-hl, hw), corner(-hl, -hw), corner(hl, -hw)];
      if (o.ghost) {
        this.poly(pts, "rgba(255,92,168,.26)", "#ff5ca8", 2, [5, 3]);
      } else {
        this.poly(pts, col, o.highlight ? "#ffffff" : "rgba(0,0,0,.72)", o.highlight ? 2 : 1.1);
        // the front edge, so the heading reads at a glance
        const f1 = this.project(...corner(hl * 0.98, hw * 0.92)), f2 = this.project(...corner(hl * 0.98, -hw * 0.92));
        if (f1 && f2) {
          c.beginPath(); c.moveTo(f1[0], f1[1]); c.lineTo(f2[0], f2[1]);
          c.strokeStyle = "rgba(255,255,255,.9)"; c.lineWidth = Math.max(1.2, Math.min(3, ppm * 0.35)); c.stroke();
        }
      }
    }
    c.globalAlpha = 1;
    return p;
  }

  trail(points, color, { alpha = 0.8, width = 2, dash = null } = {}) {
    const c = this.ctx;
    let prev = null;
    const n = points.length;
    c.lineCap = "round";
    c.setLineDash(dash || []);
    for (let i = 0; i < n; i++) {
      const [x, y] = points[i];
      if (x == null || y == null) { prev = null; continue; }
      const p = this.project(x, y);
      if (prev && p) {
        c.globalAlpha = alpha * (0.15 + 0.85 * (i / n));
        c.beginPath(); c.moveTo(prev[0], prev[1]); c.lineTo(p[0], p[1]);
        c.strokeStyle = color; c.lineWidth = width; c.stroke();
      }
      prev = p;
    }
    c.globalAlpha = 1; c.setLineDash([]);
  }

  /** A circle of radius r metres on the ground (an ellipse in a camera view). */
  ring(x, y, r, color, { width = 2, fill = null, alpha = 1, dash = null } = {}) {
    const pts = [];
    for (let k = 0; k < 28; k++) { const a = (k / 28) * TAU; pts.push([x + r * Math.cos(a), y + r * Math.sin(a)]); }
    this.ctx.globalAlpha = alpha;
    const pp = this.poly(pts, fill, color, width, dash);
    this.ctx.globalAlpha = 1;
    return pp;
  }

  chip(cx, cy, text, { bg = "rgba(10,13,17,.86)", fg = "#e9edf2", border = null, dx = 0, dy = -18, font = "600 11.5px Segoe UI, system-ui, sans-serif" } = {}) {
    const c = this.ctx;
    c.font = font;
    const w = c.measureText(text).width + 12, hh = 19;
    let x = cx + dx - w / 2, y = cy + dy - hh / 2;
    x = Math.max(4, Math.min(this.w - w - 4, x)); y = Math.max(4, Math.min(this.h - hh - 4, y));
    c.beginPath();
    c.roundRect ? c.roundRect(x, y, w, hh, 6) : c.rect(x, y, w, hh);
    c.fillStyle = bg; c.fill();
    if (border) { c.strokeStyle = border; c.lineWidth = 1.2; c.stroke(); }
    c.fillStyle = fg; c.textBaseline = "middle"; c.textAlign = "left";
    c.fillText(text, x + 6, y + hh / 2 + 0.5);
    return [x, y, w, hh];
  }

  marker(x, y, r, data, { fill, stroke = "rgba(0,0,0,.65)", width = 1.2 } = {}) {
    const p = this.project(x, y);
    if (!this.inView(p, 10)) return null;
    const c = this.ctx;
    c.beginPath(); c.arc(p[0], p[1], r, 0, TAU);
    if (fill) { c.fillStyle = fill; c.fill(); }
    if (stroke) { c.strokeStyle = stroke; c.lineWidth = width; c.stroke(); }
    this.markers.push({ cx: p[0], cy: p[1], r, data });
    return p;
  }

  /** Squares of the risk map: cells [ix, iy, value, n] of side `cell` metres. Colour runs on a log
   *  scale from the median square (faint) to the 99th percentile (solid red); quieter squares stay clear. */
  heat(cells, cell, alpha = 0.85) {
    if (!cells || !cells.length) return;
    if (!cells._lo) {
      const v = cells.map((c) => c[2]).sort((a, b) => a - b);
      cells._lo = Math.log(Math.max(1e-6, v[Math.floor(v.length * 0.5)]));
      cells._hi = Math.log(Math.max(1e-6, v[Math.min(v.length - 1, Math.floor(v.length * 0.99))]));
    }
    const lo = cells._lo, span = Math.max(1e-6, cells._hi - lo);
    const stops = [[255, 214, 102], [255, 143, 63], [255, 60, 80]];
    for (const [ix, iy, v] of cells) {
      const t = Math.min(1, (Math.log(Math.max(1e-6, v)) - lo) / span);
      if (t <= 0) continue;
      const u = t * 2, i = Math.min(1, Math.floor(u)), f = u - i, a = stops[i], b = stops[i + 1];
      const x0 = ix * cell, y0 = iy * cell;
      this.poly([[x0, y0], [x0 + cell, y0], [x0 + cell, y0 + cell], [x0, y0 + cell]],
        `rgba(${(a[0] + (b[0] - a[0]) * f) | 0},${(a[1] + (b[1] - a[1]) * f) | 0},${(a[2] + (b[2] - a[2]) * f) | 0},${(0.12 + 0.7 * t) * alpha})`, null);
    }
  }
}

// ---------------------------------------------------------------- playing a whole recording

/** Streams a recording in chunks from /api/clip/<file>/chunk and answers "where is everyone at t". */
export class ClipStream {
  constructor(file, { hz = 5, span = 24 } = {}) {
    this.file = file; this.hz = hz; this.span = span;
    this.chunks = new Map();        // index -> {data} | Promise
  }
  _key(t) { return Math.floor(t / this.span); }
  _get(i) {
    if (i < 0) return null;
    let c = this.chunks.get(i);
    if (!c) {
      const t0 = i * this.span, t1 = (i + 1) * this.span + 0.5;
      c = { p: fetch(`/api/clip/${encodeURIComponent(this.file)}/chunk?t0=${t0}&t1=${t1}&hz=${this.hz}`).then((r) => r.ok ? r.json() : null)
        .then((d) => { c.data = d; return d; }).catch(() => { this.chunks.delete(i); return null; }) };
      this.chunks.set(i, c);
      if (this.chunks.size > 8) {               // forget chunks far behind
        for (const k of [...this.chunks.keys()]) if (Math.abs(k - i) > 3) this.chunks.delete(k);
      }
    }
    return c;
  }
  prefetch(t) { this._get(this._key(t)); this._get(this._key(t) + 1); }
  ready(t) { const c = this._get(this._key(t)); return !!(c && c.data); }
  async wait(t) { const c = this._get(this._key(t)); return c ? c.p : null; }

  /** Road users at time t: [{id, c, L, W, x, y, h, trail:[[x,y]...]}] (positions in metres). */
  at(t, trailS = 0) {
    const c = this._get(this._key(t));
    this._get(this._key(t) + 1);
    if (!c || !c.data) return null;
    const d = c.data;
    const fpos = t / d.dt;
    const u = (fpos - d.f0) / d.step;              // fractional sample index in this chunk
    const out = [];
    for (const a of d.agents) {
      const n = a.x.length;
      const i = u - a.s;
      if (i < -0.01 || i > n - 1 + 0.01) continue;
      const i0 = Math.max(0, Math.min(n - 1, Math.floor(i))), i1 = Math.min(n - 1, i0 + 1), f = Math.max(0, Math.min(1, i - i0));
      const x = (a.x[i0] + (a.x[i1] - a.x[i0]) * f) / 100, y = (a.y[i0] + (a.y[i1] - a.y[i0]) * f) / 100;
      let h0 = a.h[i0] / 1000, h1 = a.h[i1] / 1000;
      let dh = h1 - h0; if (dh > Math.PI) dh -= TAU; if (dh < -Math.PI) dh += TAU;
      const r = { id: a.id, k: a.k, c: a.c, L: a.L, W: a.W, x, y, h: h0 + dh * f };
      if (trailS > 0) {
        const back = Math.ceil((trailS / d.dt) / d.step);
        const tr = [];
        for (let j = Math.max(0, i0 - back); j <= i0; j++) tr.push([a.x[j] / 100, a.y[j] / 100]);
        tr.push([x, y]);
        r.trail = tr;
      }
      out.push(r);
    }
    return out;
  }
}
