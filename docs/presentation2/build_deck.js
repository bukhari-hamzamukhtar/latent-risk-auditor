// Builds docs/PID_52_Presentation-II.pptx: static slides in the Presentation I style
// (GIKI maroon, Cambria headings, Calibri body) with larger text for a long hall.
// Run: set NODE_PATH to a folder holding pptxgenjs, then: node build_deck.js
const pptxgen = require("pptxgenjs");
const path = require("path");

const DOCS = path.resolve(__dirname, "..");
const ROOT = path.resolve(DOCS, "..");
const P = (...a) => path.join(...a);
const LOGO = P(DOCS, "giki_logo_t.png");
const SHOT = (n) => P(DOCS, "srs", "screens", n + ".jpg");

const C = {
  maroon: "6E1423", dark: "570D18", darker: "43070F", circle: "62131F",
  ink: "2B2B2B", muted: "5F5F5F", pink: "F8F1F1", pinkLine: "D9B3B9",
  cream: "FBF6EC", creamLine: "D9B86A", gold: "B8891E", goldLight: "E2BC5E",
  blueFill: "E1ECF4", blueLine: "2C6E9B", tealFill: "E0F0E9", tealLine: "2E8B6E",
  greyFill: "EFEFEF", greyLine: "8A8A8A", white: "FFFFFF",
};
const HF = "Cambria", BF = "Calibri";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.title = "Presentation II: Specification and Design";
pres.company = "GIK Institute";

const MAIN_TOTAL = 20;
let mainNo = 0, backupNo = 0;

function frame(slide, title, opts = {}) {
  slide.background = { color: C.white };
  if (opts.backup) {
    slide.addText("BACKUP", { x: 0.6, y: 0.22, w: 2, h: 0.32, fontFace: BF, fontSize: 14, bold: true,
      color: C.gold, charSpacing: 2, margin: 0 });
  }
  slide.addText(title, { x: 0.6, y: 0.45, w: 11.2, h: 0.75, fontFace: HF, fontSize: 34, bold: true,
    color: C.maroon, margin: 0, valign: "middle" });
  slide.addImage({ path: LOGO, x: 12.2, y: 0.3, w: 0.78, h: 0.78 });
  const label = opts.backup ? `B${++backupNo}` : `${++mainNo}/${MAIN_TOTAL}`;
  slide.addText(label, { x: 11.9, y: 7.08, w: 1.0, h: 0.3, fontFace: BF, fontSize: 14, color: C.muted,
    align: "right", margin: 0 });
  if (opts.sub) {
    slide.addText(opts.sub, { x: 0.6, y: 1.2, w: 11.4, h: 0.45, fontFace: BF, fontSize: 20, italic: true,
      color: C.muted, margin: 0, valign: "middle" });
  }
}

function card(slide, x, y, w, h, fill = C.pink, line = C.pinkLine) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06,
    fill: { color: fill }, line: { color: line, width: 1.25 } });
}

function band(slide, y, text, h = 0.7, fs = 21) {
  slide.addText(text, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 0.6, y, w: 12.13, h,
    fill: { color: C.cream }, line: { color: C.creamLine, width: 1.25 }, fontFace: HF, fontSize: fs, bold: true,
    color: C.maroon, valign: "middle", margin: 12 });
}

function numDot(slide, x, y, n, d = 0.46, fs = 18) {
  slide.addText(String(n), { shape: pres.shapes.OVAL, x, y, w: d, h: d, fill: { color: C.gold },
    line: { color: C.white, width: 1.5 }, fontFace: HF, fontSize: fs, bold: true, color: C.white,
    align: "center", valign: "middle", margin: 0 });
}

function darkBackground(slide) {
  slide.background = { color: C.dark };
  slide.addShape(pres.shapes.OVAL, { x: -2.2, y: -2.4, w: 6.2, h: 6.2, fill: { color: C.circle }, line: { type: "none" } });
  slide.addShape(pres.shapes.OVAL, { x: 9.6, y: 4.3, w: 5.6, h: 5.6, fill: { color: C.circle }, line: { type: "none" } });
}

function cellRows(header, rows, o = {}) {
  const hdr = header.map((t) => ({ text: t, options: { bold: true, color: C.white, fill: { color: C.maroon },
    fontFace: HF, fontSize: o.hfs || 18 } }));
  const body = rows.map((r, i) => r.map((t, j) => {
    const base = { fontFace: BF, fontSize: o.fs || 18, color: C.ink,
      fill: { color: i % 2 ? C.white : C.pink }, valign: "middle" };
    if (j === 0 && o.firstBold) Object.assign(base, { bold: true, color: C.maroon });
    if (typeof t === "object") return { text: t.text, options: Object.assign(base, t.options) };
    return { text: t, options: base };
  }));
  return [hdr, ...body];
}

const tableBorder = { type: "solid", color: "E3D3D6", pt: 0.75 };

// A real SRS diagram on the left, as large as the slide allows, and numbered reading points on the right.
const DIAG = (n) => P(DOCS, "srs", "diagrams", n + ".png");
function diagramMain(title, name, iw, ih, points, notes, fs = 18) {
  const s = pres.addSlide();
  frame(s, title);
  const top = 1.35, maxH = 5.85, maxW = 7.2;
  let h = maxH, w = h * iw / ih;
  if (w > maxW) { w = maxW; h = w * ih / iw; }
  s.addImage({ path: DIAG(name), x: 0.6, y: top, w, h });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: top, w, h, fill: { type: "none" },
    line: { color: C.pinkLine, width: 1 } });
  const px = 0.6 + w + 0.4, pw = 12.73 - px, step = maxH / points.length;
  points.forEach(([hd, b], i) => {
    const y = top + i * step;
    numDot(s, px, y + 0.04, i + 1, 0.44, 17);
    s.addText([{ text: hd, options: { fontFace: HF, fontSize: fs + 1, bold: true, color: C.maroon, breakLine: true } },
      { text: b, options: { fontFace: BF, fontSize: fs, color: C.ink } }],
      { x: px + 0.6, y, w: pw - 0.6, h: step - 0.08, valign: "top", margin: 0 });
  });
  s.addNotes(notes);
  return s;
}

// ---- Walk-through: one diagram shown as several slides that PowerPoint Morph animates between.
// Each step is its own slide (same number in the corner). A step with a region zooms the picture so that
// region fills the left window, dims the rest, and shows that step's point on the right; a step with no
// region shows the whole diagram with every point, exactly like diagramMain. The objects keep the same
// "!!" names on every step, which is what tells Morph to move and scale them instead of fading.
const MORPH = [];                      // 1-based numbers of the slides that enter with Morph
let slideCount = 0;
const _addSlide = pres.addSlide.bind(pres);
pres.addSlide = (...a) => { slideCount++; return _addSlide(...a); };

