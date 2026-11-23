// Small hand-made charts (no library): horizontal bars, a stacked share bar, the gap-over-time line
// chart of a near miss, and column bars. All take plain arrays and return elements.

import { h, num, int, showTip, hideTip, tipRows, MECH } from "./lib.js";

const NS = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  for (const k of kids) if (k != null) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return el;
}

/** rows: [{label, value, note?}] -> labelled horizontal bars, longest first. */
export function barList(rows, { fmt = (v) => num(v, 0), color = "var(--accent)", max = null, onClick = null } = {}) {
  const m = max || Math.max(1e-9, ...rows.map((r) => r.value));
  return h("div.bars", rows.map((r) => {
    const row = h("div.bar-row", { title: r.note || "" },
      h("div.lbl", r.label),
      h("div.track", h("div.fill", { style: { width: Math.max(1.5, (100 * r.value) / m) + "%", background: r.color || color } })),
      h("div.val", fmt(r.value)));
    if (onClick) { row.style.cursor = "pointer"; row.addEventListener("click", () => onClick(r)); }
    return row;
  }));
}

/** The four ways a near miss can be pushed into a crash, as a stacked bar with a legend. */
export function shareBar(share, { legend = false } = {}) {
  const keys = Object.keys(MECH).filter((k) => share && share[k] > 0);
  const bar = h("div.share", keys.map((k) => {
    const seg = h("i", { style: { width: share[k] + "%", background: MECH[k].color } });
    seg.addEventListener("mousemove", (e) => showTip(e.clientX, e.clientY, tipRows(MECH[k].label, [["share of the risk", num(share[k], 0) + "%"]])));
    seg.addEventListener("mouseleave", hideTip);
    return seg;
  }));
  if (!legend) return bar;
  return h("div", { style: { display: "grid", gap: "8px" } }, bar,
    h("div.legend", keys.map((k) => h("span", h("i", { style: { background: MECH[k].color } }), MECH[k].label, " ", h("b", num(share[k], 0) + "%")))));
}

/**
 * The distance between the two road users over time: what happened (solid) and the what-if
 * (dashed pink), with the riskiest moment and the what-if's contact marked. Returns
 * {el, setNow(t), setWhatif(series, contact)}.
 */
