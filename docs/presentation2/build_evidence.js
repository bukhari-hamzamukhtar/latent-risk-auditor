// Builds two backup slides of requirement-gathering evidence, one card per method on the
// "Requirement Gathering Methodology" slide. Every exhibit is copied from a real file:
// SRS Sections 1.4, 2.3 (Table 3) and 3 (Table 5), results/compare_fluid.txt,
// results/compare_songdo.txt and the output of src/test_margin.py.
// Run: NODE_PATH=<folder with pptxgenjs> DECK_OUT=<file> node build_evidence.js
const pptxgen = require("pptxgenjs");
const path = require("path");
const LOGO = path.join(__dirname, "..", "giki_logo_t.png");
const C = { maroon: "6E1423", ink: "2B2B2B", muted: "5F5F5F", pink: "F8F1F1", pinkLine: "D9B3B9",
  cream: "FBF6EC", creamLine: "D9B86A", gold: "B8891E", white: "FFFFFF", exLine: "C9C9C9" };
const HF = "Cambria", BF = "Calibri", MF = "Consolas";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";

function frame(s, title) {
  s.background = { color: C.white };
  s.addText("BACKUP", { x: 0.6, y: 0.22, w: 2, h: 0.32, fontFace: BF, fontSize: 14, bold: true,
    color: C.gold, charSpacing: 2, margin: 0 });
  s.addText(title, { x: 0.6, y: 0.45, w: 11.2, h: 0.75, fontFace: HF, fontSize: 32, bold: true,
    color: C.maroon, margin: 0, valign: "middle" });
  s.addImage({ path: LOGO, x: 12.2, y: 0.3, w: 0.78, h: 0.78 });
}

// one card: number, method, one line of context, a framed exhibit, and what it shaped
function card(s, x, y, w, h, n, head, line, exhibit, shaped, mono) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.05,
    fill: { color: C.pink }, line: { color: C.pinkLine, width: 1.25 } });
  s.addText(String(n), { shape: pres.shapes.OVAL, x: x + 0.15, y: y + 0.13, w: 0.42, h: 0.42,
    fill: { color: C.gold }, line: { color: C.white, width: 1.5 }, fontFace: HF, fontSize: 16, bold: true,
    color: C.white, align: "center", valign: "middle", margin: 0 });
  s.addText(head, { x: x + 0.68, y: y + 0.1, w: w - 0.85, h: 0.48, fontFace: HF, fontSize: 19, bold: true,
    color: C.maroon, valign: "middle", margin: 0 });
  if (line) s.addText(line, { x: x + 0.18, y: y + 0.62, w: w - 0.36, h: 0.36, fontFace: BF, fontSize: 14,
    color: C.ink, valign: "middle", margin: 0 });
  const ey = y + (line ? 1.02 : 0.68), eh = h - (line ? 1.02 : 0.68) - 0.62;
  s.addShape(pres.shapes.RECTANGLE, { x: x + 0.18, y: ey, w: w - 0.36, h: eh,
    fill: { color: C.white }, line: { color: C.exLine, width: 1 } });
  s.addText(exhibit, { x: x + 0.3, y: ey + 0.04, w: w - 0.6, h: eh - 0.08, fontFace: mono ? MF : BF,
    fontSize: mono ? 12 : 13, color: C.ink, valign: "middle", margin: 0, paraSpaceAfter: mono ? 0 : 1.5 });
  s.addText([{ text: "Shaped: ", options: { bold: true, color: C.gold } }, { text: shaped, options: { color: C.maroon } }],
    { x: x + 0.18, y: y + h - 0.58, w: w - 0.36, h: 0.52, fontFace: BF, fontSize: 13.5, valign: "middle", margin: 0 });
}

const X = [0.6, 6.7], Y = [1.4, 4.33], W = 6.03, H = 2.78;
const t = (text, o = {}) => ({ text, options: Object.assign({ breakLine: true }, o) });
const b = (text) => ({ text, options: { bold: true } });

