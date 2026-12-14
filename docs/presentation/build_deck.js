// ASD-Director course presentation (10 slides, English). Run: node build_deck.js
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const path = require("path");
const { applyTheme } = (() => { try { return require(process.env.APPLY_THEME || "./apply_theme.js"); } catch (e) { return { applyTheme: async () => {} }; } })();

const THEME = {
  name: "ASD Director Studio",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1A1D21", lt1: "FFFFFF", dk2: "23272E", lt2: "F2F3F5",
    accent1: "E5484D", // on-air tally red
    accent2: "2BB673", // speaking green
    accent3: "F5A524", // amber
    accent4: "4C7BD9", // data blue
    accent5: "8A9099", // grey
    accent6: "0E9F9A",
    hlink: "4C7BD9", folHlink: "8A9099",
  },
};
const H = THEME.colors;
const OUT = path.join(__dirname, "ASD-Director_presentation.pptx");

async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
  pres.title = "ASD-Director";
  pres.author = "Alperan Uzuner";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  // ------------------------------------------------------------------ layouts
  pres.defineSlideMaster({
    title: "Title Dark",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.2, w: 5.4, h: 1.2, fontSize: 40, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left", valign: "bottom", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.5, w: 5.4, h: 1.1, fontSize: 16, color: "D7DAE0", align: "left", valign: "top", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "meta", type: "body", x: 0.6, y: 4.1, w: 6.0, h: 0.9, fontSize: 11, color: "AEB4BE", align: "left", valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "Content",
    background: { color: C.background1 },
    margin: [0.5, 0.5, 0.5, 0.5],
    objects: [
      { ellipse: { x: 0.42, y: 0.42, w: 0.17, h: 0.17, fill: { color: C.accent1 }, line: { color: C.accent1 } } },
      { placeholder: { options: { name: "title", type: "title", x: 0.72, y: 0.3, w: 8.8, h: 0.85, fontSize: 24, bold: true, color: C.text1, fontFace: THEME.headFontFace, align: "left", valign: "top", margin: 0 }, text: "" } },
      { text: { text: "ASD-Director  ·  Introduction to Deep Learning  ·  ESOGÜ 2026–27", options: { x: 0.5, y: 5.2, w: 6, h: 0.25, fontSize: 9, color: "8A9099", margin: 0 } } },
    ],
    slideNumber: { x: 9.1, y: 5.2, w: 0.4, h: 0.25, fontSize: 9, color: "8A9099", align: "right" },
  });
  pres.defineSlideMaster({
    title: "Closing Dark",
    background: { color: C.text2 },
    objects: [
      { ellipse: { x: 0.42, y: 0.42, w: 0.17, h: 0.17, fill: { color: C.accent1 }, line: { color: C.accent1 } } },
      { placeholder: { options: { name: "title", type: "title", x: 0.72, y: 0.3, w: 8.8, h: 0.85, fontSize: 24, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left", valign: "top", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 9.1, y: 5.2, w: 0.4, h: 0.25, fontSize: 9, color: "AEB4BE", align: "right" },
  });

  const I = {
    video: await icon(fa.FaVideo, H.lt1), db: await icon(fa.FaDatabase, H.lt1), scale: await icon(fa.FaScaleBalanced, H.lt1),
    mic: await icon(fa.FaMicrophone, H.lt1), film: await icon(fa.FaFilm, H.lt1), chart: await icon(fa.FaChartLine, H.lt1),
    clock: await icon(fa.FaClock, H.lt1), user: await icon(fa.FaUserGroup, H.lt1), check: await icon(fa.FaCircleCheck, H.accent2),
  };
  const iconCircle = (s, img, x, y, d, color, name) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color }, objectName: name + " circle" });
    s.addImage({ data: img, x: x + d * 0.25, y: y + d * 0.25, w: d * 0.5, h: d * 0.5, objectName: name + " icon" });
  };
  const card = (s, x, y, w, h, name, fill = C.background2) =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top" }, o));

  // ------------------------------------------------------------------ 1 title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "Title Dark", sectionTitle: "Introduction" });
  s.addText("ASD-Director", { placeholder: "title" });
  s.addText("Active speaker detection for automatic camera selection in Turkish multi-camera videocasts", { placeholder: "body" });
  s.addText([
    { text: "Alperan Uzuner (152120191014)  ·  [Member 2]  ·  [Member 3]", options: { breakLine: true } },
    { text: "Introduction to Deep Learning, Fall 2026–27  ·  Instructor: Assoc. Prof. Dr. Şahin Işık", options: { breakLine: true } },
    { text: "Eskişehir Osmangazi University, Computer Engineering" },
  ], { placeholder: "meta" });
  // three camera tiles, one on air
  const tiles = [["CAM HOST", false], ["CAM GUEST", true], ["WIDE", false]];
  tiles.forEach(([label, on], i) => {
    const x = 6.55, y = 1.05 + i * 1.12;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 0.92, rectRadius: 0.08, fill: { color: on ? "3A2226" : "2E333B" }, line: { color: on ? H.accent1 : "4A515C", width: on ? 2.5 : 1 }, objectName: `camera tile ${label}` });
    s.addImage({ data: I.video, x: x + 0.22, y: y + 0.28, w: 0.36, h: 0.36, objectName: `camera icon ${label}` });
    txt(s, label, { x: x + 0.75, y: y + 0.18, w: 1.9, h: 0.3, fontSize: 13, bold: true, color: C.background1 });
    txt(s, on ? "ON AIR · speaking 0.94" : "standby", { x: x + 0.75, y: y + 0.5, w: 1.95, h: 0.28, fontSize: 11, color: on ? H.accent1 : "AEB4BE", bold: on });
  });
  s.addNotes("ASD-Director watches every camera of a videocast, finds who is speaking, and cuts to the right camera automatically. The output is a timeline DaVinci Resolve can import.");

  // ------------------------------------------------------------------ 2 problem
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Introduction" });
  s.addText("Most of a videocast edit is one repeated decision: which camera is on air", { placeholder: "title" });
  // left: cameras -> timeline illustration
  const cams = [["Host close-up", H.accent4], ["Guest close-up", H.accent3], ["Wide shot", H.accent5]];
  cams.forEach(([label, col], i) => {
    const y = 1.35 + i * 0.78;
    card(s, 0.5, y, 2.3, 0.6, `camera ${label}`);
    s.addShape(pres.shapes.OVAL, { x: 0.65, y: y + 0.17, w: 0.26, h: 0.26, fill: { color: col }, line: { color: col }, objectName: `camera dot ${label}` });
    txt(s, label, { x: 1.05, y: y + 0.15, w: 1.7, h: 0.3, fontSize: 14 });
  });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 3.0, y: 2.05, w: 0.55, h: 0.4, fill: { color: H.accent5 }, line: { color: H.accent5 }, objectName: "arrow to timeline" });
  txt(s, "Edited timeline", { x: 3.75, y: 1.45, w: 2.2, h: 0.3, fontSize: 12, color: "6B717A" });
  const segs = [[0.0, 0.18, H.accent5], [0.18, 0.48, H.accent4], [0.48, 0.66, H.accent3], [0.66, 0.74, H.accent5], [0.74, 1.0, H.accent4]];
  segs.forEach(([a, b, col], i) => s.addShape(pres.shapes.RECTANGLE, { x: 3.75 + a * 2.2, y: 1.85, w: (b - a) * 2.2, h: 0.75, fill: { color: col }, line: { color: H.lt1, width: 1 }, objectName: `timeline segment ${i + 1}` }));
  txt(s, "Every cut is chosen by hand, shot by shot", { x: 3.75, y: 2.75, w: 2.4, h: 0.5, fontSize: 12, color: "6B717A" });
  // right: what drives the decision
  card(s, 6.4, 1.3, 3.1, 3.6, "decision drivers card");
  txt(s, "What drives the cut", { x: 6.65, y: 1.5, w: 2.7, h: 0.35, fontSize: 16, bold: true });
  txt(s, [
    { text: "Who is speaking right now", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Editing rules: no cut on a short “hı hı”, no shot under ~2 s", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Two people at once → wide shot", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Today: done by hand, or by tools that only read mic levels", options: { bullet: true } },
  ], { x: 6.65, y: 1.95, w: 2.7, h: 2.8, fontSize: 14 });
  s.addNotes("At Podcast BPT and similar studios, videocasts are shot with two to four fixed cameras. The editor watches all of them and cuts to the speaker. The decision is mostly 'who is speaking', shaped by editing conventions. Commercial tools mostly rely on one microphone per person. If you have the cut count of one of our episodes, mention it here (cuts per minute).");

  // ------------------------------------------------------------------ 3 ASD state of the art
  pres.addSection({ title: "Background" });
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Background" });
  s.addText("Speaker detection is near-solved on film, but accuracy drops in the wild", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "AVA (film benchmark)", labels: ["TalkNCE", "Light-ASD"], values: [95.5, 94.1] },
    { name: "In the wild (UniTalk / WASD)", labels: ["TalkNCE", "Light-ASD"], values: [77.5, 85.3] },
  ], {
    x: 0.5, y: 1.2, w: 5.3, h: 3.75, barDir: "col", barGrouping: "clustered",
    chartColors: [H.accent5, H.accent1], valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelFontSize: 12, dataLabelColor: H.dk1, dataLabelFontFace: "+mn-lt",
    showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt",
    catAxisLabelFontSize: 12, catAxisLabelColor: H.dk1, catAxisLabelFontFace: "+mn-lt",
    valAxisLabelFontSize: 10, valAxisLabelColor: "6B717A", valAxisLabelFontFace: "+mn-lt",
    valGridLine: { color: "E3E5E8", size: 0.5 }, catGridLine: { style: "none" },
    showTitle: true, title: "mAP (%) on film vs. in-the-wild test sets", titleFontSize: 12, titleColor: H.dk1, titleFontFace: "+mn-lt",
  });
  const stats = [["95.6", "best AVA mAP (D²Stream, 2026), up from 87.1 in 2020"], ["≈1 M", "parameters in Light-ASD / LR-ASD, within 1.5 points of the best"], ["81 → 95", "Columbia F1 of Light-ASD after fine-tuning on target-like data"]];
  stats.forEach(([big, small], i) => {
    const y = 1.25 + i * 1.22;
    txt(s, big, { x: 6.2, y, w: 3.3, h: 0.55, fontSize: 30, bold: true, color: i === 2 ? C.accent1 : C.text1, fontFace: THEME.headFontFace });
    txt(s, small, { x: 6.2, y: y + 0.55, w: 3.3, h: 0.5, fontSize: 12, color: "4A515C" });
  });
  txt(s, "Sources: Nguyen et al. (UniTalk, 2025); Roxo et al. (WASD, 2025); Hong et al. (C³ASD, 2026); Xiao et al. (D²Stream, 2026); Liao et al. (Light-ASD 2023, LR-ASD 2025)", { x: 0.5, y: 4.93, w: 9.0, h: 0.25, fontSize: 9, color: "8A9099" });
  s.addNotes("AVA is Hollywood film. On harder, multilingual or noisy footage the same models lose 9 to 18 points. Fine-tuning on data that looks like the target closes most of the gap, which is why a Turkish multi-camera set matters.");

  // ------------------------------------------------------------------ 4 gap and contributions
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Background" });
  s.addText("No open system turns speaker detection into an edit and checks it against the editor", { placeholder: "title" });
  const contrib = [
    [I.film, H.accent4, "Open pipeline", "Raw camera files in, an EDL / OTIO timeline out that DaVinci Resolve imports."],
    [I.db, H.accent3, "Turkish multi-camera set", "The editor's own timeline labels which camera was chosen at every frame — at no annotation cost."],
    [I.scale, H.accent1, "Director comparison", "Editing rules vs. Viterbi vs. audio-only, all measured against the human editor."],
  ];
  contrib.forEach(([img, col, head, body], i) => {
    const x = 0.5 + i * 3.08;
    card(s, x, 1.35, 2.85, 3.4, `contribution ${i + 1}`);
    iconCircle(s, img, x + 0.25, 1.6, 0.7, col, `contribution ${i + 1}`);
    txt(s, head, { x: x + 0.25, y: 2.5, w: 2.4, h: 0.4, fontSize: 16, bold: true });
    txt(s, body, { x: x + 0.25, y: 2.95, w: 2.4, h: 1.6, fontSize: 14, color: "3A3F46" });
  });
  s.addNotes("Related work: ASD models stop at boxes on faces; automatic-editing research either uses rules without editor data, or learns from TV/concert directors without audio (TVMCE). Commercial tools do not disclose their method. Our three contributions fill that gap.");

  // ------------------------------------------------------------------ 5 system
  pres.addSection({ title: "Method" });
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Method" });
  s.addText("Six stages turn raw cameras into an importable timeline", { placeholder: "title" });
  const stages = [
    ["1", "Audio sync", "GCC-PHAT finds each camera's start offset"],
    ["2", "Faces", "YuNet detection + Hungarian IoU tracking"],
    ["3", "Speaker scores", "LR-ASD: P(speaking) per face, per frame"],
    ["4", "Person fusion", "Faces → people; optional mic channels"],
    ["5", "Director", "Rules or Viterbi choose the camera"],
    ["6", "Export", "EDL / OTIO for Resolve + program video"],
  ];
  stages.forEach(([n, head, body], i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = 0.5 + col * 3.08, y = 1.3 + row * 1.85;
    const main = n === "3";
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.85, h: 1.45, rectRadius: 0.08, fill: { color: main ? "FCE8E9" : H.lt2 }, line: { color: main ? H.accent1 : H.lt2, width: main ? 2 : 1 }, objectName: `stage ${n}` });
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.2, w: 0.42, h: 0.42, fill: { color: main ? H.accent1 : H.dk2 }, line: { color: main ? H.accent1 : H.dk2 }, objectName: `stage ${n} badge` });
    txt(s, n, { x: x + 0.2, y: y + 0.2, w: 0.42, h: 0.42, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
    txt(s, head, { x: x + 0.75, y: y + 0.24, w: 1.95, h: 0.35, fontSize: 16, bold: true });
    txt(s, body, { x: x + 0.2, y: y + 0.75, w: 2.5, h: 0.6, fontSize: 13, color: "3A3F46" });
    if (col < 2) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 2.88, y: y + 0.6, w: 0.18, h: 0.25, fill: { color: H.accent5 }, line: { color: H.accent5 }, objectName: `arrow ${n}` });
  });
  s.addNotes("Only stage 3 is a learned network; everything else is deterministic, which keeps the system explainable. The analysis (stages 1-4) is cached, so the director can be re-run in about a second.");

  // ------------------------------------------------------------------ 6 model
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Method" });
  s.addText("LR-ASD scores every face in every frame with only 0.84\u00A0M parameters", { placeholder: "title" });
  const box = (x, y, w, h, t, sub, fill, name) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { color: fill }, line: { color: fill }, objectName: name });
    txt(s, [{ text: t, options: { bold: true, breakLine: true } }, { text: sub, options: { fontSize: 11, color: "4A515C" } }], { x: x + 0.12, y: y + 0.1, w: w - 0.24, h: h - 0.2, fontSize: 13, valign: "middle" });
  };
  box(0.5, 1.35, 1.9, 0.95, "Face crops", "112×112 grey, 25 fps", H.lt2, "input faces");
  box(0.5, 2.9, 1.9, 0.95, "Audio", "13 MFCC, 100 Hz", H.lt2, "input audio");
  box(2.75, 1.35, 1.9, 0.95, "Visual encoder", "(2+1)D convolutions", "DCE5F7", "visual encoder");
  box(2.75, 2.9, 1.9, 0.95, "Audio encoder", "1D convolutions", "DCE5F7", "audio encoder");
  box(5.0, 2.1, 1.75, 1.0, "Fusion + GRU", "temporal context", "FCE8E9", "fusion");
  box(5.0, 3.55, 1.75, 0.8, "P(speaking)", "per frame, 0–1", "E3F5EC", "output");
  [[2.4, 1.82], [2.4, 3.37]].forEach(([x, y], i) => s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 0.05, y: y - 0.1, w: 0.28, h: 0.2, fill: { color: H.accent5 }, line: { color: H.accent5 }, objectName: `model arrow in ${i}` }));
  s.addShape(pres.shapes.LINE, { x: 4.65, y: 1.82, w: 0.35, h: 0.78, line: { color: H.accent5, width: 1.5, endArrowType: "triangle" }, objectName: "visual to fusion" });
  s.addShape(pres.shapes.LINE, { x: 4.65, y: 2.6, w: 0.35, h: 0.77, flipV: true, line: { color: H.accent5, width: 1.5, endArrowType: "triangle" }, objectName: "audio to fusion" });
  s.addShape(pres.shapes.DOWN_ARROW, { x: 5.75, y: 3.12, w: 0.25, h: 0.4, fill: { color: H.accent5 }, line: { color: H.accent5 }, objectName: "fusion to output" });
  const mstats = [["86.1 vs 81.1", "Columbia F1 with AVA weights: LR-ASD vs Light-ASD"], ["≈ 9 ms", "per face-frame on a 2-core CPU (3-window mode)"], ["MIT", "licence; weights ship with our repository"]];
  mstats.forEach(([big, small], i) => {
    const y = 1.3 + i * 1.2;
    txt(s, big, { x: 7.15, y, w: 2.4, h: 0.5, fontSize: 24, bold: true, fontFace: THEME.headFontFace, color: i === 0 ? C.accent1 : C.text1 });
    txt(s, small, { x: 7.15, y: y + 0.5, w: 2.4, h: 0.55, fontSize: 12, color: "4A515C" });
  });
  s.addNotes("We use the TalkSet-fine-tuned LR-ASD checkpoint (Liao et al., IJCV 2025). Inputs follow the training setup exactly: 25 fps grey face crops and MFCC audio, four audio steps per video frame. Light-ASD is kept as a comparison.");

  // ------------------------------------------------------------------ 7 director
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Method" });
  s.addText("Two directors turn speaking probabilities into cuts", { placeholder: "title" });
  card(s, 0.5, 1.3, 4.4, 3.65, "rules card");
  txt(s, "Rules (editing conventions)", { x: 0.75, y: 1.5, w: 3.9, h: 0.4, fontSize: 16, bold: true });
  txt(s, [
    { text: "Hysteresis: speaking above 0.6, silent below 0.4", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
    { text: "Speech under 0.8 s (“hı hı”) never triggers a cut", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
    { text: "One speaker → their close-up; two → wide", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
    { text: "Long silence → wide; every shot ≥ 2 s", options: { bullet: true } },
  ], { x: 0.75, y: 2.0, w: 3.95, h: 2.8, fontSize: 14 });
  card(s, 5.1, 1.3, 4.4, 3.65, "viterbi card");
  txt(s, "Viterbi (optimisation)", { x: 5.35, y: 1.5, w: 3.9, h: 0.4, fontSize: 16, bold: true });
  txt(s, "Choose the camera sequence that maximises", { x: 5.35, y: 2.0, w: 3.95, h: 0.35, fontSize: 14 });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.35, y: 2.45, w: 3.9, h: 0.6, rectRadius: 0.06, fill: { color: C.background1 }, line: { color: H.accent5, width: 1 }, objectName: "objective box" });
  txt(s, [{ text: "Σ" }, { text: "t", options: { subscript: true } }, { text: " U(c" }, { text: "t", options: { subscript: true } }, { text: ")  −  λ · (number of cuts)" }], { x: 5.45, y: 2.45, w: 3.7, h: 0.6, fontSize: 16, bold: true, align: "center", valign: "middle", fontFace: "Cambria" });
  txt(s, [
    { text: "U = speaking probability of the person a camera shows", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
    { text: "λ = 0.6 s of confident speech per cut", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
    { text: "Exact solution by dynamic programming; λ and U can be learned from editors (thesis)", options: { bullet: true } },
  ], { x: 5.35, y: 3.2, w: 3.95, h: 1.7, fontSize: 13 });
  s.addNotes("Both directors read the same per-person probabilities. The rules mirror what editors say they do; Viterbi treats editing as an optimisation problem with a cost per cut. Re-cutting with new settings takes about a second, which we show in the live demo.");

  // ------------------------------------------------------------------ 8 evaluation
  pres.addSection({ title: "Evaluation" });
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Evaluation" });
  s.addText("The editor's own timeline gives camera labels for free", { placeholder: "title" });
  const evals = [
    [I.video, H.accent4, "Data", "Turkish videocast excerpt: [— min], [— cameras], [— speakers]"],
    [I.film, H.accent3, "Labels", "Editor's Resolve timeline exported as EDL → camera per frame; speech intervals from mic channels, corrected by hand"],
    [I.chart, H.accent1, "Metrics", "Agreement with editor · cut precision / recall / F1 (±0.5 s) · cuts per minute · ASD average precision"],
    [I.mic, H.accent5, "Baselines", "Always wide · audio-only (mic levels, like commercial tools) · rules vs. Viterbi · LR-ASD vs. Light-ASD"],
  ];
  evals.forEach(([img, col, head, body], i) => {
    const y = 1.25 + i * 0.95;
    iconCircle(s, img, 0.55, y + 0.05, 0.6, col, `eval ${head}`);
    txt(s, head, { x: 1.4, y: y + 0.05, w: 1.5, h: 0.6, fontSize: 16, bold: true, valign: "middle" });
    txt(s, body, { x: 2.9, y: y + 0.02, w: 6.6, h: 0.7, fontSize: 14, color: "3A3F46", valign: "middle" });
  });
  s.addNotes("Fill in the data line once the excerpt is processed. The key idea: editors already produce the labels we need, so the evaluation set can grow to many hours in the thesis without manual annotation of camera choices.");

  // ------------------------------------------------------------------ 9 results
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Evaluation" });
  s.addText("Results: automatic cut vs. the editor [pending data]", { placeholder: "title" });
  const hdr = ["Method", "Agreement", "Cut F1", "Cuts / min"].map(t => ({ text: t, options: { bold: true, color: H.lt1, fill: { color: H.dk2 } } }));
  const rows = [["Always wide", "—", "—", "0"], ["Audio only (rules)", "—", "—", "—"], ["ASD, rules", "—", "—", "—"], ["ASD, Viterbi", "—", "—", "—"], ["ASD + mics, rules", "—", "—", "—"], ["Editor (reference)", "100%", "1.00", "—"]];
  s.addTable([hdr, ...rows.map((r, i) => r.map(t => ({ text: t, options: { fill: { color: i % 2 ? H.lt1 : H.lt2 } } })))], {
    x: 0.5, y: 1.3, w: 5.9, colW: [2.3, 1.2, 1.2, 1.2], fontSize: 13, color: H.dk1, border: { type: "solid", pt: 0.5, color: "D5D8DC" }, rowH: 0.42, align: "left", valign: "middle",
  });
  card(s, 6.7, 1.3, 2.8, 2.95, "pending note", "FCE8E9");
  txt(s, "Pending", { x: 6.95, y: 1.5, w: 2.4, h: 0.4, fontSize: 18, bold: true, color: C.accent1 });
  txt(s, "Filled in after the Turkish excerpt is processed: which director is closest to the editor, and where it errs (backchannels, overlaps, late cuts).", { x: 6.95, y: 1.95, w: 2.35, h: 2.2, fontSize: 13, color: "3A3F46" });
  s.addNotes("Replace the dashes with report.json values from asd-director eval. Keep the editor row as the 100% reference.");

  // ------------------------------------------------------------------ 10 demo + thesis
  pres.addSection({ title: "Demo and next steps" });
  s = pres.addSlide({ masterName: "Content", sectionTitle: "Demo and next steps" });
  s.addText("Live demo now, graduation thesis next", { placeholder: "title" });
  s.addImage({ path: path.join(__dirname, "demo_ui.png"), x: 0.5, y: 1.3, w: 5.2, h: 5.2 * 550 / 1070, objectName: "demo interface screenshot" });
  txt(s, "Demo interface: speaking probabilities per person and the automatic cut; sliders re-cut instantly (synthetic test session shown)", { x: 0.5, y: 4.07, w: 5.2, h: 0.5, fontSize: 10, color: "6B717A" });
  txt(s, "Thesis (spring 2027)", { x: 6.1, y: 1.3, w: 3.4, h: 0.4, fontSize: 16, bold: true });
  const thesis = [["Feb–Mar", "10+ hours of Turkish videocasts"], ["Mar–Apr", "Fine-tune LR-ASD; learn mic + face fusion"], ["Apr–May", "Learn the director from editor decisions"], ["May–Jun", "Viewer study, Resolve SmartSwitch comparison, paper"]];
  thesis.forEach(([when, what], i) => {
    const y = 1.85 + i * 0.75;
    s.addShape(pres.shapes.OVAL, { x: 6.1, y: y + 0.06, w: 0.16, h: 0.16, fill: { color: i === 0 ? H.accent1 : H.accent5 }, line: { color: i === 0 ? H.accent1 : H.accent5 }, objectName: `thesis dot ${i + 1}` });
    txt(s, when, { x: 6.38, y, w: 1.0, h: 0.3, fontSize: 12, bold: true, color: "4A515C" });
    txt(s, what, { x: 6.38, y: y + 0.27, w: 3.15, h: 0.4, fontSize: 13 });
  });
  s.addNotes("Live demo: open the app (asd-director app session.yaml), play the director view, move the minimum-shot slider and switch rules/Viterbi to show instant re-cuts, then import timeline.otio into Resolve. Code: GitHub link in the report.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})();
