// সত্যযাচাই: ভিজ্যুয়াল টুলস — ফেস-মেশ (MediaPipe, ব্রাউজারে চলে), চার্ট, রং।
// ফেস-মেশ শুধু মুখ ট্র্যাক করে দেখায়; real/fake স্কোর আসে আমাদের সার্ভারের মডেল থেকে।
const MP = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10";
let FL = null, DU = null, landmarker = null;

export async function initMesh() {
  if (landmarker) return landmarker;
  const mp = await import(`${MP}/vision_bundle.mjs`);
  FL = mp.FaceLandmarker; DU = mp.DrawingUtils;
  const files = await mp.FilesetResolver.forVisionTasks(`${MP}/wasm`);
  const opts = d => ({
    baseOptions: {
      modelAssetPath: "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
      delegate: d },
    runningMode: "VIDEO", numFaces: 1 });
  try { landmarker = await FL.createFromOptions(files, opts("GPU")); }
  catch { landmarker = await FL.createFromOptions(files, opts("CPU")); }
  return landmarker;
}

export const TH = {audio: [.3, .5], video: [.5, .7]};       // engine/fuse.py-র সাথে মিল রাখুন
export const level = (s, th = TH.audio) => s == null ? -1 : s >= th[1] ? 2 : s >= th[0] ? 1 : 0;
export const color = (s, th = TH.audio) => ["#3a4560", "#22c55e", "#f59e0b", "#ef4444"][level(s, th) + 1];
export const vcolor = {fake: "#ef4444", suspicious: "#f59e0b", real: "#22c55e", unknown: "#3a4560"};
export const mmss = t => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

// ভিডিওর উপর ক্যানভাসে মেশ + বক্স + লেবেল আঁকা
let lastTs = -1;
export function drawFace(canvas, video, score, label, th = TH.video) {
  const ctx = canvas.getContext("2d");
  canvas.width = video.clientWidth; canvas.height = video.clientHeight;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!landmarker || video.readyState < 2) return false;
  let ts = performance.now(); if (ts <= lastTs) ts = lastTs + 1; lastTs = ts;
  const res = landmarker.detectForVideo(video, ts);
  const lm = res.faceLandmarks && res.faceLandmarks[0];
  if (!lm) return false;
  const c = color(score, th), W = canvas.width, H = canvas.height;
  const du = new DU(ctx);
  du.drawConnectors(lm, FL.FACE_LANDMARKS_TESSELATION, {color: c + "55", lineWidth: 0.6});
  du.drawConnectors(lm, FL.FACE_LANDMARKS_LIPS, {color: c, lineWidth: 1.5});
  du.drawConnectors(lm, FL.FACE_LANDMARKS_LEFT_EYE, {color: c, lineWidth: 1.5});
  du.drawConnectors(lm, FL.FACE_LANDMARKS_RIGHT_EYE, {color: c, lineWidth: 1.5});
  du.drawLandmarks(lm, {color: "#ffffffaa", radius: 0.6, lineWidth: 0});
  const xs = lm.map(p => p.x * W), ys = lm.map(p => p.y * H);
  const x0 = Math.min(...xs) - 12, y0 = Math.min(...ys) - 20, x1 = Math.max(...xs) + 12, y1 = Math.max(...ys) + 12;
  ctx.strokeStyle = c; ctx.lineWidth = 3; ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  ctx.font = "bold 15px sans-serif"; const tw = ctx.measureText(label).width + 14;
  ctx.fillStyle = c; ctx.fillRect(x0 - 1.5, y0 - 26, tw, 24);
  ctx.fillStyle = "#fff"; ctx.fillText(label, x0 + 6, y0 - 9);
  return true;
}

// স্কোর-বনাম-সময় লাইন চার্ট (series: [{name, color, pts:[[t,s],...]}])
export function drawChart(canvas, series, tMax, head = null) {
  const r = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  canvas.width = W * r; canvas.height = H * r;
  const ctx = canvas.getContext("2d"); ctx.scale(r, r); ctx.clearRect(0, 0, W, H);
  const pad = 26, X = t => pad + (W - pad - 8) * t / Math.max(tMax, 1e-6), Y = s => H - 18 - (H - 30) * s;
  ctx.font = "11px sans-serif"; ctx.fillStyle = "#8a95ad";
  [[.5, "#ef4444"], [.3, "#f59e0b"]].forEach(([v, c]) => {
    ctx.strokeStyle = c + "88"; ctx.setLineDash([4, 4]); ctx.beginPath();
    ctx.moveTo(pad, Y(v)); ctx.lineTo(W - 8, Y(v)); ctx.stroke(); ctx.fillText(v, 4, Y(v) + 4); });
  ctx.setLineDash([]); ctx.fillText("0", 12, Y(0) + 4); ctx.fillText("1", 12, Y(1) + 4);
  series.forEach(s => {
    ctx.strokeStyle = s.color; ctx.lineWidth = 2; ctx.beginPath(); let on = false;
    s.pts.forEach(([t, v]) => { if (v == null) { on = false; return; }
      on ? ctx.lineTo(X(t), Y(v)) : ctx.moveTo(X(t), Y(v)); on = true; });
    ctx.stroke(); });
  series.forEach((s, i) => { ctx.fillStyle = s.color; ctx.fillText("— " + s.name, pad + 6 + i * 110, 12); });
  if (head != null) { ctx.strokeStyle = "#fff"; ctx.beginPath(); ctx.moveTo(X(head), 4); ctx.lineTo(X(head), H - 18); ctx.stroke(); }
}

// অডিও ওয়েভফর্ম (envelope 0..1)
export function drawWave(canvas, env, segs, dur) {
  const r = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  canvas.width = W * r; canvas.height = H * r;
  const ctx = canvas.getContext("2d"); ctx.scale(r, r); ctx.clearRect(0, 0, W, H);
  (segs || []).forEach(g => { ctx.fillStyle = "#ef444433";
    ctx.fillRect(W * g.start / dur, 0, W * (g.end - g.start) / dur, H); });
  ctx.fillStyle = "#38bdf8"; const bw = W / env.length;
  env.forEach((v, i) => { const h = Math.max(1, v * (H - 6)); ctx.fillRect(i * bw, (H - h) / 2, Math.max(1, bw - .5), h); });
}