// ---------------------------------------------------------------- slide 1: methods 1 to 4
{
  const s = pres.addSlide();
  frame(s, "Evidence of Requirement Gathering (1 of 2)");
  card(s, X[0], Y[0], W, H, 1, "Documents and records",
    "The figures that set our scope, from the sources we read:",
    [b("WHO: "), t("about 28,000 road deaths in Pakistan in 2021, five times the 5,600 officially reported."),
     b("Punjab Safe Cities Authority: "), t("more than 8,000 cameras in Lahore alone."),
     { text: "So the footage already exists; nobody measures near misses in it.", options: { italic: true } }],
    "the product scope (SRS 1.4); references 4 and 5", false);
  card(s, X[1], Y[0], W, H, 2, "Supervisor and panel",
    "What we were told, and what we changed because of it:",
    [b("Panel, Presentation I: "), t("“Suggestion is to use local data from Pakistan.”"),
     b("Supervisors (Dr. Khurram Jadoon, Engr. Ahsan Shah): "), t("treat a scene as a set of small "
       + "event-level problems."),
     { text: "Panel message and our answers: the Panel Review slides.", options: { italic: true } }],
    "Pakistani CCTV clips (SRS 2.1, BO-7); one encounter at a time (Feature 4.5)", false);
  card(s, X[0], Y[1], W, H, 3, "Existing tools",
    "We rebuilt TTC and checked it on FLUID's 855 hand-labelled conflicts:",
    "TTC at their frame, 786 pairs\n"
    + "  within 0.5 s   93.3%   median gap 0.088 s\n"
    + "  same conflict type   754 of 788 (95.7%)\n"
    + "source: results/compare_fluid.txt",
    "TTC and PET as baselines (Feature 4.4); what they miss became the risk margin (REQ-5.1 to 5.6)", true);
  card(s, X[1], Y[1], W, H, 4, "Real data, tested first",
    "Before trusting a dataset we measured it. Songdo's clock freezes:",
    "2022-10-04_H_PM3  clock stops at 1001.5 s\n"
    + "  59 vehicles share one timestamp\n"
    + "  245 of its 258 labels (95%) sit on it\n"
    + "set aside: 782 of 1189 labels (65.8%)\n"
    + "source: results/compare_songdo.txt",
    "data-quality checks REQ-1.4, 1.5, 3.1, 3.4 and 7.1", true);
  s.addNotes("Backup, for when the panel asks to see evidence for the gathering slide. Same numbers as the "
    + "gathering slide. 1: the WHO and Safe City figures in SRS Section 1.4 are why we audit existing footage. "
    + "2: the panel's own message asked for Pakistani data, and our supervisors told us to work one encounter at a "
    + "time; both are in the SRS. 3: we rebuilt TTC and it matches FLUID's labels within half a second on 93 percent "
    + "of 786 pairs, so our baselines are sound, and what they cannot show became the risk margin. 4: the clearest "
    + "case of testing data first: in two Songdo sessions the clock stops, so most of that dataset's labels cannot "
    + "be placed in time. We set them aside, and that became our data-quality requirements.");
}

// ---------------------------------------------------------------- slide 2: methods 5 to 7
{
  const s = pres.addSlide();
  frame(s, "Evidence of Requirement Gathering (2 of 2)");
  const users = [
    ["Traffic engineer or Safe City operator", "footage, audits, risk maps, reports"],
    ["Road safety researcher", "what-if lab, compare sites, CSV export"],
    ["Insurer or accident investigator", "find an encounter, incident report"],
    ["Plant safety officer", "own camera footage, site page"],
    ["Team reviewer", "hand review of near misses"],
    ["Administrator", "install, batch audits, team server"],
  ];
  const ex = [];
  users.forEach(([u, f], i) => {
    ex.push({ text: u + ": ", options: { bold: true } });
    ex.push({ text: f, options: { breakLine: i < users.length - 1 } });
  });
  card(s, X[0], Y[0], W, H, 5, "Users and their tasks",
    null, ex,
    "SRS Table 3; Features 4.9 and 4.10; no programming (QA-6)", false);
  card(s, X[1], Y[0], W, H, 6, "A prototype of every page",
    null,
    [{ text: "A prototype showed a requirement was wrong, so we changed it:", options: { italic: true, breakLine: true } },
     t("Riders boxed as pedestrians on Pakistani clips → rider rule"),
     t("Speed changes tripled the near misses → left out of the count"),
     t("Braking alone failed in lane-less traffic → steering added"),
     { text: "49 end-to-end browser checks run on every page before a release.", options: { italic: true } }],
    "REQ-2.5, REQ-5.5, REQ-7.4 and QA-8", false);
  card(s, X[0], Y[1], W, H, 7, "Hand-solved examples",
    "Worked out by hand before coding; the code must agree:",
    "crossing  A 0.4 s later     got 0.4000  want 0.4000  ok\n"
    + "          A slower, km/h    got 5.3341  want 5.3300  ok\n"
    + "rear end  A brakes later    got 0.1991  want 0.2000  ok\n"
    + "          A faster, km/h    got 3.5930  want 3.6000  ok\n"
    + "ALL CHECKS PASSED       (src/test_margin.py)",
    "REQ-12.1 and QA-1: a test with a known answer for every feature", true);
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X[1], y: Y[1], w: W, h: H, rectRadius: 0.05,
    fill: { color: C.cream }, line: { color: C.creamLine, width: 1.25 } });
  s.addText([
    { text: "Where to find all of it", options: { fontFace: HF, fontSize: 21, bold: true, color: C.maroon, breakLine: true } },
    { text: "SRS Table 5 lists all seven methods, what each one gave, and the exact requirements it shaped.",
      options: { fontSize: 16, color: C.ink, breakLine: true } },
    { text: "The files named on these cards are in our project repository, and we can open any of them now.",
      options: { fontSize: 16, color: C.ink } },
  ], { x: X[1] + 0.3, y: Y[1] + 0.2, w: W - 0.6, h: H - 0.4, fontFace: BF, valign: "middle", margin: 0,
    paraSpaceAfter: 10 });
  s.addNotes("5: SRS Table 3 lists six user classes; we designed for the traffic engineer or Safe City operator "
    + "first, who has no programming background, so every task runs in a browser. 6: three requirements changed "
    + "because a prototype showed them wrong. On Pakistani clips the detector boxed motorbike riders as "
    + "pedestrians, so we added the rider rule. Counting speed changes tripled the near misses, mostly slow road "
    + "users, so we left them out. Braking alone failed in lane-less traffic, so we added steering. 7: we solved a "
    + "crossing and a rear end by hand before writing the margin search; the output on screen is the real test "
    + "run, and every value matches the hand answer.");
}

pres.writeFile({ fileName: process.env.DECK_OUT }).then((f) => console.log("wrote " + f));