const WIN = { x: 0.6, y: 1.35, w: 8.55, h: 5.85 };
const WHITE = { color: C.white };
function walkthrough(title, img, iw, ih, points, steps, keepNum = false) {
  const num = keepNum ? mainNo : ++mainNo;
  steps.forEach((st, k) => {
    const s = pres.addSlide();
    MORPH.push(slideCount);
    s.background = { color: C.white };
    const pic = st.image || img;
    let sc, ix, iy, reg = null;
    if (st.region) {
      const [x0, y0, x1, y1] = st.region, rw = x1 - x0, rh = y1 - y0;
      const base = WIN.h / ih;                                   // the scale of the whole-diagram view
      sc = Math.min(WIN.w / rw, WIN.h / rh, base * (st.zoom || 99));
      ix = WIN.x + WIN.w / 2 - (x0 + rw / 2) * sc;
      const hh = st.header ? st.header[1] * Math.min(WIN.w / rw, WIN.h / rh, base * (st.zoom || 99)) : 0;
      iy = WIN.y + hh + (WIN.h - hh) / 2 - (y0 + rh / 2) * sc;
      // keep the picture covering the window, so a part at the top or bottom sits at the edge, not mid-air
      if (ih * sc >= WIN.h) iy = Math.min(WIN.y, Math.max(WIN.y + WIN.h - ih * sc, iy));
      if (iw * sc >= WIN.w) ix = Math.min(WIN.x, Math.max(WIN.x + WIN.w - iw * sc, ix));
      reg = { x: ix + x0 * sc, y: iy + y0 * sc, w: rw * sc, h: rh * sc };
    } else {
      sc = WIN.h / ih; ix = WIN.x; iy = WIN.y;
    }
    s.addImage({ path: pic, x: ix, y: iy, w: iw * sc, h: ih * sc, objectName: "!!diagram" });
    if (reg && !st.image) {                                       // dim what is outside the part
      const dim = { fill: { color: C.white, transparency: 12 }, line: { type: "none" } };
      const top = Math.max(WIN.y, reg.y), bot = Math.min(WIN.y + WIN.h, reg.y + reg.h);
      const lft = Math.max(WIN.x, reg.x), rgt = Math.min(WIN.x + WIN.w, reg.x + reg.w);
      s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: WIN.x, y: WIN.y, w: WIN.w, h: Math.max(0.01, top - WIN.y),
        objectName: "!!dimTop" }, dim));
      s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: WIN.x, y: bot, w: WIN.w,
        h: Math.max(0.01, WIN.y + WIN.h - bot), objectName: "!!dimBottom" }, dim));
      s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: WIN.x, y: top, w: Math.max(0.01, lft - WIN.x),
        h: Math.max(0.01, bot - top), objectName: "!!dimLeft" }, dim));
      s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: rgt, y: top, w: Math.max(0.01, WIN.x + WIN.w - rgt),
        h: Math.max(0.01, bot - top), objectName: "!!dimRight" }, dim));
    }
    if (reg && st.header && reg.y > WIN.y + 0.05) {               // keep the column names in view
      const [hp, hh] = st.header;
      s.addImage({ path: hp, x: ix, y: WIN.y, w: iw * sc, h: hh * sc, objectName: "!!header" });
      s.addShape(pres.shapes.LINE, { x: WIN.x, y: WIN.y + hh * sc, w: WIN.w, h: 0,
        line: { color: C.pinkLine, width: 1.25 }, objectName: "!!headerLine" });
    }
    // white masks around the window keep a zoomed picture off the title and the text
    const mask = { fill: WHITE, line: { type: "none" } };
    s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: 0, y: 0, w: 13.333, h: WIN.y, objectName: "!!maskTop" }, mask));
    s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: 0, y: WIN.y + WIN.h, w: 13.333, h: 7.5 - WIN.y - WIN.h,
      objectName: "!!maskBottom" }, mask));
    s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: 0, y: 0, w: WIN.x, h: 7.5, objectName: "!!maskLeft" }, mask));
    s.addShape(pres.shapes.RECTANGLE, Object.assign({ x: WIN.x + WIN.w, y: 0, w: 13.333 - WIN.x - WIN.w, h: 7.5,
      objectName: "!!maskRight" }, mask));
    s.addShape(pres.shapes.RECTANGLE, { x: WIN.x, y: WIN.y, w: reg ? WIN.w : iw * sc, h: WIN.h,
      fill: { type: "none" }, line: { color: C.pinkLine, width: 1 }, objectName: "!!frame" });

    s.addText(title, { x: 0.6, y: 0.45, w: 11.2, h: 0.75, fontFace: HF, fontSize: 34, bold: true, color: C.maroon,
      margin: 0, valign: "middle", objectName: "!!title" });
    s.addImage({ path: LOGO, x: 12.2, y: 0.3, w: 0.78, h: 0.78, objectName: "!!logo" });
    s.addText(`${num}/${MAIN_TOTAL}`, { x: 11.9, y: 7.08, w: 1.0, h: 0.3, fontFace: BF, fontSize: 14,
      color: C.muted, align: "right", margin: 0, objectName: "!!pageno" });

    if (st.region) {                                              // one point, large, beside the zoomed part
      const [hd, b] = st.panel || points[st.point];
      const px = WIN.x + WIN.w + 0.35, pw = 12.73 - px;
      const n = st.panel ? k : st.point + 1;
      numDot(s, px, 2.2, n, 0.62, 24);
      s.addText([{ text: hd, options: { fontFace: HF, fontSize: 25, bold: true, color: C.maroon, breakLine: true } },
        { text: b, options: { fontFace: BF, fontSize: 21, color: C.ink } }],
        { x: px, y: 3.0, w: pw, h: 3.6, valign: "top", margin: 0, paraSpaceAfter: 8 });
    } else {                                                      // the whole diagram and every point
      const w = iw * sc, px = 0.6 + w + 0.4, pw = 12.73 - px, step = WIN.h / points.length;
      points.forEach(([hd, b], i) => {
        const y = WIN.y + i * step;
        numDot(s, px, y + 0.04, i + 1, 0.44, 17);
        s.addText([{ text: hd, options: { fontFace: HF, fontSize: 19, bold: true, color: C.maroon, breakLine: true } },
          { text: b, options: { fontFace: BF, fontSize: 18, color: C.ink } }],
          { x: px + 0.6, y, w: pw - 0.6, h: step - 0.08, valign: "top", margin: 0 });
      });
    }
    s.addNotes(st.notes);
  });
}

// ------------------------------------------------------------------ 1. Title
{
  const s = pres.addSlide();
  darkBackground(s);
  s.addImage({ path: LOGO, x: 6.07, y: 0.45, w: 1.2, h: 1.2 });
  s.addText("Neurosymbolic Counterfactual Kinematics\nfor Automated Latent Risk Auditing", {
    x: 0.8, y: 1.85, w: 11.73, h: 1.55, fontFace: HF, fontSize: 40, bold: true, color: C.white,
    align: "center", valign: "middle", margin: 0 });
  s.addText("Presentation II  ·  Specification and Design", { x: 0.8, y: 3.5, w: 11.73, h: 0.5,
    fontFace: HF, fontSize: 24, color: C.goldLight, align: "center", margin: 0 });
  s.addText([
    { text: "Syed Hamza Mukhtar Bukhari 2023682   ·   Muhammad Saim 2023503", options: { breakLine: true } },
    { text: "Muhammad Hashir Awaiz 2023429   ·   Muhammad Moosa 2023469" },
  ], { x: 0.8, y: 4.35, w: 11.73, h: 0.85, fontFace: BF, fontSize: 20, color: C.white, align: "center",
    margin: 0, lineSpacingMultiple: 1.1 });
  s.addText("Supervisor  Dr. Khurram Jadoon        Co-Supervisor  Engr. Ahsan Shah", { x: 0.8, y: 5.4,
    w: 11.73, h: 0.45, fontFace: BF, fontSize: 20, color: C.goldLight, align: "center", margin: 0 });
  s.addText("Senior Design Project  ·  PID 52  ·  Faculty of Computer Science and Engineering  ·  GIK Institute, Topi",
    { x: 0.8, y: 6.55, w: 11.73, h: 0.4, fontFace: BF, fontSize: 15, color: "E8D5D8", align: "center", margin: 0 });
  s.addNotes("About 30 seconds. Read the title once and name the team. Say: today is Presentation II, the "
    + "specification and design. We start with a one-slide recap, then how we gathered the requirements, the "
    + "architecture and the UML design, the models we tested, the screens we prototyped, the requirements "
    + "themselves, how they map to the design, and how the work is split. At the end we answer the two points "
    + "the panel raised at Presentation I.");
}

// ------------------------------------------------------------------ 2. Introduction
{
  const s = pres.addSlide();
  frame(s, "Introduction: What We Are Building");
  band(s, 1.35, "Ask every near miss: what is the smallest change that would have made it a crash?", 0.85, 22);
  const steps = [
    ["Footage in", "Video from cameras that already exist, or tracks from open datasets"],
    ["Replay with one small change", "Each close encounter is replayed with one road user a little earlier, later, or braking later"],
    ["A ranked report", "Near misses per site, a risk map, replays and an action sheet in plain words"],
  ];
  steps.forEach(([h, b], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 2.45, 3.85, 2.3);
    numDot(s, x + 0.25, 2.65, i + 1);
    s.addText(h, { x: x + 0.85, y: 2.6, w: 2.85, h: 0.56, fontFace: HF, fontSize: 22, bold: true,
      color: C.maroon, valign: "middle", margin: 0 });
    s.addText(b, { x: x + 0.25, y: 3.3, w: 3.4, h: 1.35, fontFace: BF, fontSize: 19, color: C.ink,
      valign: "top", margin: 0 });
    if (i < 2) s.addText("›", { x: x + 3.82, y: 3.25, w: 0.35, h: 0.6, fontFace: HF, fontSize: 40,
      bold: true, color: C.gold, align: "center", valign: "middle", margin: 0 });
  });
  const stats = [["60 h", "of real traffic video collected"], ["28", "sites in 6 countries"]];
  stats.forEach(([n, l], i) => {
    const x = 0.6 + i * 3.08;
    card(s, x, 5.05, 2.9, 1.75, C.white, C.pinkLine);
    s.addText(n, { x, y: 5.15, w: 2.9, h: 0.85, fontFace: HF, fontSize: 40, bold: true, color: C.maroon,
      align: "center", valign: "middle", margin: 0 });
    s.addText(l, { x: x + 0.1, y: 6.0, w: 2.7, h: 0.65, fontFace: BF, fontSize: 18, color: C.muted,
      align: "center", valign: "top", margin: 0 });
  });
  card(s, 6.76, 5.05, 5.97, 1.75, C.darker, C.darker);
  s.addText([
    { text: "Built for Pakistan's Safe Cities", options: { fontFace: HF, fontSize: 21, bold: true, color: C.goldLight,
      breakLine: true } },
    { text: "Find the danger before anyone is hurt: fewer crashes and injuries, less spent on repairs and "
      + "surgery, and streets where people can walk safely.", options: { fontFace: BF, fontSize: 17, color: C.white } },
  ], { x: 6.96, y: 5.12, w: 5.6, h: 1.6, valign: "middle", margin: 0 });
  s.addNotes("About 1 minute. Cities around the world are moving to Safe City systems, and research on world "
    + "models now lets a computer ask what would have happened. Pakistan already has the cameras: the Punjab Safe "
    + "Cities Authority runs more than 8,000 in Lahore alone. But road safety work here still starts from crash "
    + "records, which come late and miss many deaths, so someone has to get hurt first. Near misses are far more "
    + "common and already on camera. Our product, the Latent Risk Auditor, replays each close encounter with one "
    + "small change and finds the smallest change that would have caused a crash. That number is the risk margin. "
    + "Finding danger early means fewer crashes and injuries, less money spent on repairs and hospital bills, and "
    + "streets where people can walk safely. We have collected 60 hours of real traffic video from 28 sites in "
    + "6 countries to build and test it.");
}

