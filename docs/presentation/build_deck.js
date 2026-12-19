// ASD-Director course presentation (10 slides, English).
//   node docs/presentation/build_deck.js [results.json]
// Numbers come from results/ami_results.json (tools/ami_experiments.py); images from docs/presentation/img.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const { applyTheme } = (() => {
  try { return require(process.env.APPLY_THEME || "./apply_theme.js"); } catch (e) { return { applyTheme: async () => {} }; }
})();

const HERE = __dirname;
const IMG = (f) => path.join(HERE, "img", f);
const RESULTS = process.argv[2] || path.join(HERE, "..", "..", "results", "ami_results.json");
const OUT = process.env.OUT || path.join(HERE, "ASD-Director_presentation.pptx");
const GITHUB = "github.com/alperenuznr/asd-director";

// ---------------------------------------------------------------- theme (the desk's colours)
const THEME = {
  name: "ASD-Director Desk",
  headFontFace: "Arial Narrow",
  bodyFontFace: "Arial",
  colors: {
    dk1: "000000", lt1: "FFFFFF", dk2: "141414", lt2: "EDEDED",
    accent1: "FF3B3B", // on-air tally
    accent2: "46B98C", // good / person C
    accent3: "F2C675", // person B
    accent4: "7FB2FF", // person A
    accent5: "9A9A9A", // muted text / wide shot
    accent6: "FF8B8E", // person D
    hlink: "7FB2FF", folHlink: "9A9A9A",
  },
};
const H = THEME.colors;

// ---------------------------------------------------------------- results
const R = JSON.parse(fs.readFileSync(RESULTS, "utf8"));
const S = Object.values(R);
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
const ap = (k) => mean(S.map((s) => s.models[k].mean_ap));
const dirRow = (s, src, m) => s.directors.find((d) => d.source === src && d.method === m);
const dmean = (src, m, f) => mean(S.map((s) => dirRow(s, src, m)[f]));
const refMean = (f) => mean(S.map((s) => s.reference[f]));
const pct = (x, d = 1) => (100 * x).toFixed(d);
const fix = (x, d = 1) => Number(x).toFixed(d);
const totalMin = S.reduce((a, s) => a + s.minutes, 0);
const main = R.IS1009b || S[0];