export function gapChart({ t, real, whatif = null, contact = null, onSeek = null }) {
  let W = 640;
  const Hh = 190, L = 40, R = 12, T = 12, B = 24;
  const svg = s("svg", { viewBox: `0 0 ${W} ${Hh}`, class: "chart", style: "height:190px", role: "img", "aria-label": "distance between the two road users over time" });
  const allV = () => [...real, ...(whatif || [])].filter((v) => v != null && isFinite(v));
  let vmax = 1;
  const x = (tt) => L + ((tt - t[0]) / (t[t.length - 1] - t[0])) * (W - L - R);
  const y = (v) => T + (1 - Math.min(v, vmax) / vmax) * (Hh - T - B);
  const gGrid = s("g"), gReal = s("g"), gWhat = s("g"), gMarks = s("g"), gNow = s("g");
  svg.append(gGrid, gReal, gWhat, gMarks, gNow);

  function path(series, cls, attrs) {
    let d = "", pen = false;
    series.forEach((v, i) => {
      if (v == null || !isFinite(v)) { pen = false; return; }
      d += (pen ? "L" : "M") + x(t[i]).toFixed(1) + " " + y(v).toFixed(1) + " ";
      pen = true;
    });
    return s("path", Object.assign({ d, fill: "none", class: cls }, attrs));
  }
  function draw() {
    const vals = allV();
    vmax = Math.max(1, Math.min(12, (vals.length ? Math.max(...vals) : 4) * 1.05));
    gGrid.replaceChildren();
    const step = vmax > 6 ? 2 : vmax > 3 ? 1 : 0.5;
    for (let v = 0; v <= vmax + 1e-9; v += step) {
      gGrid.append(s("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: v === 0 ? "zero" : "gl" }));
      gGrid.append(s("text", { x: L - 6, y: y(v) + 3.5, "text-anchor": "end" }, (v === 0 ? "0" : num(v, step < 1 ? 1 : 0)) + (v === 0 ? "" : " m")));
    }
    for (let tt = Math.ceil(t[0]); tt <= t[t.length - 1]; tt += 1) {
      gGrid.append(s("text", { x: x(tt), y: Hh - 7, "text-anchor": "middle" }, (tt > 0 ? "+" : "") + tt + " s"));
    }
    gReal.replaceChildren(path(real, "", { stroke: "var(--text)", "stroke-width": 2, "stroke-linejoin": "round" }));
    gWhat.replaceChildren(whatif ? path(whatif, "", { stroke: "#ff5ca8", "stroke-width": 2, "stroke-dasharray": "5 3" }) : "");
    gMarks.replaceChildren(
      s("line", { x1: x(0), x2: x(0), y1: T, y2: Hh - B, stroke: "var(--near)", "stroke-width": 1, "stroke-dasharray": "2 3" }),
      contact != null ? s("circle", { cx: x(contact), cy: y(0), r: 4.5, fill: "#ff5ca8", stroke: "var(--panel)", "stroke-width": 2 }) : "");
  }
  draw();
  const now = s("line", { y1: T, y2: Hh - B, stroke: "var(--accent)", "stroke-width": 1.5 });
  gNow.append(now);
  const box = h("div", { style: { position: "relative" } }, svg);
  let lastNow = t[0];
  new ResizeObserver(() => {                         // the chart is drawn at the width it is shown at
    const w = Math.round(box.clientWidth);
    if (!w || w === W) return;
    W = w;
    svg.setAttribute("viewBox", `0 0 ${W} ${Hh}`);
    draw();
    api.setNow(lastNow);
  }).observe(box);
  svg.addEventListener("mousemove", (e) => {
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const tt = t[0] + ((px - L) / (W - L - R)) * (t[t.length - 1] - t[0]);
    const i = Math.max(0, Math.min(t.length - 1, Math.round((tt - t[0]) / (t[1] - t[0]))));
    showTip(e.clientX, e.clientY, tipRows((t[i] > 0 ? "+" : "") + num(t[i], 1) + " s", [
      ["what happened", real[i] == null ? "–" : num(real[i], 2) + " m"],
      whatif ? ["what-if", whatif[i] == null ? "–" : num(whatif[i], 2) + " m"] : null]));
  });
  svg.addEventListener("mouseleave", hideTip);
  svg.addEventListener("click", (e) => {
    if (!onSeek) return;
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    onSeek(t[0] + ((px - L) / (W - L - R)) * (t[t.length - 1] - t[0]));
  });
  svg.style.cursor = onSeek ? "pointer" : "";
  const api = {
    el: box,
    setNow(tt) { lastNow = tt; const X = x(Math.max(t[0], Math.min(t[t.length - 1], tt))); now.setAttribute("x1", X); now.setAttribute("x2", X); },
    setWhatif(series, c) { whatif = series; contact = c; draw(); },
  };
  return api;
}

/** Columns: rows [{label, value, sub?}] with hover; for near misses per recording. */
export function columns(rows, { fmt = (v) => num(v, 0), unit = "", height = 150, onClick = null } = {}) {
  const W = Math.max(320, rows.length * 34), Hh = height, B = 22, T = 8;
  const m = Math.max(1e-9, ...rows.map((r) => r.value));
  const svg = s("svg", { viewBox: `0 0 ${W} ${Hh}`, class: "chart", style: `height:${height}px` });
  const bw = (W / rows.length) * 0.66;
  rows.forEach((r, i) => {
    const cx = (i + 0.5) * (W / rows.length);
    const bh = ((Hh - B - T) * r.value) / m;
    const rect = s("rect", { x: cx - bw / 2, y: Hh - B - bh, width: bw, height: Math.max(1, bh), rx: 3, fill: r.color || "var(--accent)" });
    rect.addEventListener("mousemove", (e) => showTip(e.clientX, e.clientY, tipRows(r.label, [[unit || "value", fmt(r.value)], r.sub ? ["", r.sub] : null])));
    rect.addEventListener("mouseleave", hideTip);
    if (onClick) { rect.style.cursor = "pointer"; rect.addEventListener("click", () => onClick(r)); }
    svg.append(rect);
    if (rows.length <= 16) svg.append(s("text", { x: cx, y: Hh - 7, "text-anchor": "middle" }, r.short || ""));
  });
  return svg;
}

export { int };