// ------------------------------------------------------------------ 5. Requirement gathering
{
  const s = pres.addSlide();
  frame(s, "Requirement Gathering Methodology");
  const m = [
    ["Documents and records", "We read Pakistan's crash records, Safe City reports, and how engineers judge near misses today.",
      "what the product must cover"],
    ["Supervisor and panel", "Regular meetings with our supervisors, and the panel's comments at Presentation I.",
      "a focus on Pakistani traffic"],
    ["Existing tools", "We studied what today's safety measures (TTC and PET) can and cannot show.",
      "the risk margin, our main idea"],
    ["Real data, tested first", "We collected six open traffic datasets and checked each with tools such as YOLO before using it.",
      "checks for bad or broken data"],
    ["Users and their tasks", "We listed who will use the product and what each needs, e.g. an officer adding an hour of video.",
      "the reports and the web app"],
    ["A prototype of every page", "We built a clickable mock-up of every screen and tried it on real clips.",
      "simpler screens, fixed requirements"],
    ["Hand-solved examples", "We worked out small cases by hand first, so the answers can be checked.",
      "a test for every feature"],
  ];
  const cw = 2.9, ch = 2.5;
  m.forEach(([h, b, r], i) => {
    const row = Math.floor(i / 4), col = i % 4;
    const x = row === 0 ? 0.6 + col * 3.08 : 0.6 + 1.54 + col * 3.08, y = 1.4 + row * 2.72;
    card(s, x, y, cw, ch);
    numDot(s, x + 0.15, y + 0.17, i + 1, 0.42, 16);
    s.addText(h, { x: x + 0.65, y: y + 0.1, w: 2.18, h: 0.6, fontFace: HF, fontSize: 18, bold: true,
      color: C.maroon, valign: "middle", margin: 0 });
    s.addText(b, { x: x + 0.15, y: y + 0.76, w: 2.62, h: 1.2, fontFace: BF, fontSize: 16, color: C.ink,
      valign: "top", margin: 0 });
    s.addText([{ text: "Led to: ", options: { bold: true, color: C.gold } }, { text: r, options: { color: C.maroon } }],
      { x: x + 0.15, y: y + 1.95, w: 2.62, h: 0.5, fontFace: BF, fontSize: 15, valign: "middle", margin: 0 });
  });
  s.addNotes("About 1 minute 15 seconds (10 marks). Each card is one way we found or checked our requirements, and "
    + "the gold 'Led to' line is what that method added to the SRS. Spend most of the time on two. Card 4: before "
    + "relying on any dataset we collected it and tested it with tools such as YOLO, and that showed problems early, "
    + "for example a dataset whose clock froze, so we added data-quality checks. Card 6: we built a clickable "
    + "prototype of every screen in parallel with this testing, and whenever a prototype showed a requirement was "
    + "wrong, we changed the requirement. That is why our UI screens appear in the SRS already. The full list, with "
    + "the exact requirements each method shaped, is SRS Table 5.");
}

// ------------------------------------------------------------------ Architecture (development view)
const ARCH_POINTS = [
  ["Users", "Every user works in a web browser. No command line is needed."],
  ["Pages and server", "Each page asks the Python server on the same computer, which queues the long jobs."],
  ["Core engine", "Readable rules do the reasoning: conflict scan, margin search, what-if sweep, world model."],
  ["Perception", "Turns video into road users in metres. Grey boxes are the only learned (neural) parts."],
  ["Storage", "Everything is saved as plain files, and results flow back up to the pages."],
];
walkthrough("Proposed Software Architecture", DIAG("architecture"), 1950, 2397, ARCH_POINTS, [
  { region: [0, 135, 1950, 393], point: 0, notes: "Part 1, the users. We go through the architecture one layer "
    + "at a time, top to bottom. Every kind of user works in an ordinary web browser; none of them needs a "
    + "command line." },
  { region: [0, 414, 1950, 1155], point: 1, notes: "Part 2, the pages and the server. The pages are what the "
    + "user sees. Each page sends its request to a Python web server on the same computer: the REST API answers "
    + "it, and a job queue runs the long audits one at a time." },
  { region: [0, 1176, 1950, 1746], point: 2, notes: "Part 3, the core engine. This is where the reasoning "
    + "happens, with rules a person can read: the conflict scan, the margin search, the what-if sweep and the "
    + "world model. The only grey box here is the plain-English reader, which can use an outside language model." },
  { region: [0, 1767, 1950, 2097], point: 3, notes: "Part 4, perception and data preparation. Perception turns "
    + "video into road users in metres; it is the other learned part, and it can run on a free GPU notebook. "
    + "Open datasets come in through converters, and the kinematic state smooths every track." },
  { region: [0, 2118, 1950, 2397], point: 4, notes: "Part 5, storage. Everything is kept as plain files on the "
    + "local disk, with no database server. Results flow back up the same layers to the pages." },
  { region: null, notes: "The whole picture again. A request goes down the layers and the answer comes back up. "
    + "Grey boxes are learned from data (the detector and the optional language model); white boxes are rules a "
    + "person can read. That split is what 'neurosymbolic' in our title means, and it is why every result can be "
    + "traced back to its frames." },
]);

// ------------------------------------------------------------------ Use case diagram
const UC_POINTS = [
  ["Six user groups", "Led by the traffic engineer or Safe City operator, who has no programming background."],
  ["Main tasks", "Add footage, run an audit, view the risk map and near misses, ask a what-if."],
  ["Outside helpers", "The camera, the GPU notebook and the language model."],
  ["Links between tasks", "Adding footage always runs an audit. Marking ground points and plain-English questions are optional extras."],
];
const UC = require(P(__dirname, "img", "uc_regions.json")).regions;
const UCI = (n) => P(__dirname, "img", "uc_" + n + ".png");
walkthrough("Use Case Diagram", UCI("full"), 1950, 2376, UC_POINTS, [
  { region: null, notes: "About 1 minute 30 seconds for the whole walk-through. First the whole diagram: the "
    + "users on the left and right, the tasks in the middle, and lines showing who does what. Now one user at a "
    + "time." },
  { region: UC.engineer, image: UCI("engineer"), zoom: 1.6, panel: ["Traffic engineer / Safe City operator",
    "Our main user. Adds footage, runs audits, reads the risk map, asks what-ifs and prints reports."],
    notes: "The traffic engineer or Safe City operator: the user we designed for first. They use almost every task." },
  { region: UC.researcher, image: UCI("researcher"), zoom: 1.6, panel: ["Road safety researcher",
    "Ranks sites, studies near misses and what-ifs, exports the data, and checks labelled conflicts."],
    notes: "The researcher uses the same analysis tasks, and also checks our results against conflicts that "
    + "others labelled." },
  { region: UC.plant, image: UCI("plant"), zoom: 1.6, panel: ["Plant safety officer",
    "Adds footage of a plant's own roads, then reads its risk map and action sheet."],
    notes: "A plant safety officer, for example at a factory or a port, only needs two tasks." },
  { region: UC.insurer, image: UCI("insurer"), zoom: 1.6, panel: ["Insurer / investigator",
    "Finds a near miss, exports it, and prints an incident report."],
    notes: "An insurer or investigator looks up a specific near miss and prints its one-page report." },
  { region: UC.reviewer, image: UCI("reviewer"), zoom: 1.6, panel: ["Project team reviewer",
    "Opens each near miss in the what-if lab and judges it by hand."],
    notes: "The project team reviewer checks near misses by eye: real, a tracking error, or unsure." },
  { region: UC.admin, image: UCI("admin"), zoom: 1.6, panel: ["Administrator",
    "Runs batch audits and keeps the team copy running."],
    notes: "The administrator runs large batches and looks after the shared team copy." },
  { region: UC.systems, image: UCI("systems"), zoom: 1.6, panel: ["Outside systems",
    "The camera sends footage, the GPU notebook runs the detector, and the language model reads plain-English questions."],
    notes: "These three are not people but other systems the product calls on." },
  { region: UC.links, image: UCI("links"), zoom: 1.6, panel: ["Links between tasks",
    "Adding footage always runs an audit (include). Marking ground points and asking in plain English are optional extras (extend)."],
    notes: "The dashed arrows. Include means the two always happen together; extend means an optional extra step." },
  { region: null, notes: "The whole diagram again, now that each part has been explained." },
]);

