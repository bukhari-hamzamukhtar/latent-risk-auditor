// Add footage: a video file or many, a live camera, or tracks someone already has. The wizard
// uploads in pieces (any length), lets the user mark ground points on a frame so pixels become
// metres, and starts the audit as a background job.

import { h, api, icon, num, int, toast, seg, store, $ } from "../lib.js";

const SENSORS = [["drone", "Drone"], ["pole camera", "Pole camera"], ["CCTV", "CCTV"], ["phone", "Phone"], ["plant camera", "Plant or yard camera"]];
const PIECE = 8 * 1024 * 1024;

// the detectors (perception.py --detector) and their speed: frames a second on this laptop's CPU, except
// gpu, which runs SAM3 on the account's Colab T4 (Kaggle if Colab is busy, this laptop if neither answers)
const DETECTORS = [["coco", "Standard (fast)"], ["uvh", "South Asian classes (about 3x slower)"],
  ["yw", "Rickshaws, carts and more (slow)"], ["pk", "Trained on Pakistani video (slow)"],
  ["gpu", "Most accurate: SAM3 on your Colab GPU"]];
const DET_RATE = { coco: 7, uvh: 2.2, yw: 0.8, pk: 0.8, gpu: 0.5 };   // gpu: 1.8 s a frame on a T4
const DET_SAYS = { uvh: " with South Asian vehicle classes", yw: " with YOLO-World", pk: " with the model trained on Pakistani video" };

