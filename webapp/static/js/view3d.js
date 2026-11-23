// View3D: a recording drawn in three dimensions. Each road user is a block of its measured
// footprint and a typical height for its class, standing on the picture of the place, which is
// laid onto the ground through the same calibration the flat view uses. Drag to turn, scroll to
// zoom, right-drag to move. The physics is unchanged: road users meet on the ground plane, so
// the 3D view shows exactly the same positions as the flat one.

import * as THREE from "three";
import { OrbitControls } from "/static/js/vendor/OrbitControls.js";
import { clsOf, SEV } from "./lib.js";

const HEIGHT = { car: 1.5, bus: 3.2, truck: 3.0, motorcycle: 1.3, bicycle: 1.3, three_wheeler: 1.8, pedestrian: 1.7, other: 1.8 };

function inv3(m) {
  const [a, b, c] = m[0], [d, e, f] = m[1], [g, h, i] = m[2];
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
  const det = a * A + b * B + c * C;
  return [[A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
          [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
          [C / det, -(a * h - b * g) / det, (a * e - b * d) / det]];
}
function apply(H, x, y) {
  const w = H[2][0] * x + H[2][1] * y + H[2][2];
  if (Math.abs(w) < 1e-12) return null;
  return [(H[0][0] * x + H[0][1] * y + H[0][2]) / w, (H[1][0] * x + H[1][1] * y + H[1][2]) / w, w];
}

export class View3D {
  constructor(host) {
    this.host = host;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.el = this.renderer.domElement;
    Object.assign(this.el.style, { position: "absolute", inset: "0", width: "100%", height: "100%", display: "block", zIndex: "0" });
    host.append(this.el);
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b0e12);
    this.scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x1a1d22, 1.1));
    const sun = new THREE.DirectionalLight(0xffffff, 1.4);
    sun.position.set(-60, 120, 40);
    this.scene.add(sun);
    this.camera = new THREE.PerspectiveCamera(42, 1, 0.3, 4000);
    this.controls = new OrbitControls(this.camera, this.el);
    this.controls.enableDamping = true;
    this.controls.maxPolarAngle = Math.PI * 0.48;      // never below the road
    this.box = new THREE.BoxGeometry(1, 1, 1);
    this.cyl = new THREE.CylinderGeometry(0.5, 0.5, 1, 12);
    this.lamp = new THREE.BoxGeometry(1, 1, 1);
    this.mats = new Map();
    this.meshes = new Map();
    this.rings = [];
    this.ringGeo = new THREE.TorusGeometry(1, 0.06, 6, 48);
    this._ro = new ResizeObserver(() => this._resize());
    this._ro.observe(host);
    this._resize();
    this.placed = false;
  }

  _resize() {
    const w = this.host.clientWidth || 800, h = this.host.clientHeight || 450;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  _mat(cls, hot) {
    const key = cls + (hot ? "*" : "");
    if (!this.mats.has(key)) {
      const col = new THREE.Color(clsOf(cls).color);
      this.mats.set(key, new THREE.MeshStandardMaterial({ color: col, roughness: 0.55, metalness: 0.1,
        emissive: hot ? new THREE.Color(0xffffff) : new THREE.Color(0x000000), emissiveIntensity: hot ? 0.35 : 0 }));
    }
    return this.mats.get(key);
  }

  /** Lay the place's picture on the ground. bg: {url, H (ground metres to image pixels), w, h}. */
  async setBackground(bg, around) {
    if (this.ground) { this.scene.remove(this.ground); this.ground.geometry.dispose(); this.ground = null; }
    let x0 = around[0] - 60, x1 = around[0] + 60, y0 = around[1] - 60, y1 = around[1] + 60;
    if (bg && bg.H) {
      // where the picture's pixels land on the ground (a perspective picture's top runs to the horizon)
      const Hi = inv3(bg.H), xs = [], ys = [];
      for (let i = 0; i <= 24; i++) for (let j = 0; j <= 24; j++) {
        const p = apply(Hi, (bg.w * i) / 24, (bg.h * j) / 24);
        if (p && p[2] > 0 && Math.hypot(p[0] - around[0], p[1] - around[1]) < 220) { xs.push(p[0]); ys.push(p[1]); }
      }
      if (xs.length > 8) { x0 = Math.min(...xs); x1 = Math.max(...xs); y0 = Math.min(...ys); y1 = Math.max(...ys); }
    }
    const geo = new THREE.PlaneGeometry(x1 - x0, y1 - y0, 140, 140);
    geo.rotateX(-Math.PI / 2);
    geo.translate((x0 + x1) / 2, 0, -(y0 + y1) / 2);
    const pos = geo.attributes.position, uv = geo.attributes.uv;
    const col = new Float32Array(pos.count * 3);
    for (let k = 0; k < pos.count; k++) {
      const x = pos.getX(k), y = -pos.getZ(k);
      let shade = 0.18, u = 0, v = 0;
      if (bg && bg.H) {
        const p = apply(bg.H, x, y);
        if (p && p[2] > 0) {
          u = p[0] / bg.w; v = 1 - p[1] / bg.h;
          if (u >= 0 && u <= 1 && v >= 0 && v <= 1) shade = 0.92;
        }
      }
      uv.setXY(k, Math.min(1, Math.max(0, u)), Math.min(1, Math.max(0, v)));
      col[3 * k] = col[3 * k + 1] = col[3 * k + 2] = shade;
    }
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const mat = new THREE.MeshBasicMaterial({ vertexColors: true, color: 0xffffff });
    if (bg && bg.url) {
      try {
        const tex = await new THREE.TextureLoader().loadAsync(bg.url);
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
        mat.map = tex;
        mat.needsUpdate = true;
      } catch (e) { /* plain ground */ }
    }
    this.ground = new THREE.Mesh(geo, mat);
    this.scene.add(this.ground);
    if (!this.placed) {
      const span = Math.max(30, Math.min(160, 0.6 * Math.max(x1 - x0, y1 - y0)));
      this.controls.target.set(around[0], 0, -around[1]);
      this.camera.position.set(around[0] - 0.15 * span, 0.75 * span, -around[1] + 0.95 * span);
      this.controls.update();
      this.placed = true;
    }
  }

  /** One moment: agents [{id, x, y, h, L, W, c}], live near misses [{x, y, sev, a, b}]. */
  update(agents, live, now) {
    const hot = new Set();
    for (const e of live) { hot.add(e.a); hot.add(e.b); }
    const seen = new Set();
    for (const a of agents || []) {
      if (a.x == null || !isFinite(a.x)) continue;
      seen.add(a.id);
      let g = this.meshes.get(a.id);
      const walker = a.c === "pedestrian";
      if (!g) {
        g = new THREE.Group();
        g.body = new THREE.Mesh(walker ? this.cyl : this.box, this._mat(a.c, false));
        g.add(g.body);
        if (!walker) {                                      // a pale strip on the front, so heading reads at a glance
          g.front = new THREE.Mesh(this.lamp, new THREE.MeshBasicMaterial({ color: 0xf5f7fa }));
          g.add(g.front);
        }
        this.scene.add(g);
        this.meshes.set(a.id, g);
      }
      const ht = HEIGHT[a.c] || HEIGHT.other;
      const L = walker ? 0.55 : Math.max(0.5, a.L || 4.5), W = walker ? 0.55 : Math.max(0.4, a.W || 1.8);
      g.body.scale.set(L, ht, W);
      g.body.position.set(0, ht / 2, 0);
      g.body.material = this._mat(a.c, hot.has(a.id));
      if (g.front) { g.front.scale.set(0.06, 0.28, W * 0.8); g.front.position.set(L / 2 + 0.02, ht * 0.62, 0); }
      g.position.set(a.x, 0, -a.y);
      g.rotation.y = a.h || 0;
      g.visible = true;
    }
    for (const [id, g] of this.meshes) if (!seen.has(id)) g.visible = false;
    // near misses as they happen: a pulsing ring on the ground
    while (this.rings.length < live.length) {
      const r = new THREE.Mesh(this.ringGeo, new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true }));
      r.rotation.x = Math.PI / 2;
      this.scene.add(r);
      this.rings.push(r);
    }
    this.rings.forEach((r, i) => {
      const e = live[i];
      r.visible = !!e;
      if (!e) return;
      const pulse = 0.5 + 0.5 * Math.sin(now / 160);
      r.material.color.set((SEV[e.sev] || SEV[1]).color);
      r.material.opacity = 0.65 + 0.35 * pulse;
      r.scale.setScalar(4.5 + 2.0 * pulse);
      r.position.set(e.x, 0.08, -e.y);
    });
  }

  render() { this.controls.update(); this.renderer.render(this.scene, this.camera); }

  destroy() {
    this._ro.disconnect();
    this.controls.dispose();
    this.renderer.dispose();
    this.el.remove();
  }
}