// ------------------------------------------------------------------ Class diagram
const CLS_POINTS = [
  ["How to read it", "Each box is one part of the code, with its data and its functions."],
  ["Top", "The web server, the job queue, and the jobs it holds."],
  ["Middle", "The engine: margin search, world model, and the plain-English reader."],
  ["Bottom", "Perception creates the tracks of a recording, which every other part reads."],
  ["Grey boxes", "The learned parts. All the others are readable rules."],
];
walkthrough("Class Diagram", DIAG("classes"), 1950, 2244, CLS_POINTS, [
  { region: null, notes: "About 1 minute 15 seconds for the walk-through. Each Python module is drawn as a class, "
    + "with its data in the middle section and its functions at the bottom. We read it in three parts: top, middle "
    + "and bottom." },
  { region: [0, 0, 1950, 445], point: 1, notes: "The top: the REST API answers the browser, the job queue keeps a "
    + "list of jobs, and each job is a small record file. The hollow diamond means the queue holds jobs." },
  { region: [0, 470, 1950, 1580], point: 2, notes: "The middle is the engine. The engine adapter and the job "
    + "runner call into it; the plain-English reader turns a question into a change; the audit pipeline runs the "
    + "steps; the margin search and the world model do the reasoning. The filled diamond means a world is made of "
    + "paths, one for each road user." },
  { region: [0, 1655, 1950, 2095], point: 3, notes: "The bottom: perception creates the tracks of a recording, and "
    + "the conflict scan reads them. Every other part reads the same recording." },
  { region: null, notes: "The whole diagram again. Grey boxes, the plain-English reader and perception, are the "
    + "learned parts; all the others are readable rules." },
]);

// ------------------------------------------------------------------ Sequence diagram
const SEQ_POINTS = [
  ["Upload", "The engineer picks a video; the browser sends it in pieces."],
  ["Ground points", "They mark 4 points on the road; the server maps pixels to metres and shows the error."],
  ["Start the audit", "The server creates a job, and the queue starts it as its own process."],
  ["The audit runs", "Perception, conflict scan, margin search and what-if sweep; then the video is deleted."],
  ["Progress and result", "Meanwhile the page asks for progress; when the job ends, the new site appears."],
];
const BOARD = P(__dirname, "img", "project_board.png");
const BOARD_URL = "github.com/users/bukhari-hamzamukhtar/projects/3";
const SEQ_HEAD = [P(__dirname, "img", "seq_head.png"), 205];
walkthrough("Sequence Diagram: Adding Footage", DIAG("seq_audit"), 1950, 2556, SEQ_POINTS, [
  { region: [0, 0, 1950, 700], point: 0, header: SEQ_HEAD, notes: "This follows one footage from start to finish. "
    + "Time runs from top to bottom, and each column is one part of the system. Steps 1 to 6: the video is uploaded "
    + "in pieces, so a slow connection does not lose the file." },
  { region: [0, 680, 1950, 1030], point: 1, header: SEQ_HEAD, notes: "Steps 7 to 11: the engineer marks four "
    + "ground points. The server fits the mapping from pixels to metres, saves it, and shows the position error." },
  { region: [0, 1030, 1950, 1462], point: 2, header: SEQ_HEAD, notes: "Steps 12 to 18: starting the audit creates "
    + "a job. The queue saves it and starts the job runner as a separate process, so the page stays responsive." },
  { region: [0, 1462, 1950, 2015], point: 3, header: SEQ_HEAD, notes: "Steps 19 to 25, the 'par' box: the audit "
    + "pipeline runs perception, the conflict scan, the margin search and the what-if sweep, writes the results, "
    + "and deletes the video unless the user asked to keep it." },
  { region: [0, 2015, 1950, 2556], point: 4, header: SEQ_HEAD, notes: "Steps 26 to 30: at the same time the page "
    + "asks for progress every few seconds. When the job ends, the new site appears in the list." },
  { region: null, notes: "The whole sequence again. Two more sequence diagrams, asking a what-if and the hand "
    + "review, are in SRS Appendix B." },
]);

// ------------------------------------------------------------------ Deployment diagram
const DEP_POINTS = [
  ["One computer", "The browser, the Python server and the audit jobs all run on the user's computer."],
  ["Language model", "Optional, reached over HTTPS. Only the question is sent."],
  ["Free GPU", "The detector can run on a free Colab GPU; only the boxes come back."],
  ["Team copy", "A shared copy on a small AWS server, behind HTTPS and a password."],
];
walkthrough("Deployment Diagram", DIAG("deployment"), 1950, 1965, DEP_POINTS, [
  { region: [0, 0, 1205, 1370], point: 0, zoom: 2.2, notes: "Where the software runs. Everything fits on one "
    + "ordinary laptop: the browser talks to the Python server on the same machine, so no network is needed. The "
    + "audit jobs run beside it, and all files stay on the local disk." },
  { region: [1180, 420, 1950, 730], point: 1, zoom: 2.2, notes: "The language model is optional, shown dashed. "
    + "Only the plain-English question goes over HTTPS, never the video." },
  { region: [1180, 1080, 1950, 1385], point: 2, zoom: 2.2, notes: "The slow step, detection, can be sent to a "
    + "free Colab GPU, with Kaggle as a fallback. The video goes out and only boxes come back." },
  { region: [1180, 1460, 1950, 1960], point: 3, zoom: 2.2, notes: "For the team there is one shared copy on a "
    + "small AWS server, with HTTPS and a shared password, backed up to a private dataset." },
  { region: null, notes: "The whole picture again. Everything uses free tools, which is a business rule." },
]);

// ------------------------------------------------------------------ 8. AI/ML models
{
  const s = pres.addSlide();
  frame(s, "Proposed AI/ML Models");
  const N = { text: "Neural", options: { bold: true, color: C.blueLine } };
  const Y = { text: "Symbolic", options: { bold: true, color: C.tealLine } };
  const rows = [
    ["SAM3", N, "Main detector; 15 kinds of road user, rickshaws included", "Found 77% of vehicles on new Pakistani video"],
    ["YOLO11n + UVH-26", N, "Fast laptop detector; UVH-26 adds South Asian vehicles", "Found 60%; needs no GPU"],
    ["ByteTrack", { text: "Algorithm", options: { bold: true, color: C.muted } }, "Links each road user's boxes into one track", "Tracked 257 road users on two Pakistani clips"],
    ["Homography", Y, "Pixels to metres from 4+ ground points", "0.19 to 0.23 m error on Pakistani clips"],
    ["Kalman + RTS smoother", Y, "Smooth position, speed and heading", "Speed error 0.45 m/s (was 3.12)"],
    ["Intelligent Driver Model", Y, "How a follower reacts in the world model", "Standard model; constants fitted from data"],
    ["Kinematic bicycle model", Y, "Turning limits for headings and steering", "Standard model; a limit for each road-user type"],
    ["gpt-oss-120b (optional)", N, "Plain-English what-if to a formal change", "Optional; a rule-based reader works offline"],
  ];
  s.addTable(cellRows(["Model", "Kind", "Job in the system", "What our tests showed"], rows, { firstBold: true, fs: 16, hfs: 18 }),
    { x: 0.6, y: 1.3, w: 12.13, colW: [2.7, 1.2, 4.1, 4.13], border: tableBorder, margin: [2, 8, 2, 8],
      rowH: [0.48, 0.6, 0.6, 0.6, 0.6, 0.6, 0.6, 0.6, 0.6] });
  s.addText("Each part was tested on its own before we chose it. The physics decides every answer.", { x: 0.6, y: 6.92,
    w: 11.0, h: 0.35, fontFace: BF, fontSize: 17, italic: true, color: C.muted, margin: 0 });
  s.addNotes("About 1 minute (10 marks, shared with the screens). While the UI was being prototyped, we tested "
    + "each component on its own to pick the best one. Detectors: we started with YOLO, then tried SAM3 on the same "
    + "hand-labelled Pakistani frames, and SAM3 found the most (77% against 60%), so it is the main detector, with "
    + "YOLO kept as the fast laptop option. ByteTrack and the homography were tested on two Pakistani CCTV clips, and "
    + "the Kalman smoother cut the speed error from 3.12 to 0.45 m/s. The car-following and bicycle models are "
    + "standard models from the literature. The language model is optional and only reads the question; the "
    + "physics gives the answer. Details are in SRS Table 1.");
}