export async function render(main) {
  const st = {
    step: 1, kind: null, files: [], uploads: [], url: "", csv: null,
    place: { site: "", place_name: "", city: "", country: "", sensor: "pole camera" },
    camera: null, points: [], frame: null, frameT: 1.0, frameFps: 0, rect: { w: "", l: "" },
    stride: 2, maxPairs: 4000, minutes: 10, fps: "", detector: "coco", keepVideo: false,
  };
  const status = await api.get("/api/status", { fresh: true });
  if (status.public) {
    main.replaceChildren(h("div.page", h("div.note.warn", "Adding footage works on the local version of the app (run_webapp.bat on your computer).")));
    return;
  }
  const cams = await api.get("/api/cameras", { fresh: true }).catch(() => []);
  const body = h("div");
  const stepper = h("div.stepper");
  const page = h("div.page",
    h("div.site-head",
      h("div", h("div.eyebrow", "Add footage"), h("h1", "Audit your own recordings"),
        h("div.sub", "Video from any camera that sees the road from above or at an angle, a live camera, or tracks you already have. ",
          "Everything stays on this computer.")),
      h("div.right", h("a.btn", { href: "#/jobs" }, icon("clock", "sm"), "Audits running"))),
    stepper, body);
  main.replaceChildren(page);

  function drawStepper() {
    const names = ["What you have", "Place and camera", "Settings", "Start"];
    stepper.replaceChildren(...names.map((n, i) => h("div.stp" + (st.step === i + 1 ? ".on" : st.step > i + 1 ? ".done" : ""),
      h("span.no", st.step > i + 1 ? icon("check", "sm") : String(i + 1)), h("span", n))));
  }
  function go(n) { st.step = n; drawStepper(); draw(); window.scrollTo(0, 0); }

  // ------------------------------------------------ step 1: what do you have
  function step1() {
    const pickVideo = h("input", { type: "file", multiple: true, accept: "video/*,.dav,.mts,.mkv", hidden: true });
    const pickCsv = h("input", { type: "file", accept: ".csv,.txt,.tsv", hidden: true });
    pickVideo.addEventListener("change", () => { if (pickVideo.files.length) { st.kind = "video"; st.files = [...pickVideo.files]; uploadAll(); } });
    pickCsv.addEventListener("change", () => { if (pickCsv.files.length) { st.kind = "tracks"; st.files = [pickCsv.files[0]]; uploadAll(); } });
    const urlIn = h("input", { type: "text", placeholder: "rtsp://user:pass@192.168.1.20:554/stream1, http://.../video.mjpg, or 0 for this computer's webcam", value: st.url });
    const card = (ic, title, text, ...action) => h("div.choice", h("div.ch-ic", icon(ic, "lg")), h("div", h("h3", title), h("p.muted", text), h("div.ch-act", ...action)));
    return h("div.choices",
      card("video", "Video files", "Recorded footage: drone, pole camera, CCTV export or phone. One file or a whole folder of them; any length.",
        h("button.btn.primary", { onclick: () => pickVideo.click() }, icon("upload", "sm"), "Choose videos"), pickVideo),
      card("radio", "A live camera", "An RTSP or HTTP stream, or a webcam. It is recorded and audited ten minutes at a time while it runs.",
        urlIn, h("button.btn", { onclick: () => { st.url = urlIn.value.trim(); if (!st.url) return toast("Type the camera's address", "bad"); st.kind = "live"; go(2); } }, "Use this camera")),
      card("route", "Tracks you already have", "A table with, per road user and moment: an id, a time (or frame), and x, y in metres. Class and size if you have them.",
        h("button.btn", { onclick: () => pickCsv.click() }, icon("upload", "sm"), "Choose a CSV"), pickCsv),
      card("eye", "Just look around first", "Every site already audited, from Dhaka to Aachen, with its near misses and what-ifs.",
        h("a.btn.ghost", { href: "#/" }, "Overview"), h("a.btn.ghost", { href: "#/live" }, "Control room")),
      st.uploads.length ? uploadList() : null);
  }

  function uploadList() {
    return h("div.card.uplist", h("div.card-h", h("h3", st.kind === "tracks" ? "Track file" : `${st.files.length} video${st.files.length === 1 ? "" : "s"}`)),
      h("div.card-b", st.uploads.map((u) => h("div.uprow",
        h("span.mono", u.name), h("div.progress", h("i", { style: { width: (100 * u.sent / u.size).toFixed(1) + "%", background: u.done ? "var(--good)" : "var(--accent)" } })),
        h("span.muted", u.error ? u.error : u.done ? (u.info && u.info.minutes ? `${num(u.info.minutes, 1)} min, ${num(u.info.fps, 0)} fps` : "uploaded") : `${num(u.sent / 1e6, 0)} of ${num(u.size / 1e6, 0)} MB`)))));
  }

  async function uploadAll() {
    st.uploads = st.files.map((f) => ({ name: f.name, size: f.size, sent: 0, done: false, file: f }));
    draw();
    for (const u of st.uploads) {
      try {
        const m = await api.post("/api/uploads", { filename: u.name, size: u.size });
        u.id = m.id;
        let off = 0;
        while (off < u.size) {
          const r = await fetch(`/api/uploads/${m.id}?offset=${off}`, { method: "PUT", body: u.file.slice(off, off + PIECE) });
          if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
          const j = await r.json();
          off = j.received; u.sent = off;
          draw();
        }
        u.info = await api.get(`/api/uploads/${m.id}`, { fresh: true });
        u.done = true;
      } catch (e) { u.error = e.message; }
      draw();
    }
    const ok = st.uploads.filter((u) => u.done);
    if (!ok.length) return toast("The upload did not finish", "bad");
    const base = (ok[0].name.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "site").slice(0, 24);
    st.place.site = st.place.site || base.toUpperCase().slice(0, 16);
    if (ok[0].info && ok[0].info.fps) {
      st.stride = Math.max(1, Math.round(ok[0].info.fps / 12));
      st.frameFps = ok[0].info.fps;
    }
    setTimeout(() => go(2), 400);
  }

  // ------------------------------------------------ step 2: place and camera
  function step2() {
    const f = (key, label, ph, list) => h("label.fld", h("span", label),
      list ? h("select", { onchange: (e) => (st.place[key] = e.target.value) }, list.map(([v, t]) => h("option", { value: v, selected: st.place[key] === v }, t)))
        : h("input", { type: "text", value: st.place[key], placeholder: ph, oninput: (e) => (st.place[key] = e.target.value) }));
    const placeCard = h("div.card", h("div.card-h", h("h3", "Where is it?")), h("div.card-b.form2",
      f("site", "Site code (letters, digits, _)", "e.g. GIKI_GATE"), f("place_name", "Name people know it by", "e.g. GIKI main gate"),
      f("city", "City", "e.g. Topi"), f("country", "Country", "e.g. Pakistan"), f("sensor", "Camera", "", SENSORS)));
    const next = h("div.navrow", h("button.btn.ghost", { onclick: () => go(1) }, icon("left", "sm"), "Back"),
      h("button.btn.primary", { onclick: () => {
        if (!/^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(st.place.site)) return toast("Give the site a code: letters, digits, - or _", "bad");
        if (st.kind !== "tracks" && !st.camera) return toast("Mark the ground points and press Check first, or choose a saved camera", "bad");
        go(3);
      } }, "Next", icon("right", "sm")));
    if (st.kind === "tracks") {
      const fpsIn = h("input", { type: "text", value: st.fps, placeholder: "only if your table counts frames instead of seconds", oninput: (e) => (st.fps = e.target.value) });
      return h("div", { style: { display: "grid", gap: "14px" } }, placeCard,
        h("div.card", h("div.card-h", h("h3", "Your table")), h("div.card-b",
          h("p.muted", { style: { marginTop: 0 } }, "Columns are found by name: id (or track_id), time (seconds) or frame, x and y in metres, and optionally class, length and width."),
          h("label.fld", h("span", "Frames per second"), fpsIn))), next);
    }
    return h("div", { style: { display: "grid", gap: "14px" } }, placeCard, cameraCard(), next);
  }

  function cameraCard() {
    const saved = h("select", { onchange: (e) => { st.camera = e.target.value || null; draw(); } },
      h("option", { value: "" }, "mark new ground points"), cams.map((c) => h("option", { value: c.name, selected: st.camera === c.name },
        `${c.name}${c.error_m ? ` (about ${num(c.error_m.median, 2)} m)` : ""}`)));
    const head = h("div.card-h", h("h3", "How the camera sees the ground"), h("span.muted", { style: { marginLeft: "auto", fontSize: "12px" } }, "or reuse a camera"), saved);
    if (st.camera && cams.some((c) => c.name === st.camera)) {
      return h("div.card", head, h("div.card-b", h("div.note", icon("check", "sm"), ` Using the saved camera "${st.camera}". Its ground points turn pixels into metres for these videos too, if it has not moved.`)));
    }
    // a frame to mark the points on
    const wrap = h("div.markwrap");
    const img = h("img", { alt: "a frame of the video", draggable: "false" });
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "marks");
    wrap.append(img, svg);
    const src = st.kind === "live" ? `/api/frame?url=${encodeURIComponent(st.url)}` : `/api/frame?upload=${st.uploads.find((u) => u.done)?.id}&t=${st.frameT}`;
    img.src = src;
    img.onerror = () => wrap.replaceChildren(h("div.error", "No frame could be read from this source. Check the address or the file."));
    const drawMarks = () => {
      svg.setAttribute("viewBox", `0 0 ${img.naturalWidth || 1} ${img.naturalHeight || 1}`);
      svg.replaceChildren(...st.points.flatMap((p, i) => {
        const r = Math.max(6, (img.naturalWidth || 1000) / 160);
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", p.u); c.setAttribute("cy", p.v); c.setAttribute("r", r);
        const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
        t.setAttribute("x", p.u + r * 1.4); t.setAttribute("y", p.v - r * 1.2); t.setAttribute("font-size", r * 2.6); t.textContent = i + 1;
        return [c, t];
      }));
      table.replaceChildren(...st.points.map((p, i) => h("tr",
        h("td.mono", i + 1), h("td.mono.dim", `${Math.round(p.u)}, ${Math.round(p.v)}`),
        h("td", h("input", { type: "text", value: p.x ?? "", placeholder: "x m", oninput: (e) => (p.x = e.target.value) })),
        h("td", h("input", { type: "text", value: p.y ?? "", placeholder: "y m", oninput: (e) => (p.y = e.target.value) })),
        h("td", h("button.icon-btn", { title: "Remove", onclick: () => { st.points.splice(i, 1); drawMarks(); } }, icon("x", "sm"))))));
    };
    img.onload = drawMarks;
    wrap.addEventListener("click", (e) => {
      const r = img.getBoundingClientRect();
      const u = ((e.clientX - r.left) / r.width) * img.naturalWidth, v = ((e.clientY - r.top) / r.height) * img.naturalHeight;
      st.points.push({ u, v, x: "", y: "" });
      drawMarks();
    });
    const table = h("tbody");
    const rw = h("input", { type: "text", placeholder: "width m", value: st.rect.w, style: { width: "90px" }, oninput: (e) => (st.rect.w = e.target.value) });
    const rl = h("input", { type: "text", placeholder: "length m", value: st.rect.l, style: { width: "90px" }, oninput: (e) => (st.rect.l = e.target.value) });
    const result = h("div");
    const camName = h("input", { type: "text", placeholder: "camera name", value: (st.place.site || "camera").slice(0, 40) });
    const check = async () => {
      const pts = st.points.filter((p) => p.x !== "" && p.y !== "" && isFinite(+p.x) && isFinite(+p.y));
      if (pts.length < 4) return toast("Mark at least four ground points and type each one's position in metres", "bad");
      try {
        const name = camName.value.trim().replace(/[^A-Za-z0-9_-]+/g, "_");
        const r = await api.post("/api/cameras", {
          name, fps: st.frameFps || 25, image: pts.map((p) => [p.u, p.v]), world: pts.map((p) => [+p.x, +p.y]),
          upload: st.kind === "video" ? st.uploads.find((u) => u.done)?.id : undefined, url: st.kind === "live" ? st.url : undefined,
          t: st.frameT, place: { name: st.place.place_name, city: st.place.city, country: st.place.country, sensor: st.place.sensor },
        });
        st.camera = r.name;
        result.replaceChildren(h("div.result." + (r.error_m && r.error_m.median > 0.5 ? "wait" : "miss"), icon("check", "sm"),
          r.error_m ? `Saved. Positions are off by about ${num(r.error_m.median, 2)} m (worst ${num(r.error_m.worst, 2)} m) at points it did not use.`
            : "Saved. Mark a fifth point to measure how accurate it is."));
      } catch (e) { result.replaceChildren(h("div.error", e.message)); }
    };
    return h("div.card", head, h("div.card-b",
      h("p.muted", { style: { marginTop: 0 } }, "Click points where things touch the ground (lane-marking corners, kerb corners, the corners of a zebra crossing), then type where each one is in metres, ",
        "from any corner you choose. Four is the minimum; six or more spread over the whole road give better positions, and a fifth lets the app tell you how good they are."),
      wrap,
      h("div.markbar",
        st.kind === "video" ? h("button.btn.sm", { onclick: () => { st.frameT += 5; draw(); } }, "Another frame") : null,
        h("button.btn.sm", { onclick: () => { st.points = []; drawMarks(); } }, "Clear points"),
        h("span.muted", { style: { fontSize: "12.5px", marginLeft: "auto" } }, "Know a rectangle on the ground? Click its 4 corners in order, then"), rw, rl,
        h("button.btn.sm", { onclick: () => {
          const w = +st.rect.w, l = +st.rect.l;
          if (st.points.length < 4 || !(w > 0 && l > 0)) return toast("Click the rectangle's four corners first and give its width and length", "bad");
          const corners = [[0, 0], [w, 0], [w, l], [0, l]];
          st.points.slice(-4).forEach((p, i) => { p.x = corners[i][0]; p.y = corners[i][1]; });
          drawMarks();
        } }, "Fill in")),
      h("div.table-wrap", { style: { marginTop: "10px" } }, h("table.t", h("thead", h("tr", h("th", "#"), h("th", "pixel"), h("th", "x (m)"), h("th", "y (m)"), h("th", ""))), table)),
      h("div", { style: { display: "flex", gap: "8px", alignItems: "center", marginTop: "10px" } }, camName, h("button.btn.primary", { onclick: check }, icon("check", "sm"), "Check and save")),
      result));
  }

  // ------------------------------------------------ step 3: settings
  function step3() {
    const v = st.uploads.find((u) => u.done)?.info || {};
    const fps = v.fps || 25;
    const strideIn = h("input", { type: "range", min: 1, max: 6, step: 1, value: st.stride });
    const strideOut = h("output");
    const est = h("p.muted");
    const upd = () => {
      st.stride = +strideIn.value;
      strideOut.textContent = `every ${st.stride === 1 ? "" : st.stride + (st.stride === 2 ? "nd" : st.stride === 3 ? "rd" : "th") + " "}frame (${num(fps / st.stride, 1)} a second)`;
      const mins = st.uploads.filter((u) => u.done).reduce((a, u) => a + (u.info?.minutes || 0), 0);
      const rate = DET_RATE[st.detector] || 7;            // frames a second measured on this laptop (CPU)
      if (st.kind === "video" && mins && st.detector === "gpu") est.textContent = `About ${num(mins, 0)} minutes of video. SAM3 runs on your Colab GPU at about ${rate} frames a second, so expect about ${num((mins * 60 * fps / st.stride) / rate / 60 + 5, 0)} minutes, including about 5 to start the GPU. If neither Colab nor Kaggle gives a GPU, this laptop's trained detector takes over.`;
      else if (st.kind === "video" && mins) est.textContent = `About ${num(mins, 0)} minutes of video. Finding road users runs at about ${rate} frames a second on this laptop${DET_SAYS[st.detector] || ""}, so expect about ${num((mins * 60 * fps / st.stride) / rate / 60, 0)} minutes for that, then a few minutes per hour of video for the audit.`;
    };
    const detIn = h("select", { onchange: (e) => { st.detector = e.target.value; upd(); } },
      DETECTORS.map(([v, t]) => h("option", { value: v, selected: st.detector === v }, t)));
    const keepIn = h("input", { type: "checkbox", checked: st.keepVideo, onchange: (e) => { st.keepVideo = e.target.checked; } });
    strideIn.addEventListener("input", upd);
    const maxIn = h("input", { type: "text", value: st.maxPairs, oninput: (e) => (st.maxPairs = +e.target.value || 4000) });
    const minIn = h("input", { type: "text", value: st.minutes, oninput: (e) => (st.minutes = +e.target.value || 10) });
    queueMicrotask(upd);
    return h("div", { style: { display: "grid", gap: "14px" } },
      h("div.card", h("div.card-h", h("h3", "Audit settings")), h("div.card-b.form2",
        st.kind === "video" ? h("label.fld", h("span", "Analyse"), h("div.amount", strideIn, strideOut)) : null,
        st.kind === "live" ? h("label.fld", h("span", "Minutes per audited chunk"), minIn) : null,
        st.kind === "video" || st.kind === "live" ? h("label.fld", h("span", "Vehicle classes"),
          h("div", { style: { display: "grid", gap: "6px" } }, detIn,
            h("span.muted", "Measured on 600 Dhaka street photos no model was trained on. Standard: finds 38% of road users and has no rickshaw class. "
              + "South Asian: the UVH-26 model from IISc (Bengaluru CCTV) added, finds 45% and names three-wheelers. "
              + "Best: YOLO-World, which reads vehicle names (auto rickshaw, qingqi, loader rickshaw, donkey cart, tractor trolley), added to that, "
              + "finds 57% with the same share of false boxes; slow on a laptop, quick on a GPU."))) : null,
        st.kind === "video" ? h("label.fld", h("span", "Privacy"),
          h("label", { style: { display: "flex", gap: "8px", alignItems: "flex-start" } }, keepIn,
            h("span", "Keep the video after the audit. Left unticked, the video is deleted once its road users are tracked: only the tracks (positions in metres, no faces or number plates) are kept."))) : null,
        h("label.fld", h("span", "Most critical encounters replayed per recording"), maxIn),
        est)),
      h("div.navrow", h("button.btn.ghost", { onclick: () => go(2) }, icon("left", "sm"), "Back"), h("button.btn.primary", { onclick: () => go(4) }, "Next", icon("right", "sm"))));
  }

  // ------------------------------------------------ step 4: start
  function step4() {
    const done = st.uploads.filter((u) => u.done);
    const items = st.kind === "live" ? [`Live camera ${st.url}`] : done.map((u) => u.name);
    const go4 = async () => {
      const made = [];
      try {
        const base = { site: st.place.site, max_pairs: st.maxPairs, city: st.place.city, country: st.place.country, sensor: st.place.sensor, place_name: st.place.place_name };
        if (st.kind === "live") {
          made.push(await api.post("/api/jobs", { ...base, kind: "live", url: st.url, camera: st.camera, minutes: st.minutes, detector: st.detector, name: `${st.place.site}_live_${stamp()}` }));
        } else {
          for (const [i, u] of done.entries()) {
            const name = `${st.place.site}_${u.name.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9]+/g, "_").slice(0, 30)}`.replace(/_+$/, "") + (done.length > 1 ? "" : "");
            made.push(await api.post("/api/jobs", { ...base, kind: st.kind, upload: u.id, camera: st.camera, stride: st.stride, fps: st.fps, detector: st.detector, keep_video: st.keepVideo, name: name || `${st.place.site}_${i + 1}` }));
          }
        }
        toast(`${made.length} audit${made.length === 1 ? "" : "s"} started`, "good");
        location.hash = "#/jobs";
      } catch (e) { toast(e.message, "bad"); }
    };
    return h("div.card", h("div.card-b",
      h("h3", { style: { marginTop: 0 } }, "Ready"),
      h("p", `Site ${st.place.site}${st.place.place_name ? " (" + st.place.place_name + ")" : ""}${st.place.city ? ", " + st.place.city : ""}. `,
        st.kind === "tracks" ? "Your tracks will be converted, then audited." : `Camera: ${st.camera}.`),
      h("ul", items.map((x) => h("li.mono", x))),
      h("p.muted", "Audits run one at a time, in the background; you can close this page. Each finished one appears in the Overview with its own report, map and replays."),
      h("div.navrow", h("button.btn.ghost", { onclick: () => go(3) }, icon("left", "sm"), "Back"), h("button.btn.primary", { onclick: go4 }, icon("play", "sm"), "Start the audit"))));
  }

  function draw() {
    drawStepper();
    body.replaceChildren(st.step === 1 ? step1() : st.step === 2 ? step2() : st.step === 3 ? step3() : step4());
  }
  draw();
}

function stamp() {
  const d = new Date();
  const p = (v) => String(v).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}`;
}