async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
const pngSize = (f) => {
  const b = fs.readFileSync(f);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
};

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
  pres.title = "ASD-Director";
  pres.author = "Alperan Uzuner, Emir Kayır";
  pres.subject = "Introduction to Deep Learning course project";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 13.333, M = 0.6, CW = W - 2 * M;

  // ---------------------------------------------------------------- layouts
  pres.defineSlideMaster({
    title: "Title",
    background: { color: C.text1 },
    objects: [
      { ellipse: { x: M, y: 0.62, w: 0.16, h: 0.16, fill: { color: C.accent1 }, line: { color: C.accent1 } } },
      { text: { text: "INTRODUCTION TO DEEP LEARNING  ·  COURSE PROJECT", options: { x: M + 0.3, y: 0.55, w: 8, h: 0.3, fontSize: 12, bold: true, charSpacing: 2, color: C.accent5, margin: 0 } } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 1.75, w: 5.8, h: 1.3, fontSize: 64, bold: true, color: C.background2, align: "left", valign: "bottom", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: M, y: 3.25, w: 5.6, h: 1.05, fontSize: 20, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "meta", type: "body", x: M, y: 4.85, w: 6.1, h: 1.9, fontSize: 13, color: C.accent5, align: "left", valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "Content",
    background: { color: C.text1 },
    objects: [
      { ellipse: { x: M, y: 0.5, w: 0.14, h: 0.14, fill: { color: C.accent1 }, line: { color: C.accent1 } } },
      { placeholder: { options: { name: "kicker", type: "body", x: M + 0.27, y: 0.42, w: 9, h: 0.3, fontSize: 12, bold: true, color: C.accent5, align: "left", valign: "middle", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.82, w: CW, h: 1.0, fontSize: 30, bold: true, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } },
      { text: { text: "ASD-Director  ·  Alperan Uzuner, Emir Kayır  ·  ESOGÜ Computer Engineering", options: { x: M, y: 7.0, w: 8, h: 0.25, fontSize: 9, color: C.accent5, margin: 0 } } },
    ],
    slideNumber: { x: W - M - 0.5, y: 7.0, w: 0.5, h: 0.25, fontSize: 9, color: C.accent5, align: "right" },
  });

  // ---------------------------------------------------------------- helpers
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, color: C.background2, fontSize: 14, valign: "top" }, o));
  const card = (s, x, y, w, h, name, o = {}) =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, Object.assign({ x, y, w, h, rectRadius: 0.12, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: name }, o));
  const stat = (s, x, y, w, big, small, color, name) => {
    txt(s, big, { x, y, w, h: 0.7, fontSize: 40, bold: true, fontFace: "+mj-lt", color: color || C.background2, valign: "bottom", objectName: name + " value" });
    txt(s, small, { x, y: y + 0.76, w, h: 0.62, fontSize: 12, color: C.accent5, objectName: name + " caption" });
  };
  const badge = (s, x, y, d, label, fill, name, color) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name });
    txt(s, label, { x, y, w: d, h: d, fontSize: Math.round(d * 30), bold: true, align: "center", valign: "middle", color: color || C.text1, fontFace: "+mj-lt", objectName: name + " label" });
  };
  const sources = (s, t) => txt(s, t, { x: M, y: 6.68, w: CW, h: 0.25, fontSize: 9, color: C.accent5, objectName: "sources" });
  const content = (section, kicker, title) => {
    const s = pres.addSlide({ masterName: "Content", sectionTitle: section });
    s.addText(kicker, { placeholder: "kicker" });
    s.addText(title, { placeholder: "title" });
    return s;
  };
  // camera -> person colour (scheme), as in the desk
  const camColor = { Close1: C.accent4, Close2: C.accent3, Close3: C.accent2, Close4: C.accent6 };
  const camColorFor = (cam) => camColor[cam] || C.accent5;

  const I = {
    mic: await icon(fa.FaMicrophone, H.lt2), cam: await icon(fa.FaVideo, H.lt2), users: await icon(fa.FaUsers, H.lt2),
    wave: await icon(fa.FaWaveSquare, H.dk1), face: await icon(fa.FaUser, H.dk1), film: await icon(fa.FaFilm, H.dk1),
    github: await icon(fa.FaGithub, H.lt2), play: await icon(fa.FaPlay, H.dk1), filmL: await icon(fa.FaFilm, H.lt2),
  };

  // numbers used on several slides
  const hasMics = S.every((x) => x.models["mics"]);          // a headset for every person in every meeting
  const MS = hasMics ? "fused" : "faces";                     // evidence of the main system
  const refCpm = refMean("cuts_per_min");
  // naive baseline without editing rules: the loudest headset (what simple auto-switchers do), else the highest face score
  const NAIVE = hasMics ? ["mics", "argmax"] : [MS, "argmax"];
  const naiveCpm = dmean(NAIVE[0], NAIVE[1], "cuts_per_min");
  const naiveText = hasMics ? "if a switcher simply follows the loudest microphone, frame by frame" : "if you always cut to whoever scores highest, frame by frame";
  const ourCpm = dmean(MS, "rules", "cuts_per_min");
  const ASD_MS = 13;  // LR-ASD, ms per face-frame on 2 CPU cores (tools/bench_asd.py)
  const people = ["A", "B", "C", "D"];
  const pap = (key, p) => mean(S.map((x) => x.models[key][p].ap));   // AP of one person letter, mean over meetings
  const share = (p) => mean(S.map((x) => x.speech_share[p]));
  // every participant of every meeting who speaks in at least 5 % of the frames
  const mainPairs = S.flatMap((x) => people.filter((p) => x.speech_share[p] >= 0.05).map((p) => x.models["lr_asd_talkset"][p].ap));
  const rarePairs = S.flatMap((x) => people.filter((p) => x.speech_share[p] < 0.05).map((p) => ({ x, p })));
  const apLR = (p) => pap("lr_asd_talkset", p), apLight = (p) => pap("light_asd_talkset", p);
  const lrLo = Math.min(...mainPairs), lrHi = Math.max(...mainPairs);
  const mainMean = (key) => mean(S.flatMap((x) => people.filter((p) => x.speech_share[p] >= 0.05).map((p) => x.models[key][p].ap)));
  const LIGHT_MS = 25;  // Light-ASD, ms per face-frame on the same machine (tools/bench_asd.py)
  const mainList = S.flatMap((x) => people.filter((p) => x.speech_share[p] >= 0.05).map((p) => ({ x, p, face: x.models["lr_asd_talkset"][p].ap })));
  const worst = mainList.reduce((a, b) => (b.face < a.face ? b : a));
  const profileStory = worst.face < 0.7;   // a main speaker the face network clearly misses
  const frontalHi = Math.max(...mainList.map((m) => m.face));
  const fusionWins = hasMics ? S.flatMap((x) => people.map((p) => x.models["lr_asd_talkset+mics"][p].ap > Math.max(x.models["lr_asd_talkset"][p].ap, x.models["mics"][p].ap))).filter(Boolean).length : 0;
  const tol = (t, m) => mean(S.map((x) => x.cut_tolerance.find((r) => r.tolerance === t)[m]));

  // ================================================================ 1 title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "Title", sectionTitle: "Introduction" });
  s.addText("ASD-DIRECTOR", { placeholder: "title" });
  s.addText("Active speaker detection that cuts multi-camera recordings by itself", { placeholder: "body" });
  s.addText([
    { text: "Alperan Uzuner  ·  152120191014", options: { breakLine: true, color: C.background2 } },
    { text: "Emir Kayır  ·  152120211083", options: { breakLine: true, color: C.background2 } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "Introduction to Deep Learning  ·  Assoc. Prof. Dr. Şahin Işık", options: { breakLine: true } },
    { text: "Eskişehir Osmangazi University, Computer Engineering", options: { breakLine: true } },
    { text: "24 December 2026" },
  ], { placeholder: "meta" });
  {
    const im = pngSize(IMG("desk.png")), w = 6.15, h = (w * im.h) / im.w, x = W - M - w, y = 1.55;
    card(s, x - 0.06, y - 0.06, w + 0.12, h + 0.12, "screenshot frame", { rectRadius: 0.08, line: { color: C.accent5, width: 0.75 } });
    s.addImage({ path: IMG("desk.png"), x, y, w, h, altText: "The ASD-Director desk: program view, camera tiles with speaking probabilities, timeline", objectName: "desk screenshot" });
    txt(s, "Our interface, the desk, on AMI meeting IS1009b", { x, y: y + h + 0.18, w, h: 0.3, fontSize: 11, color: C.accent5, objectName: "screenshot caption" });
  }
  s.addNotes(
    "Hello, we are Alperan Uzuner and Emir Kayır. Our project is ASD-Director: a system that watches every camera of a recording, " +
    "detects who is speaking with a deep network, and produces the edit automatically. On the right is the interface we built; " +
    "we will show it live at the end."
  );

  // ================================================================ 2 problem
  s = content("Introduction", "01  ·  THE PROBLEM", "Every multi-camera recording needs one decision, again and again: which camera is on air");
  {
    const tiles = [["Close1", "Close-up A"], ["Close2", "Close-up B"], ["Close3", "Close-up C"], ["Close4", "Close-up D"], ["C", "Room view"]];
    const tw = 1.62, th = tw * 288 / 352, gap = 0.14, y = 2.1;
    tiles.forEach(([cam, label], i) => {
      const x = M + i * (tw + gap);
      const on = cam === "Close4";
      if (on) s.addShape(pres.shapes.RECTANGLE, { x: x - 0.05, y: y - 0.05, w: tw + 0.1, h: th + 0.1, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: "tally frame" });
      s.addImage({ path: IMG(`f133_${cam}.jpg`), x, y, w: tw, h: th, altText: `${label} camera frame`, objectName: `camera ${cam}` });
      s.addShape(pres.shapes.OVAL, { x, y: y + th + 0.16, w: 0.12, h: 0.12, fill: { color: camColorFor(cam) }, line: { color: camColorFor(cam) }, objectName: `camera ${cam} colour` });
      txt(s, on ? label + "  ·  on air" : label, { x: x + 0.2, y: y + th + 0.09, w: tw, h: 0.26, fontSize: 11, color: on ? C.accent1 : C.accent5, bold: on, objectName: `camera ${cam} label` });
    });
    const x0 = M, x1 = M + 5 * tw + 4 * gap, ty = 4.35, tlen = main.minutes * 60;
    txt(s, `The program: reference cut of the whole ${Math.round(main.minutes)}-minute meeting, coloured by camera`, { x: x0, y: ty - 0.42, w: x1 - x0, h: 0.3, fontSize: 12, color: C.accent5, objectName: "timeline label" });
    main.reference_shots.forEach(([cam, a, b], i) => {
      s.addShape(pres.shapes.RECTANGLE, { x: x0 + (a / tlen) * (x1 - x0), y: ty, w: Math.max(0.01, ((b - a) / tlen) * (x1 - x0)), h: 0.55, fill: { color: camColorFor(cam) }, line: { color: C.text1, width: 0.5 }, objectName: `shot ${i + 1}` });
    });
    txt(s, "0:00", { x: x0, y: ty + 0.62, w: 1, h: 0.25, fontSize: 10, color: C.accent5, objectName: "timeline start" });
    txt(s, `${Math.round(main.minutes)}:00`, { x: x1 - 1, y: ty + 0.62, w: 1, h: 0.25, fontSize: 10, color: C.accent5, align: "right", objectName: "timeline end" });
    txt(s, "Today an editor makes each of these cuts by hand, watching every camera at once. We want the computer to do it, the way an editor would.",
      { x: x0, y: 5.55, w: x1 - x0, h: 0.75, fontSize: 15, objectName: "problem statement" });
    const rx = 10.05, rw = W - M - rx;
    stat(s, rx, 1.95, rw, fix(refCpm, 1), S.length > 1 ? `cuts per minute in the reference cut (mean of ${S.length} meetings)` : "cuts per minute in the reference cut of a 4-person meeting", C.background2, "reference cut rate");
    stat(s, rx, 3.55, rw, fix(naiveCpm, 0), "cuts per minute " + naiveText, C.accent1, "naive cut rate");
    stat(s, rx, 5.15, rw, fix(ourCpm, 1), "cuts per minute from ASD-Director with editing rules", C.accent2, "our cut rate");
  }
  s.addNotes(
    "Podcasts, meetings and interviews are recorded with one camera per person plus a wide shot. The edit is mostly one question: who is speaking, " +
    "so whose camera should be on air. The bar is a real edit of a 13-minute meeting, one colour per camera. " +
    `The reference cut changes camera about ${fix(refCpm, 1)} times per minute. A switcher that ${hasMics ? "follows the loudest microphone" : "cuts to whoever looks most likely to speak"} in every single frame ` +
    `gives ${fix(naiveCpm, 0)} cuts per minute, because every pause, laugh and short 'yeah' becomes a cut. With editing rules our system stays at ${fix(ourCpm, 1)}.`
  );

  // ================================================================ 3 model
  pres.addSection({ title: "Method" });
  s = content("Method", "02  ·  ACTIVE SPEAKER DETECTION", "A 0.84 M-parameter audio-visual network decides, frame by frame, whether a face is speaking");
  {
    const lab = (t, x, y, w) => txt(s, t, { x, y, w, h: 0.28, fontSize: 11, color: C.accent5, objectName: "label " + t });
    const box = (x, y, w, h, t, sub, name, o = {}, dark = false) => {
      card(s, x, y, w, h, name, Object.assign({ rectRadius: 0.1 }, o));
      txt(s, [{ text: t, options: { bold: true, fontSize: 15, breakLine: true, color: dark ? C.text1 : C.background2 } }, { text: sub, options: { fontSize: 11, color: dark ? C.text1 : C.accent5 } }],
        { x: x + 0.15, y, w: w - 0.3, h, valign: "middle", objectName: name + " text" });
    };
    const arrow = (x, y, w, name) => s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color: C.accent5, width: 1.5, endArrowType: "triangle" }, objectName: name });
    const iw = 3.3, ih = iw * 224 / 1424;
    lab("Face track  ·  112 × 112 grey  ·  25 fps", M, 2.05, iw);
    s.addImage({ path: IMG("face_strip.png"), x: M, y: 2.4, w: iw, h: ih, altText: "Six grey face crops of one speaker", objectName: "face crops" });
    lab("Audio  ·  13 MFCC  ·  100 frames per second", M, 3.55, iw);
    s.addImage({ path: IMG("mfcc.png"), x: M, y: 3.9, w: iw, h: ih, altText: "MFCC features of one second of audio", objectName: "mfcc" });
    const bx = M + iw + 0.45, bw = 2.05;
    box(bx, 2.22, bw, 0.88, "Visual encoder", "(2+1)D convolutions", "visual encoder");
    box(bx, 3.72, bw, 0.88, "Audio encoder", "1D convolutions", "audio encoder");
    arrow(M + iw + 0.08, 2.66, 0.3, "arrow faces");
    arrow(M + iw + 0.08, 4.16, 0.3, "arrow audio");
    const fx = bx + bw + 0.45, fw = 1.95;
    box(fx, 2.9, fw, 1.0, "Fusion + GRU", "temporal context", "fusion", { line: { color: C.accent1, width: 1.5 } });
    s.addShape(pres.shapes.LINE, { x: bx + bw + 0.05, y: 2.66, w: 0.35, h: 0.5, line: { color: C.accent5, width: 1.5, endArrowType: "triangle" }, objectName: "visual to fusion" });
    s.addShape(pres.shapes.LINE, { x: bx + bw + 0.05, y: 3.66, w: 0.35, h: 0.5, flipV: true, line: { color: C.accent5, width: 1.5, endArrowType: "triangle" }, objectName: "audio to fusion" });
    s.addShape(pres.shapes.LINE, { x: fx + fw / 2, y: 3.95, w: 0, h: 0.5, line: { color: C.accent5, width: 1.5, endArrowType: "triangle" }, objectName: "fusion to output" });
    box(fx, 4.5, fw, 0.8, "P(speaking)", "per face, per frame", "output", { fill: { color: C.accent2 }, line: { color: C.accent2 } }, true);
    txt(s, "A person's score is the highest score of their face over all cameras that show them. When every person wears a headset, its level can be mixed in (60 % face, 40 % mic).",
      { x: M, y: 5.7, w: fx + fw - M, h: 0.7, fontSize: 13, color: C.background2, objectName: "fusion note" });
    const rx = 9.45, rw = W - M - rx;
    stat(s, rx, 1.95, rw, "94.5 %", "mAP of LR-ASD on AVA-ActiveSpeaker; best published result is 95.6 %", C.background2, "ava map");
    stat(s, rx, 3.45, rw, "0.84 M", "parameters; Light-ASD (1.0 M), its predecessor, is our second model", C.background2, "params");
    stat(s, rx, 4.95, rw, "0 frames", "of AMI used for training: pretrained TalkSet weights, every result is zero-shot", C.accent2, "zero shot");
    sources(s, "Liao et al., Light-ASD, CVPR 2023; Liao et al., LR-ASD, IJCV 2025; Xiao et al., D²Stream, 2025 (arXiv 2512.19130)");
  }
  s.addNotes(
    "The deep learning core is active speaker detection. For every tracked face the network gets a sequence of grey 112 by 112 face crops and the MFCC features " +
    "of the audio. A visual encoder with (2+1)D convolutions and an audio encoder with 1D convolutions are fused and passed through a GRU, which gives a " +
    "speaking probability for every frame. We use LR-ASD, 0.84 million parameters, 94.5 percent mAP on AVA-ActiveSpeaker, and compare it with Light-ASD. " +
    "We did not train on AMI at all, so all results are zero-shot."
  );

  // ================================================================ 4 pipeline
  s = content("Method", "03  ·  SYSTEM", "Six stages turn raw camera files into a timeline that DaVinci Resolve opens");
  {
    const stages = [
      ["Sync", "GCC-PHAT on the audio finds each camera's offset to the master track"],
      ["Faces", "YuNet detects faces; a Hungarian IoU tracker links them into tracks"],
      ["Speaker scores", "LR-ASD gives P(speaking) for every face in every frame"],
      ["People", "Tracks become people; the score is fused with each person's headset"],
      ["Director", "Rules or Viterbi choose the camera for every frame"],
      ["Export", "EDL, OpenTimelineIO and shot list for Resolve / Premiere, plus the desk"],
    ];
    const cw = (CW - 2 * 0.28) / 3, ch = 1.95;
    stages.forEach(([head, body], i) => {
      const col = i % 3, row = Math.floor(i / 3), x = M + col * (cw + 0.28), y = 2.05 + row * (ch + 0.25);
      const dl = i === 2;
      card(s, x, y, cw, ch, `stage ${i + 1}`, dl ? { line: { color: C.accent1, width: 1.75 } } : {});
      badge(s, x + 0.25, y + 0.25, 0.5, String(i + 1), dl ? C.accent1 : C.background2, `stage ${i + 1} number`);
      txt(s, head, { x: x + 0.95, y: y + 0.25, w: cw - 1.2, h: 0.5, fontSize: 20, bold: true, valign: "middle", objectName: `stage ${i + 1} title` });
      if (dl) txt(s, "DEEP NETWORK", { x: x + cw - 1.65, y: y + 0.12, w: 1.45, h: 0.25, fontSize: 9, bold: true, charSpacing: 1, color: C.accent1, align: "right", objectName: "deep network tag" });
      txt(s, body, { x: x + 0.25, y: y + 0.95, w: cw - 0.5, h: 0.85, fontSize: 14, color: C.background2, objectName: `stage ${i + 1} text` });
    });
    txt(s, `On a laptop CPU (2 cores, no GPU) LR-ASD needs about ${ASD_MS} ms per face-frame. Stages 1–4 run once and are cached, so a new director setting re-cuts the whole meeting in about 0.1 s.`,
      { x: M, y: 6.35, w: CW, h: 0.3, fontSize: 12, color: C.accent5, objectName: "speed note" });
  }
  s.addNotes(
    "The system has six stages. Only stage three is a learned network; the others are classic signal processing and algorithms, which keeps the edit explainable. " +
    "The heavy analysis runs once and is cached; after that, changing any editing rule recomputes the cut in about a tenth of a second, which you will see in the demo."
  );

  // ================================================================ 5 director
  s = content("Method", "04  ·  DIRECTOR", "Two directors turn speaking probabilities into cuts");
  {
    const ch = 2.55, cw = (CW - 0.3) / 2;
    card(s, M, 2.05, cw, ch, "rules card");
    txt(s, "Rules  ·  editing conventions", { x: M + 0.3, y: 2.25, w: cw - 0.6, h: 0.4, fontSize: 18, bold: true, objectName: "rules title" });
    txt(s, [
      { text: "Speaking above 0.6, silent below 0.4 (hysteresis)", options: { bullet: true, breakLine: true } },
      { text: "Speech shorter than 0.8 s never causes a cut", options: { bullet: true, breakLine: true } },
      { text: "One speaker → their close-up; two → room view", options: { bullet: true, breakLine: true } },
      { text: "4 s of silence → room view; no shot under 2 s", options: { bullet: true } },
    ], { x: M + 0.3, y: 2.75, w: cw - 0.6, h: 1.75, fontSize: 14, paraSpaceAfter: 5, objectName: "rules list" });
    const vx = M + cw + 0.3;
    card(s, vx, 2.05, cw, ch, "viterbi card");
    txt(s, "Viterbi  ·  best sequence", { x: vx + 0.3, y: 2.25, w: cw - 0.6, h: 0.4, fontSize: 18, bold: true, objectName: "viterbi title" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: vx + 0.3, y: 2.78, w: cw - 0.6, h: 0.62, rectRadius: 0.08, fill: { color: C.text1 }, line: { color: C.accent5, width: 0.75 }, objectName: "objective box" });
    txt(s, [{ text: "max  Σ" }, { text: "t", options: { subscript: true } }, { text: " U(camera" }, { text: "t", options: { subscript: true } }, { text: ")  −  λ · (number of cuts)" }],
      { x: vx + 0.3, y: 2.78, w: cw - 0.6, h: 0.62, fontSize: 17, bold: true, align: "center", valign: "middle", objectName: "objective" });
    txt(s, [
      { text: "U = speaking probability of whoever the camera shows", options: { bullet: true, breakLine: true } },
      { text: "λ = 0.6 s of confident speech per cut; solved exactly by dynamic programming", options: { bullet: true } },
    ], { x: vx + 0.3, y: 3.55, w: cw - 0.6, h: 0.95, fontSize: 14, paraSpaceAfter: 5, objectName: "viterbi list" });
    const tl = IMG("timeline.png");
    if (fs.existsSync(tl)) {
      const im = pngSize(tl), w = CW, h = Math.min(1.75, (w * im.h) / im.w), ww = (h * im.w) / im.h;
      s.addImage({ path: tl, x: M, y: 4.85, w: ww, h, altText: "Timeline: automatic cut, reference cut and speaking probability per person", objectName: "timeline crop" });
      txt(s, "One minute of the desk timeline: automatic cut, reference cut, and each person's speaking probability with their true speech below it",
        { x: M, y: 4.85 + h + 0.08, w: CW, h: 0.28, fontSize: 11, color: C.accent5, objectName: "timeline caption" });
    }
  }
  s.addNotes(
    "Both directors read the same per-person probabilities. The rule director writes down what editors do: ignore short backchannels, keep shots at least two seconds, " +
    "go wide when two people talk at once. The Viterbi director treats editing as an optimisation: it chooses the camera sequence with the most confident speech on screen, " +
    "paying a fixed price for every cut, and dynamic programming finds the exact best sequence."
  );

  // ================================================================ 6 data
  pres.addSection({ title: "Evaluation" });
  s = content("Evaluation", "05  ·  DATA AND METRICS", hasMics ? "AMI Meeting Corpus: every camera, every headset and who spoke when" : "AMI Meeting Corpus: a camera on every face, a room view, and who spoke when");
  {
    const y = 2.05, bw = 3.55, bh = bw * 288 / 352, sw = 1.72, sh = sw * 288 / 352, g = 0.11;
    s.addImage({ path: IMG("f133_C.jpg"), x: M, y, w: bw, h: bh, altText: "Room view camera", objectName: "room view" });
    ["Close1", "Close2", "Close3", "Close4"].forEach((cam, i) => {
      const x = M + bw + g + (i % 2) * (sw + g), yy = y + Math.floor(i / 2) * (sh + g);
      s.addImage({ path: IMG(`f133_${cam}.jpg`), x, y: yy, w: sw, h: sh, altText: `${cam} close-up camera`, objectName: `closeup ${cam}` });
    });
    const by = y + bh + 0.22, gx = M + bw + g + 2 * sw + g;
    const chips = [[I.cam, "4 close-ups + room view, 25 fps"],
      ...(S.length > 1 ? [[I.filmL, `Meetings ${S.map((x) => x.session).join(", ")}${S.some((x) => x.session.startsWith("ES")) && S.some((x) => x.session.startsWith("IS")) ? " (two rooms)" : ""}`]] : []),
      [I.mic, hasMics ? "1 headset per person, 16 kHz" : "Audio: a headset that hears the whole table, 16 kHz"],
      [I.users, "4 people in a design meeting (role-play)"]];
    chips.forEach(([ic, t], i) => {
      s.addImage({ data: ic, x: M, y: by + i * 0.38, w: 0.22, h: 0.22, objectName: `fact icon ${i + 1}` });
      txt(s, t, { x: M + 0.35, y: by + i * 0.38 - 0.03, w: gx - M - 0.35, h: 0.3, fontSize: 13, objectName: `fact ${i + 1}` });
    });
    const rx = 8.35, rw = W - M - rx;
    txt(s, [
      { text: String(S.length), options: { fontSize: 36, bold: true, fontFace: "+mj-lt" } },
      { text: S.length === 1 ? " meeting   " : " meetings   ", options: { fontSize: 13, color: C.accent5 } },
      { text: fix(totalMin, 0), options: { fontSize: 36, bold: true, fontFace: "+mj-lt" } },
      { text: " min   ", options: { fontSize: 13, color: C.accent5 } },
      { text: (Math.round(totalMin * 60 * 25 * 4 / 1000)).toString() + "k", options: { fontSize: 36, bold: true, fontFace: "+mj-lt" } },
      { text: " close-up frames", options: { fontSize: 13, color: C.accent5 } },
    ], { x: rx, y: 1.95, w: rw, h: 0.75, valign: "bottom", objectName: "data size" });
    const items = [
      ["Ground truth", "manual word timings → who speaks in every frame"],
      ["Reference cut", "our rule director on the true speech: the cut a perfect detector would give"],
      ["Metrics", "average precision per person; frame agreement and cut F1 (±0.5 s) with the reference; cuts per minute; speaker on screen"],
    ];
    let yy = 2.95;
    items.forEach(([h, b], i) => {
      txt(s, h, { x: rx, y: yy, w: rw, h: 0.3, fontSize: 14, bold: true, objectName: `item ${i + 1} title` });
      const lines = Math.ceil(b.length / 44);
      txt(s, b, { x: rx, y: yy + 0.32, w: rw, h: 0.25 * lines + 0.05, fontSize: 13, color: C.accent5, objectName: `item ${i + 1} text` });
      yy += 0.32 + 0.25 * lines + 0.3;
    });
    sources(s, "Carletta et al., The AMI Meeting Corpus, MLMI 2005; data licence CC BY 4.0, groups.inf.ed.ac.uk/ami");
  }
  s.addNotes(
    "For evaluation we needed raw camera files, separate microphones and labels of who speaks when. The AMI Meeting Corpus has exactly that: four-person meetings with a close-up camera " +
    "and a headset for every person, room cameras, and manual word timings. From the word timings we know who speaks in every frame. " +
    "Because AMI has no edited version, our reference cut is the rule director run on the true speech, so any difference comes from detection errors."
  );

  // ================================================================ 7 results: detection
  s = content("Evaluation", "06  ·  RESULTS  ·  DETECTION",
    profileStory && hasMics
      ? `Zero-shot face scores are strong on frontal faces and weak on profiles; with the headsets, mean AP reaches ${pct(ap("lr_asd_talkset+mics"), 0)}\u00A0%`
      : `LR-ASD finds the main speakers with ${pct(lrLo, 0)} to ${pct(lrHi, 0)}\u00A0% average precision, without any training on AMI`);
  {
    // one meeting: one group per participant; several meetings: one group per meeting
    const single = S.length === 1;
    const cats = single ? people.map((p) => p + (main.roles && main.roles[p] ? " · " + main.roles[p] : "")).concat(["Mean"])
                        : S.map((x) => x.session).concat(["Mean"]);
    const vals = (key) => (single ? people.map((p) => pap(key, p)) : S.map((x) => x.models[key].mean_ap)).concat([ap(key)]).map((v) => +(100 * v).toFixed(1));
    const series = [];
    const colors = [];
    if (hasMics) { series.push({ name: "Headsets only", labels: cats, values: vals("mics") }); colors.push("3A3A3A"); }
    series.push({ name: "Light-ASD", labels: cats, values: vals("light_asd_talkset") }); colors.push("6E6E6E");
    series.push({ name: "LR-ASD", labels: cats, values: vals("lr_asd_talkset") }); colors.push("EDEDED");
    if (hasMics) { series.push({ name: "LR-ASD + headsets", labels: cats, values: vals("lr_asd_talkset+mics") }); colors.push("46B98C"); }
    s.addChart(pres.charts.BAR, series, {
      x: M, y: 2.0, w: 7.7, h: 4.4, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, barOverlapPct: -8,
      chartColors: colors, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", dataLabelFontSize: 11, dataLabelColor: "EDEDED", dataLabelFontFace: "+mn-lt",
      catAxisLabelFontSize: 12, catAxisLabelColor: "EDEDED", catAxisLabelFontFace: "+mn-lt", catAxisLineShow: false,
      valAxisLabelFontSize: 10, valAxisLabelColor: "9A9A9A", valAxisLabelFontFace: "+mn-lt", valAxisLineShow: false,
      valGridLine: { color: "2A2A2A", size: 0.5 }, catGridLine: { style: "none" },
      showLegend: true, legendPos: "t", legendFontSize: 11, legendColor: "EDEDED", legendFontFace: "+mn-lt",
      showTitle: false, objectName: "ap chart",
    });
    const rareNote = hasMics && rarePairs.length ? `. ${rarePairs.map(({ x, p }) => `${p}${single ? "" : " in " + x.session} (${pct(x.speech_share[p], 1)} %)`).join(" and ")} rarely speak: their AP is not reliable` : "";
    txt(s, `AP (%) ${single ? "per participant" : "per meeting, mean over its participants"}; both networks score the same face tracks${rareNote}`,
      { x: M, y: 6.5, w: 7.7, h: 0.42, fontSize: 10, color: C.accent5, objectName: "chart note" });
    const rx = 8.85, rw = W - M - rx;
    stat(s, rx, 1.95, rw, `${fix(LIGHT_MS / ASD_MS, 0)}× faster`, `LR-ASD (${ASD_MS} ms per face-frame) than Light-ASD (${LIGHT_MS} ms), at about the same AP on the main speakers (${pct(mainMean("lr_asd_talkset"))} vs ${pct(mainMean("light_asd_talkset"))} %)`, C.accent2, "model speed");
    if (hasMics && profileStory) {
      const wf = worst.x.models["lr_asd_talkset+mics"][worst.p].ap;
      stat(s, rx, 3.55, rw, `${pct(worst.face, 0)} → ${pct(wf, 0)}\u00A0%`, `AP of ${worst.p} in ${worst.x.session}, whose face is often turned away, without → with the headsets`, C.accent1, "profile case");
    } else if (hasMics) {
      stat(s, rx, 3.55, rw, `+${pct(ap("lr_asd_talkset+mics") - ap("lr_asd_talkset"), 1)}`, "points of mean AP from fusing the faces with the headsets (60 % face, 40 % mic)", C.background2, "fusion gain");
    } else if (rarePairs.length) {
      const { x, p } = rarePairs[0];
      stat(s, rx, 3.55, rw, `${pct(x.speech_share[p], 1)}\u00A0%`, `of ${x.session} is speech of ${p}: ${fix(x.speech_share[p] * x.minutes * 60, 0)} s in total, too rare for a stable AP`, C.background2, "rare speaker");
    }
    if (hasMics && profileStory) stat(s, rx, 5.15, rw, `+${pct(ap("lr_asd_talkset+mics") - ap("lr_asd_talkset"), 1)}`, "points of mean AP from fusing faces and headsets (60 % face, 40 % mic)", C.accent2, "fusion gain");
    else if (hasMics) stat(s, rx, 5.15, rw, `${fusionWins} of ${S.length * people.length}`, "participants for whom faces + headsets beat both faces alone and headsets alone", C.background2, "fusion wins");
    else stat(s, rx, 5.15, rw, `${ASD_MS} ms`, "per face-frame for LR-ASD on a 2-core laptop CPU", C.background2, "speed");
  }
  s.addNotes(
    "First the detector itself. Average precision measures how well the speaking probability separates speaking from silent frames, for every person. " +
    "Both networks score exactly the same face tracks. On the three main speakers they are within about one point of each other, but LR-ASD is smaller and twice as fast. " +
    "Person B speaks in less than one percent of the meeting, so B's average precision is dominated by a few false alarms and is not a reliable number."
  );

  // ================================================================ 8 results: cut
  s = content("Evaluation", "07  ·  RESULTS  ·  THE CUT",
    hasMics ? `Faces and headsets together pick the reference camera in ${pct(dmean(MS, "rules", "agreement"), 0)}\u00A0% of frames, at an editor's pace`
            : `The automatic cut shows the same camera as the reference in ${pct(dmean(MS, "rules", "agreement"), 0)}\u00A0% of frames, at an editor's pace`);
  {
    const src = MS, srcLabel = hasMics ? "Faces + mics" : "Faces";
    const rows = hasMics ? [
      ["Loudest mic, no rules", "mics", "argmax"],
      ["Mics + rules", "mics", "rules"],
      ["Faces + rules", "faces", "rules"],
      ["Faces + mics + rules", src, "rules"],
      ["Faces + mics + Viterbi", src, "viterbi"],
      ["Always the room view", "none", "always_wide"],
    ] : [
      ["Highest score every frame, no rules", src, "argmax"],
      [`${srcLabel} + rules`, src, "rules"],
      [`${srcLabel} + Viterbi`, src, "viterbi"],
      ["Always the room view", "none", "always_wide"],
    ];
    const hdr = ["Director", "Agreement", "Cut F1", "Cuts / min", "Speaker in close-up"].map((t, i) => ({
      text: t, options: { bold: true, color: H.accent5, fill: { color: H.dk1 }, align: i ? "right" : "left", fontSize: 12 },
    }));
    const body = rows.map(([label, sr, m]) => {
      const hl = sr === src && m === "rules";
      const o = { color: hl ? H.lt1 : H.lt2, bold: hl, fill: { color: hl ? "1F3A2E" : H.dk2 } };
      const r = (t) => ({ text: t, options: Object.assign({ align: "right" }, o) });
      return [{ text: label, options: o }, r(pct(dmean(sr, m, "agreement")) + " %"), r(fix(dmean(sr, m, "cut_f1"), 2)),
        r(fix(dmean(sr, m, "cuts_per_min"), 1)), r(pct(dmean(sr, m, "speaker_closeup")) + " %")];
    });
    const ref = { color: H.accent5, fill: { color: H.dk1 }, italic: true };
    const rr = (t) => ({ text: t, options: Object.assign({ align: "right" }, ref) });
    body.push([{ text: "Reference (true speech)", options: ref }, rr("100 %"), rr("1.00"), rr(fix(refCpm, 1)), rr(pct(refMean("speaker_closeup")) + " %")]);
    const RH = body.length > 6 ? 0.47 : 0.52;
    s.addTable([hdr, ...body], {
      x: M, y: 2.05, w: 8.3, colW: [3.05, 1.2, 1.0, 1.15, 1.9], fontSize: 14, fontFace: "Arial", color: H.lt2,
      border: { type: "solid", pt: 1, color: H.dk1 }, rowH: RH, valign: "middle", margin: [0, 0.12, 0, 0.12], objectName: "director table",
    });
    txt(s, "Agreement: share of frames with the reference camera. Cut F1: a cut counts if a reference cut is within ±0.5 s. Close-up: share of single-speaker time on the speaker's own close-up.",
      { x: M, y: 2.05 + RH * (body.length + 1) + 0.1, w: 8.3, h: 0.5, fontSize: 11, color: C.accent5, objectName: "table note" });
    const rx = 9.35, rw = W - M - rx;
    stat(s, rx, 1.95, rw, fix(naiveCpm / ourCpm, 0) + "×", `fewer cuts than ${hasMics ? "following the loudest microphone" : "\"highest score every frame\""}, and ${pct(dmean(src, "rules", "agreement") - dmean(NAIVE[0], NAIVE[1], "agreement"), 0)} points more agreement`, C.accent2, "fewer cuts");
    if (hasMics) {
      stat(s, rx, 3.55, rw, `+${pct(dmean("fused", "rules", "agreement") - dmean("faces", "rules", "agreement"), 0)} / +${pct(dmean("fused", "rules", "agreement") - dmean("mics", "rules", "agreement"), 0)}`,
        "points of agreement from fusing, over faces alone / mics alone: the two kinds of evidence fail in different places", C.background2, "fusion");
    } else {
      stat(s, rx, 3.55, rw, pct(dmean(src, "viterbi", "speaker_closeup"), 0) + " %", `speaker close-up with Viterbi, at only ${fix(dmean(src, "viterbi", "cuts_per_min"), 1)} cuts/min: calmer, but misses short turns`, C.background2, "viterbi");
    }
    stat(s, rx, 5.15, rw, fix(tol(1.0, "rules"), 2), `cut F1 within ±1 s (${fix(tol(0.5, "rules"), 2)} within ±0.5 s): most cut points are off by less than a second`, C.background2, "tolerance");
  }
  s.addNotes(
    "Now the edit. Agreement is the share of frames where our camera equals the reference camera; cut F1 checks whether cuts happen at the same moment. " +
    `${hasMics ? "Following the loudest microphone" : "Cutting to the highest score"} in every frame gives a nervous edit with ${fix(naiveCpm, 0)} cuts per minute. The editing rules bring it to an editor's pace. ` +
    (hasMics ? "Faces alone and microphones alone each make different mistakes: microphones hear crosstalk and laughter, faces miss turned heads; together they are best. " : "") +
    "Viterbi gives the calmest edit and the highest close-up share, but it skips short speaker turns."
  );

  // ================================================================ 9 the desk
  pres.addSection({ title: "Demo" });
  s = content("Demo", "08  ·  THE DESK", "The desk: watch the detector, change the director, export the edit");
  {
    const im = pngSize(IMG("desk.png")), h = 4.62, w = (h * im.w) / im.h, x = M, y = 2.0;
    s.addImage({ path: IMG("desk.png"), x, y, w, h, altText: "The ASD-Director desk", objectName: "desk screenshot" });
    const marks = [
      [0.335, 0.175, "Program view with the red on-air tally and the speaker's name"],
      [0.47, 0.62, "Every camera with face boxes and live P(speaking)"],
      [0.5, 0.86, "Timeline: automatic cut, reference cut, one lane per person"],
      [0.985, 0.43, "Director settings: rules or Viterbi; every change re-cuts in 0.1 s"],
      [0.965, 0.095, "Export EDL / OTIO for DaVinci Resolve and Premiere"],
    ];
    const rx = x + w + 0.35, rw = W - M - rx;
    marks.forEach(([fx, fy, t], i) => {
      badge(s, x + fx * w - 0.17, y + fy * h - 0.17, 0.34, String(i + 1), C.accent1, `marker ${i + 1}`, C.lt1);
      badge(s, rx, 2.05 + i * 0.9, 0.34, String(i + 1), C.accent1, `legend ${i + 1}`, C.lt1);
      txt(s, t, { x: rx + 0.5, y: 2.0 + i * 0.9, w: rw - 0.5, h: 0.8, fontSize: 13, objectName: `legend ${i + 1} text` });
    });
  }
  s.addNotes(
    "We built a local interface in the style of a video editing desk. It runs in the browser on our laptop. The program view plays the automatic cut; " +
    "every camera shows its face boxes and speaking probability; the timeline compares the automatic cut with the reference; on the right, every rule of the director " +
    "is a slider, and the cut is recomputed instantly. The result exports to DaVinci Resolve."
  );

  // ================================================================ 10 demo
  s = content("Demo", "09  ·  DEMO", "Four cameras in, a finished edit out");
  {
    const vh = 4.5, vw = vh * 1440 / 900, x = M, y = 1.95;
    const demo = IMG("demo.mp4"), cover = IMG("demo_cover.png");
    const coverData = "data:image/png;base64," + fs.readFileSync(fs.existsSync(cover) ? cover : IMG("desk.png")).toString("base64");
    if (fs.existsSync(demo)) s.addMedia({ type: "video", path: demo, cover: coverData, x, y, w: vw, h: vh, objectName: "demo video" });
    else s.addImage({ path: IMG("desk.png"), x, y, w: vw, h: vh, objectName: "demo placeholder" });
    txt(s, "Recorded demo (in class we run it live)", { x, y: y + vh + 0.1, w: vw, h: 0.28, fontSize: 11, color: C.accent5, objectName: "demo caption" });
    const rx = x + vw + 0.45, rw = W - M - rx;
    txt(s, "Takeaways", { x: rx, y: 2.0, w: rw, h: 0.4, fontSize: 18, bold: true, objectName: "takeaways title" });
    txt(s, [
      { text: profileStory && hasMics
          ? `Zero-shot LR-ASD reaches up to ${pct(frontalHi, 0)}\u00A0% AP on frontal faces; with headsets the mean is ${pct(ap("lr_asd_talkset+mics"), 0)}\u00A0%`
          : `A 0.84 M-parameter network finds the main speakers with ${pct(lrLo, 0)} to ${pct(lrHi, 0)}\u00A0% AP, zero-shot`, options: { bullet: true, breakLine: true } },
      { text: hasMics ? `Faces + headsets beat either alone: ${pct(dmean(MS, "rules", "agreement"), 0)} % agreement with the reference cut` : `The automatic cut matches the reference in ${pct(dmean(MS, "rules", "agreement"), 0)} % of frames`, options: { bullet: true, breakLine: true } },
      { text: `Editing rules turn ${fix(naiveCpm, 0)} cuts/min into ${fix(ourCpm, 1)}, an editor's pace`, options: { bullet: true, breakLine: true } },
      { text: "Open source, runs offline on a laptop, exports to DaVinci Resolve", options: { bullet: true } },
    ], { x: rx, y: 2.5, w: rw, h: 2.6, fontSize: 14, paraSpaceAfter: 8, objectName: "takeaways" });
    card(s, rx, 5.25, rw, 1.0, "github card");
    s.addImage({ data: I.github, x: rx + 0.2, y: 5.5, w: 0.5, h: 0.5, objectName: "github icon" });
    txt(s, [{ text: "Code", options: { fontSize: 11, color: C.accent5, breakLine: true } }, { text: GITHUB, options: { fontSize: 12, bold: true, hyperlink: { url: "https://" + GITHUB } } }],
      { x: rx + 0.85, y: 5.25, w: rw - 0.9, h: 1.0, valign: "middle", objectName: "github link" });
  }
  s.addNotes(
    "Now the live demo: open the desk with 'asd-director ui', pick the meeting, play the program, switch to multiview, move the minimum shot slider and switch to Viterbi " +
    "to show the re-cut, then export the EDL. If the live demo fails, play the recorded video on this slide."
  );

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})();