// ------------------------------------------------------------------ 9. UI 1: near-miss page
{
  const s = pres.addSlide();
  frame(s, "UI: The Near-Miss Page");
  const x0 = 0.6, y0 = 1.4, w = 8.0, h = w * 1125 / 1800;
  s.addImage({ path: SHOT("ui_event"), x: x0, y: y0, w, h });
  s.addShape(pres.shapes.RECTANGLE, { x: x0, y: y0, w, h, fill: { type: "none" }, line: { color: C.pinkLine, width: 1 } });
  const pts = [[150, 330], [960, 600], [1745, 300], [1745, 585]];
  pts.forEach(([px, py], i) => numDot(s, x0 + w * px / 1800 - 0.23, y0 + h * py / 1125 - 0.23, i + 1, 0.5, 20));
  const notes = [
    ["What happened", "The recorded encounter, replayed from the tracks"],
    ["The smallest change that collides", "Here: the motorcycle braking 0.07 s later"],
    ["The numbers", "Closest gap, TTC, PET and speeds, each with its unit"],
    ["Your verdict", "Real, tracking error or unsure, by keys 1, 2, 3"],
  ];
  notes.forEach(([hd, b], i) => {
    const y = 1.4 + i * 1.3;
    numDot(s, 8.95, y + 0.05, i + 1, 0.46, 18);
    s.addText([{ text: hd, options: { fontFace: HF, fontSize: 19, bold: true, color: C.maroon, breakLine: true } },
      { text: b, options: { fontFace: BF, fontSize: 17, color: C.ink } }],
      { x: 9.55, y, w: 3.2, h: 1.15, valign: "top", margin: 0 });
  });
  s.addText("Prototype screen, shown on FLUID data (Xuancheng, China)", { x: x0, y: y0 + h + 0.08, w, h: 0.35,
    fontFace: BF, fontSize: 15, italic: true, color: C.muted, margin: 0 });
  s.addNotes("About 1 minute. We prototyped every page in parallel with testing the components, so the design "
    + "could be tried on real data early. This is the screen where the idea becomes visible. Left: what happened. Right: the "
    + "same moment with the smallest change that collides, here the motorcycle braking 0.07 s later. The panel "
    + "shows the numbers with units, and a reviewer gives a verdict with one key. Faces and plates never appear: "
    + "road users are drawn from their tracks.");
}

// ------------------------------------------------------------------ 10. UI 2: other screens
{
  const s = pres.addSlide();
  frame(s, "UI: The Other Main Screens (Prototypes)");
  const shots = [["ui_add", "Add footage", "a four-step wizard"], ["ui_overview", "Overview", "sites ranked by risk"],
    ["ui_site", "Site page", "risk map on the aerial photo"], ["ui_live", "Control room", "CCTV replayed with alerts"],
    ["ui_whatif", "Scene what-if", "two worlds side by side"], ["ui_review", "Hand review", "keyboard verdicts"]];
  const w = 3.84, h = w * 1125 / 1800;
  shots.forEach(([f, t, d], i) => {
    const c = i % 3, r = Math.floor(i / 3);
    const x = 0.6 + c * 4.14, y = 1.35 + r * 2.92;
    s.addImage({ path: SHOT(f), x, y, w, h });
    s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { type: "none" }, line: { color: C.pinkLine, width: 1 } });
    s.addText([{ text: t + ": ", options: { bold: true, color: C.maroon } }, { text: d, options: { color: C.ink } }],
      { x, y: y + h + 0.04, w: w + 0.2, h: 0.42, fontFace: BF, fontSize: 17, margin: 0, valign: "top" });
  });
  s.addNotes("About 45 seconds. Six more screens from our prototype. Name each in one breath: add footage with "
    + "a wizard (a traffic engineer needs no command line), the ranked overview, the site risk map, the control "
    + "room replaying CCTV with alerts, the scene what-if, and the hand review. These prototypes are why the UI "
    + "is already in the SRS: whenever a screen showed a requirement was wrong, we fixed the requirement.");
}

// ------------------------------------------------------------------ 11. Functional requirements
{
  const s = pres.addSlide();
  frame(s, "Requirement Specification: 12 Features",
    { sub: "The 12 features break down into 81 smaller requirements, each one testable." });
  const f = [["Data intake, one track format", "High", 7], ["Perception for camera footage", "High", 11],
    ["Kinematic state, quality gates", "High", 5], ["Conflict scan, TTC and PET", "High", 5],
    ["Risk margin search", "High", 8], ["What-if sweep: where, when", "High", 5],
    ["World model, scene what-if", "Medium", 8], ["Plain-English what-if", "Medium", 5],
    ["Reports, replay, action sheet", "High", 6], ["Web application", "High", 11],
    ["Hand review", "Medium", 5], ["Evaluation, possible crashes", "Medium", 5]];
  if (f.reduce((a, r) => a + r[2], 0) !== 81) throw new Error("feature counts must sum to 81");
  f.forEach(([n, p, r], i) => {
    const c = i % 4, row = Math.floor(i / 4);
    const x = 0.6 + c * 3.08, y = 1.85 + row * 1.75;
    const core = i === 4;
    card(s, x, y, 2.9, 1.55, core ? C.cream : C.pink, core ? C.creamLine : C.pinkLine);
    s.addText(n, { x: x + 0.15, y: y + 0.1, w: 2.65, h: 0.85, fontFace: HF, fontSize: 19, bold: true, color: C.maroon,
      valign: "middle", margin: 0 });
    s.addText([{ text: p, options: { bold: true, color: p === "High" ? C.gold : C.muted } },
      { text: "  ·  " + r + " requirements", options: { color: C.ink } }],
      { x: x + 0.15, y: y + 1.02, w: 2.65, h: 0.4, fontFace: BF, fontSize: 17, valign: "middle", margin: 0 });
  });
  s.addNotes("About 1 minute (10 marks). The product is specified as 12 features. Each feature is broken into "
    + "smaller requirements written as 'the system shall', 81 in total; the line under each card says how many "
    + "that feature has. High or Medium is the feature's priority. The core feature is the risk margin search, "
    + "number 5 (highlighted): it calls an encounter a near miss when a timing change of about half a second or "
    + "less would have made the two road users touch. (If anyone recalls the 7 on the gathering slide: those were the seven ways we gathered requirements, "
    + "not requirements.) Each feature also has stimulus and response sequences in SRS Section 4.");
}

// ------------------------------------------------------------------ 12. Non-functional
{
  const s = pres.addSlide();
  frame(s, "Non-Functional Requirements");
  const cards = [
    ["Performance", ["The margin search takes at most 0.5 s per encounter", "A one-minute video becomes a new site within 10 minutes"]],
    ["Safety", ["A near miss is shown as how close it came; no crash-count estimates", "Results are never for enforcement or blame"]],
    ["Security", ["No face or number plate in any output: road users drawn from tracks", "Uploaded video deleted after tracking; server local by default"]],
    ["Quality", ["Hand-solved test cases must give the expected answer", "End-to-end checks of every page pass before each release"]],
    ["Business rules", ["Only footage recorded with permission or under an open licence", "Free tools and services only"]],
  ];
  cards.forEach(([h, items], i) => {
    const c = i % 3, r = Math.floor(i / 3);
    const x = 0.6 + c * 4.14, y = 1.35 + r * 2.78, w = 3.85, hh = 2.6;
    card(s, x, y, w, hh);
    s.addText(h, { x: x + 0.2, y: y + 0.1, w: w - 0.4, h: 0.5, fontFace: HF, fontSize: 21, bold: true, color: C.maroon,
      valign: "middle", margin: 0 });
    s.addText(items.map((t, k) => ({ text: t, options: { bullet: { indent: 16 }, breakLine: k < items.length - 1,
      paraSpaceAfter: 6 } })), { x: x + 0.2, y: y + 0.68, w: w - 0.35, h: hh - 0.8, fontFace: BF, fontSize: 17,
      color: C.ink, valign: "top", margin: 0 });
  });
  const x = 0.6 + 2 * 4.14, y = 1.35 + 2.78;
  card(s, x, y, 3.85, 2.6, C.cream, C.creamLine);
  s.addText([{ text: "Why these numbers?", options: { fontFace: HF, fontSize: 21, bold: true, color: C.maroon, breakLine: true } },
    { text: "A laptop and a free GPU are all the product may count on. In our tests SAM3 took about 1.8 s a frame, "
      + "so detection is the slow step and the targets leave room for it.", options: { fontFace: BF, fontSize: 17, color: C.ink } }],
    { x: x + 0.2, y: y + 0.1, w: 3.45, h: 2.4, valign: "top", margin: 0 });
  s.addNotes("About 45 seconds. Two examples per category; the full lists are SRS Section 5 (PR, SR, SE, QA, BR). "
    + "The performance targets come from our component tests: detection is the slowest step, so the rest must "
    + "fit on one laptop. Safety: a near miss is a "
    + "closeness measure, and results are never for blame. Security: no faces or plates ever reach an output.");
}

// ------------------------------------------------------------------ 13. Mapping
{
  const s = pres.addSlide();
  frame(s, "Requirement-to-Design Mapping",
    { sub: "Each feature traces to a scope objective, a part of the design, and a test." });
  const rows = [
    ["1  Data intake", "BO-1", "Dataset converters", "Converter checks"],
    ["2  Perception", "BO-1, BO-7", "Perception module, Add footage page", "Position error on Pakistani clips"],
    ["3  Kinematic state", "BO-2", "Kinematics module, quality gates", "Kinematics unit tests"],
    ["4  Conflict scan", "BO-6", "Conflict scanner (TTC, PET)", "Compared with FLUID and inD labels"],
    ["5  Margin search", "BO-3, BO-4", "Margin search", "Hand-solved test cases"],
    ["6, 7  What-ifs", "BO-3, BO-5", "What-if sweep, world model", "World model validation"],
    ["8 to 10  Product", "BO-5", "Plain-English reader, reports, web app", "End-to-end page checks"],
    ["11, 12  Checks", "BO-6", "Review page, test suite", "Hand review of sampled cases"],
  ];
  s.addTable(cellRows(["Feature", "Objective", "Design component", "Verified by"], rows, { firstBold: true, fs: 18 }),
    { x: 0.6, y: 1.8, w: 12.13, colW: [2.55, 1.6, 4.2, 3.78], border: tableBorder, margin: [3, 9, 3, 9],
      rowH: [0.5, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58] });
  s.addNotes("About 45 seconds (5 marks). How to read a row: feature, then the scope objective it serves, then the "
    + "part of the design that meets it, then the test that shows it is met. Example: feature 5, the margin "
    + "search, serves objectives 3 and 4, is built in the margin search component, and is verified by test cases "
    + "whose answers we worked out by hand. "
    + "The objectives (BO) are the business objectives from our approved scope document: "
    + "BO-1 turn video into tracks in metres; BO-2 a clean kinematic state for every road user; BO-3 the "
    + "counterfactual world that replays a recording with a change; BO-4 the margin search, our core contribution; "
    + "BO-5 the interface: report, replay and plain-English what-if; BO-6 evaluation against known answers and "
    + "labelled conflicts; BO-7 Pakistani footage. (BO-8, the research paper, is outside the SRS.) "
    + "'Verified by' means the check that proves the requirement is met. The full table, including the "
    + "non-functional requirements, is SRS Table 6.");
}

// ------------------------------------------------------------------ 14. Task breakdown
{
  const s = pres.addSlide();
  frame(s, "Task Breakdown and Allocation");
  // every module has two to four people, and everyone works on several modules at once
  const people = ["Hamza", "Hashir", "Moosa", "Saim"];
  const L = 2, CO = 1, SU = 0.5, _ = 0;
  const mods = [
    ["Perception", "detector, tracker, ground mapping", [SU, L, _, CO]],
    ["Data and tracks", "datasets, smoothing, kinematic state", [SU, _, CO, L]],
    ["Risk margin search", "changes to try, counterfactuals", [L, CO, _, SU]],
    ["World model and what-if", "everyone reacts, scene what-ifs", [L, SU, CO, _]],
    ["Web app and reports", "pages, replay, plain-English questions", [SU, CO, L, _]],
    ["Evaluation", "tests, TTC and PET, hand review", [CO, SU, SU, L]],
  ];
  const x0 = 0.6, mw = 3.05, cw = 0.92, y0 = 1.4, hh = 0.5, rh = 0.66;
  people.forEach((n, j) => s.addText(n, { x: x0 + mw + j * cw, y: y0, w: cw, h: hh, fontFace: HF, fontSize: 16,
    bold: true, color: j === 0 ? C.maroon : C.ink, align: "center", valign: "middle", margin: 0 }));
  s.addShape(pres.shapes.RECTANGLE, { x: x0 + mw, y: y0 + hh, w: cw, h: rh * mods.length,
    fill: { color: C.cream }, line: { type: "none" } });
  mods.forEach(([m, sub, who], i) => {
    const y = y0 + hh + i * rh;
    s.addShape(pres.shapes.LINE, { x: x0, y, w: mw + 4 * cw, h: 0, line: { color: C.pinkLine, width: 1 } });
    s.addText([{ text: m, options: { fontFace: HF, fontSize: 16, bold: true, color: C.maroon, breakLine: true } },
      { text: sub, options: { fontFace: BF, fontSize: 12, color: C.muted } }],
      { x: x0, y: y + 0.02, w: mw - 0.1, h: rh - 0.04, valign: "middle", margin: 0 });
    who.forEach((v, j) => {
      if (!v) return;
      const d = v === L ? 0.34 : v === CO ? 0.28 : 0.22, cx = x0 + mw + j * cw + cw / 2, cy = y + rh / 2;
      s.addShape(pres.shapes.OVAL, { x: cx - d / 2, y: cy - d / 2, w: d, h: d,
        fill: v === SU ? { color: C.white } : { color: v === L ? C.maroon : C.gold },
        line: { color: v === SU ? C.gold : (v === L ? C.maroon : C.gold), width: 1.5 } });
    });
  });
  s.addShape(pres.shapes.LINE, { x: x0, y: y0 + hh + mods.length * rh, w: mw + 4 * cw, h: 0,
    line: { color: C.pinkLine, width: 1 } });
  const ly = y0 + hh + mods.length * rh + 0.2;
  [[L, "Leads"], [CO, "Works on it"], [SU, "Supports and reviews"]].forEach(([v, t], k) => {
    const d = 0.22, x = x0 + k * 2.25;
    s.addShape(pres.shapes.OVAL, { x, y: ly + 0.05, w: d, h: d,
      fill: v === SU ? { color: C.white } : { color: v === L ? C.maroon : C.gold },
      line: { color: v === L ? C.maroon : C.gold, width: 1.5 } });
    s.addText(t, { x: x + 0.3, y: ly, w: 1.9, h: 0.32, fontFace: BF, fontSize: 14, color: C.ink, valign: "middle", margin: 0 });
  });
  s.addText("Two to four people on every module, so all four of us work in parallel.",
    { x: x0, y: ly + 0.45, w: mw + 4 * cw, h: 0.5, fontFace: BF, fontSize: 15, italic: true, color: C.ink, margin: 0 });
  const bh = 5.18 * 765 / 1010;
  s.addText("Our project board on GitHub Projects", { x: 7.55, y: 1.4, w: 5.18, h: 0.4, fontFace: BF, fontSize: 17,
    bold: true, color: C.ink, margin: 0 });
  s.addImage({ path: BOARD, x: 7.55, y: 1.9, w: 5.18, h: bh, objectName: "!!diagram" });
  s.addShape(pres.shapes.RECTANGLE, { x: 7.55, y: 1.9, w: 5.18, h: bh, fill: { type: "none" },
    line: { color: C.greyLine, width: 1 } });
  s.addText([{ text: "28 tasks: 11 done, 8 in progress, 9 to do.", options: { breakLine: true } },
    { text: BOARD_URL, options: { hyperlink: { url: "https://" + BOARD_URL }, color: C.maroon, fontSize: 13 } }],
    { x: 7.55, y: 1.9 + bh + 0.12, w: 5.18, h: 0.75, fontFace: BF, fontSize: 15, color: C.ink, margin: 0, valign: "top" });
  s.addNotes("About 45 seconds (5 marks). We did not give each person one module. Every module has two to four "
    + "people: one leads, one or two work on it, and the rest review. This way nobody waits for someone else's part, "
    + "and everyone understands the whole system. For example, Hashir leads perception with Saim, while Hamza "
    + "supports it and at the same time leads the risk margin search and the world model. Hamza is on every module "
    + "because those two parts connect to all the others: the margin search reads the tracks from perception, and "
    + "the web app and the evaluation read its results. Full names: Syed Hamza Mukhtar Bukhari, Muhammad Hashir "
    + "Awaiz, Muhammad Moosa, Muhammad Saim. Then point at the board: this is our GitHub project board, with every task, its owner, its module "
    + "and its status. The done column is what this presentation shows: the data, the tested parts, the SRS and "
    + "design, and the prototype.");
}

const BOARD_POINTS = [
  ["Done (11)", "Everything this presentation shows: the data, the tested parts, the SRS and design, and the prototype."],
  ["In progress (8)", "Margin search, world model, contact test, smoothing, the full pipeline and the first pages."],
  ["To do (9)", "What-if sweep, the remaining pages, TTC and PET baselines, hand review, Presentation III."],
];
walkthrough("Task Breakdown and Allocation", BOARD, 1010, 765, BOARD_POINTS, [
  { region: [676, 190, 1010, 765], point: 0, notes: "This is our real project board on GitHub. Done has 11 tasks, "
    + "and they are exactly what this presentation shows: the datasets and our own clips, the detector and tracker "
    + "tests, the ground mapping, the SRS, the UML diagrams and the prototype. Each card shows its owner and module." },
  { region: [343, 190, 677, 765], point: 1, notes: "In progress: eight tasks, spread over all four of us. Hamza "
    + "has the margin search and the world model, Hashir the contact test and the full pipeline, Saim the "
    + "smoothing and the test suite, Moosa the plain-English reader and the first pages." },
  { region: [10, 190, 344, 765], point: 2, notes: "To do: nine tasks for the next phase, including the what-if "
    + "sweep, the remaining pages, the TTC and PET baselines and the hand review that all four of us do." },
  { region: null, notes: "The board is public, and the link is on the previous slide and in the references." },
], true);

// ------------------------------------------------------------------ 15. Conclusion
{
  const s = pres.addSlide();
  darkBackground(s);
  s.addImage({ path: LOGO, x: 12.2, y: 0.3, w: 0.78, h: 0.78 });
  s.addText("Conclusion", { x: 0.6, y: 0.45, w: 9, h: 0.75, fontFace: HF, fontSize: 34, bold: true, color: C.white, margin: 0 });
  s.addText("A neurosymbolic auditor for Pakistan's Safe City cameras: it turns existing footage into a ranked "
    + "list of near misses, each with the smallest change that would have made it a crash.", {
    shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 0.6, y: 1.45, w: 12.13, h: 1.25,
    fill: { color: "6A1A26" }, line: { color: "8A3A46", width: 1 }, fontFace: HF, fontSize: 22, bold: true,
    color: C.white, valign: "middle", margin: 14 });
  const pts = [
    ["Data collected", "60 h of real traffic video from 28 sites in 6 countries, plus Pakistani CCTV"],
    ["Components tested", "Detectors, tracker and ground mapping tested one by one; SAM3 chosen"],
    ["Specified and designed", "12 features broken into 81 requirements, full UML, a prototype of every page"],
  ];
  pts.forEach(([h, b], i) => {
    const y = 3.15 + i * 0.95;
    numDot(s, 0.65, y + 0.08, i + 1, 0.46, 18);
    s.addText([{ text: h + ":  ", options: { bold: true, color: C.goldLight } }, { text: b, options: { color: C.white } }],
      { x: 1.3, y, w: 11.4, h: 0.62, fontFace: BF, fontSize: 21, valign: "middle", margin: 0 });
  });
  s.addText(`${++mainNo}/${MAIN_TOTAL}`, { x: 11.9, y: 7.08, w: 1.0, h: 0.3, fontFace: BF, fontSize: 14, color: "E8D5D8",
    align: "right", margin: 0 });
  s.addNotes("About 45 seconds. Read the band once, then the three lines: the data is collected, each component "
    + "has been tested on its own, and the product is specified and designed, with a prototype of every page. "
    + "Next we show three more design diagrams and the two points the panel raised at Presentation I.");
}

// ------------------------------------------------------------------ After the conclusion: three more diagrams
diagramMain("Component Diagram", "components", 1950, 2370, [
  ["Balls and sockets", "A component offers an interface (ball); the one that needs it plugs in (socket)."],
  ["The chain", "Pages use the REST API; the API uses the job manager and the engine adapter."],
  ["The audit pipeline", "Runs perception, the conflict scan, the margin search and the what-if sweep in order."],
  ["Outside", "The GPU detector and the language model sit outside the system."],
], "About 30 seconds. The software components and the interfaces between them. Each ball is an interface a "
  + "component offers, and the socket is the component that uses it. The job manager starts the audit pipeline as "
  + "its own process, and the results builder turns what the pipeline writes into the files the pages read.");

diagramMain("Process: Auditing New Footage", "act_audit", 1950, 2283, [
  ["Three lanes", "The user, the web app, and the audit job."],
  ["The user", "Uploads a video or a track file and marks ground points."],
  ["The audit job", "Finds road users, scans for close encounters, and searches for the smallest change that collides."],
  ["The result", "The page shows the new site's risk map and action sheet."],
], "About 30 seconds. The activity diagram of an audit, as a process. Each lane is who does the step. A diamond "
  + "is a decision, the thick bar starts steps that run side by side. The margin search step is drawn out in full "
  + "in a second activity diagram in the SRS.");

diagramMain("Data Model (ER Diagram)", "er", 1950, 1580, [
  ["Sites", "A site has recordings; a camera calibration serves the recordings filmed through it."],
  ["Encounters", "Each encounter joins two road users and has at most one margin result."],
  ["Results", "A margin result has many what-if results and at most one review verdict."],
  ["Storage", "Everything is kept as files; there is no database server."],
], "About 30 seconds. The data the product keeps, as an entity-relationship diagram with crow's-foot ends. PK "
  + "is a primary key, FK a foreign key. Every entity is stored as a file, as SRS Section 6.1 describes.");

// ------------------------------------------------------------------ 3. Review 1: scope
{
  const s = pres.addSlide();
  frame(s, "Panel Review 1: Is the Scope Justified?",
    { sub: "Comment at Presentation I: the scope was not well justified. Each boundary, and the reason for it:" });
  const rows = [
    ["Audit recorded footage offline", "Safety planning works from weeks of footage, and Safe City cameras already record it. Live alerts need edge hardware and a budget we do not have"],
    ["Measure near misses, before any crash", "Pakistan officially counted about 5,600 road deaths in 2021; the WHO estimate is 28,000. Near misses happen hundreds of times an hour"],
    ["Use pretrained detectors", "We fine-tuned our own: 98% found on videos it trained on, 56% on new ones. SAM3 found 77% on new Pakistani videos"],
    ["Prove it on open data, then Pakistani clips", "Open datasets have metric tracks and conflicts labelled by others, so our numbers can be checked. Agreed with our supervisor after Presentation I"],
    ["A web app for non-programmers", "The main user is a traffic engineer or Safe City operator who will not use a command line"],
  ];
  s.addTable(cellRows(["Scope decision", "Why we drew the line there"], rows, { firstBold: true, fs: 18 }),
    { x: 0.6, y: 1.8, w: 12.13, colW: [3.6, 8.53], border: tableBorder, margin: [5, 9, 5, 9],
      rowH: [0.5, 0.82, 0.82, 0.82, 0.82, 0.62] });
  band(s, 6.4, "Every boundary is in the SRS (Sections 1.4 and 2.5) with the measurement behind it.", 0.6, 20);
  s.addNotes("About 1 minute 15 seconds. This answers the first panel comment. Do not read the table; take the "
    + "left column one line at a time and give the reason in your own words. Stress that the detector decision is "
    + "measured: our own fine-tuned model collapsed to 56% on videos it had not seen, SAM3 held 77%. Real-time "
    + "alerting and training a large detector are out of scope because of budget and hardware, and that is "
    + "written in the scope document v3.0.");
}

// ------------------------------------------------------------------ 4. Review 2: Pakistani data
{
  const s = pres.addSlide();
  frame(s, "Panel Review 2: Pakistani Data", { sub: "Comment at Presentation I: use a Pakistani dataset. What we did:" });
  const imgW = 6.1, imgH = imgW * 360 / 626;
  s.addImage({ path: P(ROOT, "results", "webapp", "bg", "OWN_PKWAH.jpg"), x: 0.6, y: 1.8, w: imgW, h: imgH });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: 1.8, w: imgW, h: imgH, fill: { type: "none" },
    line: { color: C.pinkLine, width: 1 } });
  s.addText("Wah Cantt junction camera from the QUEST road set. It was filmed off a control-room screen, "
    + "so we steadied every frame to within 0.8 pixels.", { x: 0.6, y: 1.85 + imgH, w: imgW, h: 0.95,
    fontFace: BF, fontSize: 17, italic: true, color: C.muted, margin: 0, valign: "top" });
  const stats = [
    ["807", "vehicles hand-labelled on 176 frames from 64 Pakistani videos"],
    ["77%", "found by SAM3 on Pakistani videos it was not tuned on (our fine-tuned YOLO: 56%)"],
    ["257", "road users tracked by ByteTrack in two Pakistani CCTV clips (Lahore, Wah Cantt)"],
    ["0.2 m", "ground position error on those clips, with road markings used as the ruler"],
  ];
  stats.forEach(([n, l], i) => {
    const y = 1.8 + i * 1.12;
    card(s, 7.0, y, 5.73, 1.0);
    s.addText(n, { x: 7.1, y, w: 1.45, h: 1.0, fontFace: HF, fontSize: 34, bold: true, color: C.maroon,
      align: "center", valign: "middle", margin: 0 });
    s.addText(l, { x: 8.6, y, w: 4.0, h: 1.0, fontFace: BF, fontSize: 18, color: C.ink, valign: "middle", margin: 0 });
  });
  band(s, 6.4, "Also collected, for lane-less South Asian traffic: 35 h of Dhaka CCTV and 5.7 h of Delhi roads.", 0.6, 20);
  s.addNotes("About 1 minute 15 seconds. We took the panel's advice and collected public Pakistani CCTV. We "
    + "hand-labelled 807 vehicles from 64 Pakistani videos and used them to test the detectors: SAM3 found 77% on "
    + "videos it never saw, against 56% for a YOLO we fine-tuned ourselves. On two clips, Lahore and Wah Cantt, we "
    + "tested tracking and ground mapping, with standard road markings as the ruler: about 0.2 m of error. The Wah "
    + "clip was filmed off a screen, so we steadied every frame first. For traffic like ours at a larger scale we "
    + "also collected 35 hours of Dhaka CCTV and 5.7 hours of Delhi roads.");
}

// ------------------------------------------------------------------ Thank you
{
  const s = pres.addSlide();
  darkBackground(s);
  s.addImage({ path: LOGO, x: 6.07, y: 1.2, w: 1.2, h: 1.2 });
  s.addText("Thank you", { x: 0.8, y: 2.7, w: 11.73, h: 1.2, fontFace: HF, fontSize: 54, bold: true,
    color: C.white, align: "center", valign: "middle", margin: 0 });
  s.addText("Questions are welcome", { x: 0.8, y: 3.95, w: 11.73, h: 0.6, fontFace: HF, fontSize: 28,
    color: C.goldLight, align: "center", valign: "middle", margin: 0 });
  s.addText("PID 52  ·  Latent Risk Auditor", { x: 0.8, y: 6.55, w: 11.73, h: 0.4, fontFace: BF, fontSize: 15,
    color: "E8D5D8", align: "center", margin: 0 });
  s.addNotes("Thank the panel and take questions. Backup slides follow for Q&A only.");
}

// ------------------------------------------------------------------ Backups
function diagramSlide(title, file, iw, ih, note) {
  const s = pres.addSlide();
  frame(s, title, { backup: true });
  const maxW = 12.13, maxH = 5.75;
  let w = maxW, h = w * ih / iw;
  if (h > maxH) { h = maxH; w = h * iw / ih; }
  s.addImage({ path: file, x: 0.6 + (maxW - w) / 2, y: 1.3, w, h });
  s.addNotes(note);
}
diagramSlide("Sequence: Asking a What-If in Plain English", P(DOCS, "srs", "diagrams", "seq_ask.png"), 1950, 1947,
  "POST /api/ask carries the question; the language model (if a key is set) or the rule-based reader turns it into a formal change; the engine rebuilds the changed path and checks contact in continuous time. The reply holds both worlds and how the sentence was read.");

{
  const s = pres.addSlide();
  frame(s, "How the Margin Compares with TTC and PET", { backup: true });
  const st = [["0.92 to 0.98", "rank correlation with PET on crossings in our test data"],
    ["24 to 59%", "of pairs with TTC at most 2 s that no change up to 3 s can make touch"],
    ["about 5%", "of near misses are flagged by neither TTC nor PET; most are drivers who braked just in time"]];
  st.forEach(([n, l], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 1.45, 3.85, 3.0);
    s.addText(n, { x, y: 1.6, w: 3.85, h: 1.0, fontFace: HF, fontSize: 36, bold: true, color: C.maroon, align: "center", valign: "middle", margin: 0 });
    s.addText(l, { x: x + 0.25, y: 2.7, w: 3.35, h: 1.6, fontFace: BF, fontSize: 19, color: C.ink, align: "center", valign: "top", margin: 0 });
  });
  band(s, 4.8, "Agrees with PET where PET works, much stricter than TTC, and it adds the braking case neither can express.", 0.95, 21);
  s.addText("Against labels made by others: TTC within 0.09 s (median) of FLUID's 855 conflicts; within 0.2 s for 98% of inD's.",
    { x: 0.6, y: 5.95, w: 12.13, h: 0.6, fontFace: BF, fontSize: 18, color: C.muted, margin: 0 });
  s.addNotes("If asked whether TTC or PET already do this: TTC assumes nobody reacts, so it flags many pairs that no "
    + "realistic change can make collide. PET agrees with our margin on crossings. The braking case (one road user "
    + "braking a little later) is something neither expresses. Do not claim the margin finds large numbers of near "
    + "misses the baselines miss: together they miss about 5%.");
}
{
  const s = pres.addSlide();
  frame(s, "Detector Choice on Pakistani Video", { backup: true,
    sub: "807 hand-labelled vehicles, 64 videos; each frame scored by a model that never saw its video." });
  const rows = [["SAM3 (free Colab GPU)", "77%", "73%", "about 1.8 s a frame"],
    ["YOLO11n + UVH-26 (laptop)", "60%", "", "2.2 frames a second"],
    ["+ YOLO-World (laptop)", "65%", "", "0.8 frames a second"],
    ["YOLO11 fine-tuned on our frames", "56% (98% on its own videos)", "", "not chosen"]];
  s.addTable(cellRows(["Detector", "Vehicles found", "Named right", "Speed"], rows, { firstBold: true, fs: 19, hfs: 19 }),
    { x: 0.6, y: 1.85, w: 12.13, colW: [4.2, 3.4, 1.9, 2.63], border: tableBorder, margin: [5, 9, 5, 9],
      rowH: [0.55, 0.7, 0.7, 0.7, 0.7] });
  band(s, 5.4, "SAM3 finds 92% of vehicles larger than 80 pixels; its misses are small, dark or blurred.", 0.75, 21);
  s.addNotes("If asked why we did not train our own detector: we did. It learned the videos it was trained on and "
    + "fell to 56% on new ones, because every video is a different camera and 30 videos per half is too few. "
    + "SAM3 needs no training and held 77%.");
}
{
  const s = pres.addSlide();
  frame(s, "Assumptions and Limits", { backup: true });
  const items = [
    ["Fixed camera", "The camera neither moves nor zooms; footage shot off a screen is steadied first"],
    ["Flat ground", "One homography maps the ground in view to metres"],
    ["Road markings as a ruler", "Where nobody can measure on foot, standard lane dashes and zebra stripes give the scale"],
    ["A measure of closeness", "In a margin replay the other road user keeps its recorded motion, so the margin says how close it came"],
    ["Offline", "Recordings are audited after the fact; live alarms are out of scope"],
    ["Short public Pakistani clips", "7.6 s and 96.5 s; longer Pakistani CCTV can be added later"],
  ];
  s.addTable(cellRows(["Assumption or limit", "What it means"], items, { firstBold: true, fs: 18 }),
    { x: 0.6, y: 1.35, w: 12.13, colW: [3.6, 8.53], border: tableBorder, margin: [5, 9, 5, 9],
      rowH: [0.5, 0.72, 0.62, 0.72, 0.85, 0.62, 0.72] });
  s.addNotes("Full list: SRS Section 2.7 (A1 to A5) and the constraints in Section 2.5.");
}
{
  const s = pres.addSlide();
  frame(s, "Key References", { backup: true });
  const refs = [
    "Asian Transport Observatory. Pakistan Road Safety Profile 2025.",
    "Punjab Safe Cities Authority. About us. psca.gop.pk",
    "N. Carion et al. SAM 3: Segment Anything with Concepts. ICLR 2026.",
    "Y. Zhang et al. ByteTrack: Multi-object tracking by associating every detection box. ECCV 2022.",
    "M. Treiber, A. Hennecke, D. Helbing. Congested traffic states in empirical observations and microscopic simulations. Phys. Rev. E, 2000.",
    "Y. Chen et al. FLUID: a fine-grained lightweight urban signalized-intersection dataset of dense conflict trajectories. 2025.",
    "S. Natha et al. Comprehensive dataset for detecting road anomalies (QUEST). Zenodo, 2024.",
    "D. Gettman et al. Surrogate Safety Assessment Model and Validation. FHWA-HRT-08-051, 2008.",
    "IEEE Std 830-1998, Recommended Practice for Software Requirements Specifications.",
    "Our project board (GitHub Projects): " + BOARD_URL,
  ];
  s.addText(refs.map((r, i) => ({ text: r, options: { bullet: { type: "number" }, breakLine: i < refs.length - 1, paraSpaceAfter: 6 } })),
    { x: 0.6, y: 1.35, w: 12.13, h: 5.5, fontFace: BF, fontSize: 18, color: C.ink, valign: "top", margin: 0 });
  s.addNotes("The SRS lists all 25 references (Section 1.5).");
}

const out = process.env.DECK_OUT || P(DOCS, "PID_52_Presentation-II.pptx");
const JSZip = require("jszip");
const fs = require("fs");
const MORPH_XML = '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
  + '<mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">'
  + '<p:transition spd="slow"><p159:morph option="byObject"/></p:transition></mc:Choice>'
  + '<mc:Fallback><p:transition spd="slow"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>';
pres.write({ outputType: "nodebuffer" }).then(JSZip.loadAsync).then(async (zip) => {
  for (const n of MORPH) {
    const f = `ppt/slides/slide${n}.xml`;
    let xml = await zip.file(f).async("string");
    if (!xml.includes("</p:clrMapOvr>")) throw new Error("no clrMapOvr in " + f);
    xml = xml.replace("</p:clrMapOvr>", "</p:clrMapOvr>" + MORPH_XML);
    zip.file(f, xml);
  }
  fs.writeFileSync(out, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("wrote", out, "with Morph on slides", MORPH.join(","));
});
