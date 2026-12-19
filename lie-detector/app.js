// Tell: a for-fun face + voice stress reader.
// It measures real signals (blinks, gaze, lip press, brow, head motion,
// micro-expression flickers, voice pitch, pauses) and compares the test
// period with a calm baseline. The "deception probability" is a game score
// built from those changes: it is not a real lie detector.
import { FaceLandmarker } from './vendor/vision_bundle.mjs';

{
const $ = id => document.getElementById(id);
const video = $('video'), overlay = $('overlay'), octx = overlay.getContext('2d');
const mesh = $('mesh3d'), mctx = mesh.getContext('2d');
const wave = $('wave'), wctx = wave.getContext('2d');
const EDGES = FaceLandmarker.FACE_LANDMARKS_TESSELATION;

let landmarker = null, source = null, camStream = null;
let audioCtx = null, analyser = null, fileNode = null, micNode = null;
let phase = 'idle', phaseStart = 0, lastFrame = 0, lastVideoT = -1, lastTs = 0;
let lastLm = null, meshLm = null, lastBs = null, eyeClosed = false, lastShift = 0, lastMicro = 0;
let shown = 0, target = 0, noiseFloor = 0.01, lastVoiced = false, silentRun = 0;
let acc = { base: newAcc(), test: newAcc() };
const history = [];
const BASE_SECS = 5, MAX_TEST = 25, MIN_TEST = 3;

function newAcc() {
  return { time: 0, faceFrames: 0, blinks: 0, gaze: 0, shifts: 0, lip: 0, brow: 0, head: 0, micro: 0,
           audio: 0, voiced: 0, pauses: 0, pitch: [] };
}

// ---------- signal definitions ----------
const SIGNALS = [
  { key: 'blink', name: 'Blink rate', w: 1.0, face: true,
    val: a => a.time ? a.blinks / a.time * 60 : 0, fmt: v => `${v.toFixed(0)}/min`,
    score: (t, b) => (t - Math.max(b, 8)) / Math.max(b, 8) },
  { key: 'gaze', name: 'Gaze shifts', w: 0.9, face: true,
    val: a => a.time ? a.shifts / a.time * 60 : 0, fmt: v => `${v.toFixed(0)}/min`,
    score: (t, b) => (t - Math.max(b, 6)) / Math.max(b, 6) },
  { key: 'lip', name: 'Lip press', w: 0.8, face: true,
    val: a => a.faceFrames ? a.lip / a.faceFrames : 0, fmt: v => `${Math.round(v * 100)}`,
    score: (t, b) => (t - b) / 0.12 },
  { key: 'brow', name: 'Brow tension', w: 0.5, face: true,
    val: a => a.faceFrames ? a.brow / a.faceFrames : 0, fmt: v => `${Math.round(v * 100)}`,
    score: (t, b) => (t - b) / 0.12 },
  { key: 'micro', name: 'Micro-expressions', w: 0.7, face: true,
    val: a => a.time ? a.micro / a.time * 60 : 0, fmt: v => `${v.toFixed(0)}/min`,
    score: (t, b) => (t - b) / 12 },
  { key: 'head', name: 'Head motion', w: 0.6, face: true,
    val: a => a.faceFrames ? a.head / a.faceFrames * 1000 : 0, fmt: v => v.toFixed(1),
    score: (t, b) => (t - Math.max(b, 2)) / (Math.max(b, 2) * 1.5) },
  { key: 'pitch', name: 'Voice pitch', w: 1.0, voice: true,
    val: a => median(a.pitch), fmt: v => v ? `${v.toFixed(0)} Hz` : '–',
    score: (t, b) => (t && b) ? 12 * Math.log2(t / b) / 2 : 0 },
  { key: 'jitter', name: 'Pitch wobble', w: 0.5, voice: true,
    val: a => semitoneSpread(a.pitch), fmt: v => v ? `${v.toFixed(1)} st` : '–',
    score: (t, b) => (t && b) ? (t - b) / Math.max(b, 0.8) : 0 },
  { key: 'pause', name: 'Hesitations', w: 0.5, voice: true,
    val: a => a.time ? a.pauses / a.time * 60 : 0, fmt: v => `${v.toFixed(0)}/min`,
    score: (t, b) => (t - b) / 10 },
];

$('signals').innerHTML = SIGNALS.map(s =>
  `<tr><td>${s.name}</td><td><div class="bar"><b id="bar-${s.key}"></b></div></td><td id="val-${s.key}">–</td></tr>`).join('');

function median(arr) {
  if (arr.length < 5) return 0;
  const s = [...arr].sort((a, b) => a - b);
  return s[s.length >> 1];
}
function semitoneSpread(arr) {
  if (arr.length < 8) return 0;
  const med = median(arr);
  const st = arr.filter(f => f > med * 0.7 && f < med * 1.4).map(f => 12 * Math.log2(f / med));
  if (st.length < 5) return 0;
  const m = st.reduce((a, b) => a + b, 0) / st.length;
  return Math.sqrt(st.reduce((a, b) => a + (b - m) ** 2, 0) / st.length);
}
const clamp01 = x => Math.max(0, Math.min(1, x));

// ---------- loading the face model ----------
async function loadModel() {
  const fileset = {
    wasmLoaderPath: new URL('vendor/wasm/vision_wasm_internal.js', location.href).href,
    wasmBinaryPath: new URL('vendor/wasm/vision_wasm_internal.wasm', location.href).href,
  };
  const b64 = (await import('./models/face_model.js')).default;
  const model = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const opts = d => ({
    baseOptions: { modelAssetBuffer: model, delegate: d },
    runningMode: 'VIDEO', numFaces: 1, outputFaceBlendshapes: true,
  });
  try {
    try { landmarker = await FaceLandmarker.createFromOptions(fileset, opts('GPU')); }
    catch { landmarker = await FaceLandmarker.createFromOptions(fileset, opts('CPU')); }
    setPhaseText('<strong>Ready.</strong> Start the camera or upload a video, type the claim, then run the test.');
  } catch (e) {
    console.error(e);
    setPhaseText('<strong>Face tracking could not load here.</strong> Voice analysis still works.');
  }
}

// ---------- sources ----------
function ensureAudio() {
  if (!audioCtx) {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 2048;
    // keep the analyser pulled by the graph without making it audible
    const mute = audioCtx.createGain();
    mute.gain.value = 0;
    analyser.connect(mute).connect(audioCtx.destination);
  }
  audioCtx.resume?.();
}

const BLOCKED = 'Live camera is blocked here. Tap Record video to film yourself with your phone or webcam, then run the test on the clip. For live mode, open the app on its own site (see the link under the app).';
$('camBtn').addEventListener('click', async () => {
  msg('');
  if (!navigator.mediaDevices?.getUserMedia) return msg(BLOCKED);
  ensureAudio();
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: true }); }
  catch {
    try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } }); msg('Microphone not available: voice signals are off.'); }
    catch { return msg(window.top !== window ? BLOCKED : 'Camera access was blocked. Allow the camera for this site in your browser settings, or use Record video.'); }
  }
  stopCam();
  camStream = stream;
  video.removeAttribute('src');
  video.srcObject = stream;
  video.muted = true;
  video.style.transform = overlay.style.transform = 'scaleX(-1)';
  await video.play().catch(() => {});
  disconnectAudio();
  if (stream.getAudioTracks().length) {
    micNode = audioCtx.createMediaStreamSource(stream);
    micNode.connect(analyser);
  }
  setSource('cam', 'Live camera');
});

const onFile = e => {
  const f = e.target.files[0];
  if (!f) return;
  msg('');
  stopCam();
  video.srcObject = null;
  video.style.transform = overlay.style.transform = '';
  video.src = URL.createObjectURL(f);
  video.muted = true;
  video.loop = false;
  video.addEventListener('loadeddata', () => { video.currentTime = 0.05; }, { once: true });
  setSource('file', f.name.length > 28 ? f.name.slice(0, 26) + '…' : f.name);
};
$('file').addEventListener('change', onFile);
$('rec').addEventListener('change', onFile);

function stopCam() {
  camStream?.getTracks().forEach(t => t.stop());
  camStream = null;
}
function disconnectAudio() {
  try { micNode?.disconnect(); } catch {}
  try { fileNode?.disconnect(); } catch {}
  micNode = null;
}
function setSource(kind, name) {
  source = kind;
  $('empty').hidden = true;
  $('srcTag').hidden = false;
  $('srcName').textContent = name;
  $('runBtn').disabled = false;
  resetRun();
  phase = 'ready';
  setPhaseText(kind === 'cam'
    ? '<strong>Camera on.</strong> Type the claim, press Run test, and follow the prompts.'
    : '<strong>Video loaded.</strong> Type the claim, then Run test. The first few seconds are used as the baseline.');
}

// ---------- run / lock ----------
$('form').addEventListener('submit', e => {
  e.preventDefault();
  if (!source) return;
  ensureAudio();
  resetRun();
  const claim = $('claim').value.trim() || 'Unstated claim';
  $('claimShow').textContent = `“${claim}”`;
  $('claimCardText').textContent = `“${claim}”`;
  $('claimCardSub').textContent = 'Tell is measuring the baseline';
  $('claimCard').style.display = 'block';
  if (source === 'file') {
    if (!fileNode) fileNode = audioCtx.createMediaElementSource(video);
    disconnectAudio();
    fileNode.connect(analyser);
    fileNode.connect(audioCtx.destination);
    video.muted = false;
    video.currentTime = 0;
    video.play().catch(() => msg('Press play on the video to continue.'));
  }
  phase = 'baseline';
  phaseStart = performance.now();
  $('runBtn').hidden = true;
  $('stopBtn').hidden = false;
  $('stopBtn').disabled = true;
});

$('stopBtn').addEventListener('click', lock);
video.addEventListener('ended', () => { if (phase === 'baseline' || phase === 'test') lock(); });

function resetRun() {
  acc = { base: newAcc(), test: newAcc() };
  shown = target = 0;
  history.length = 0;
  $('verdictTag').style.display = 'none';
  $('meterLabel').textContent = 'Deception probability';
  $('runBtn').hidden = false;
  $('stopBtn').hidden = true;
  if (phase !== 'idle') phase = 'ready';
}

function lock() {
  if (phase !== 'test' && phase !== 'baseline') return;
  const enough = phase === 'test' && acc.test.time >= 1.5;
  phase = 'done';
  if (source === 'file') video.pause();
  $('runBtn').hidden = false;
  $('runBtn').textContent = 'Run again';
  $('stopBtn').hidden = true;
  if (!enough) {
    setPhaseText('<strong>Not enough to compare.</strong> The clip or answer was too short after the baseline. Try a longer one.');
    return;
  }
  shown = target;
  const p = Math.round(target);
  const [word, color] = p >= 65 ? ['LIE', 'var(--red)'] : p <= 35 ? ['TRUTH', 'var(--ok)'] : ['UNSURE', 'var(--amber)'];
  const tag = $('verdictTag');
  tag.textContent = word;
  tag.style.display = 'block';
  tag.style.background = color;
  tag.style.color = word === 'LIE' ? '#fff' : '#04121b';
  $('meterLabel').textContent = `Verdict locked: ${word.toLowerCase()}`;
  $('claimCardSub').textContent = `Tell verdict: ${word.toLowerCase()} (${p}% stress score)`;
  const top = SIGNALS.map(s => [s, contribution(s)]).filter(x => x[1] > 0.3).sort((a, b) => b[1] - a[1]).slice(0, 3);
  setPhaseText(`<strong>${word === 'LIE' ? 'Stress signals spiked' : word === 'TRUTH' ? 'Stayed close to baseline' : 'Mixed signals'}.</strong> ` +
    (top.length ? 'Biggest changes: ' + top.map(x => x[0].name.toLowerCase()).join(', ') + '. ' : '') +
    'Remember: nerves look the same as lies.');
}

// ---------- per-frame analysis ----------
function bsMap(cats) {
  const m = {};
  for (const c of cats) m[c.categoryName] = c.score;
  return m;
}

function analyzeFace(res, dt, now) {
  const lm = res.faceLandmarks?.[0];
  if (!lm) { lastLm = null; return; }
  const a = phase === 'baseline' ? acc.base : phase === 'test' ? acc.test : null;
  const bs = res.faceBlendshapes?.[0] ? bsMap(res.faceBlendshapes[0].categories) : null;
  if (a && bs) {
    a.faceFrames++;
    const blink = Math.max(bs.eyeBlinkLeft, bs.eyeBlinkRight);
    if (!eyeClosed && blink > 0.5) { eyeClosed = true; a.blinks++; }
    else if (eyeClosed && blink < 0.3) eyeClosed = false;

    const gh = (bs.eyeLookOutLeft - bs.eyeLookInLeft + bs.eyeLookInRight - bs.eyeLookOutRight) / 2;
    const gv = (bs.eyeLookUpLeft + bs.eyeLookUpRight - bs.eyeLookDownLeft - bs.eyeLookDownRight) / 2;
    if (lastBs) {
      const pgh = (lastBs.eyeLookOutLeft - lastBs.eyeLookInLeft + lastBs.eyeLookInRight - lastBs.eyeLookOutRight) / 2;
      const pgv = (lastBs.eyeLookUpLeft + lastBs.eyeLookUpRight - lastBs.eyeLookDownLeft - lastBs.eyeLookDownRight) / 2;
      const d = Math.hypot(gh - pgh, gv - pgv);
      a.gaze += d;
      if (d > 0.12 && now - lastShift > 250 && blink < 0.4) { a.shifts++; lastShift = now; }

      const keys = ['mouthSmileLeft', 'mouthSmileRight', 'noseSneerLeft', 'noseSneerRight', 'mouthFrownLeft', 'mouthFrownRight', 'mouthDimpleLeft', 'mouthDimpleRight', 'browInnerUp'];
      const jump = Math.max(...keys.map(k => Math.abs((bs[k] || 0) - (lastBs[k] || 0))));
      if (jump > 0.18 && now - lastMicro > 400) { a.micro++; lastMicro = now; }
    }
    a.lip += (bs.mouthPressLeft + bs.mouthPressRight + bs.mouthRollLower + bs.mouthRollUpper) / 4;
    a.brow += (bs.browDownLeft + bs.browDownRight) / 2 + bs.browInnerUp * 0.5;
    if (lastLm) {
      const fw = Math.hypot(lm[234].x - lm[454].x, lm[234].y - lm[454].y) || 0.2;
      a.head += Math.hypot(lm[1].x - lastLm[1].x, lm[1].y - lastLm[1].y) / fw;
    }
  }
  lastLm = meshLm = lm;
  lastBs = bs;
}

const buf = new Float32Array(2048);
function analyzeAudio(dt) {
  if (!analyser || (source === 'file' && video.paused)) { history.push({ rms: 0, pitch: 0 }); return; }
  analyser.getFloatTimeDomainData(buf);
  let sum = 0;
  for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
  const rms = Math.sqrt(sum / buf.length);
  noiseFloor = rms < noiseFloor ? rms * 0.5 + noiseFloor * 0.5 : noiseFloor * 0.999 + rms * 0.001;
  const voiced = rms > Math.max(0.012, noiseFloor * 2.5);
  const f0 = voiced ? detectPitch(buf, audioCtx.sampleRate) : 0;
  const a = phase === 'baseline' ? acc.base : phase === 'test' ? acc.test : null;
  if (a) {
    a.audio++;
    if (voiced) {
      a.voiced++;
      if (!lastVoiced && silentRun > 0.35 && silentRun < 3) a.pauses++;
      silentRun = 0;
    } else silentRun += dt;
    if (f0) a.pitch.push(f0);
  }
  lastVoiced = voiced;
  history.push({ rms, pitch: f0 });
  if (f0) $('pitchRead').textContent = `${f0.toFixed(0)} Hz`;
}

// normalised autocorrelation on a 2x-downsampled frame
function detectPitch(x, sr) {
  const n = x.length >> 1, d = new Float32Array(n);
  for (let i = 0; i < n; i++) d[i] = (x[2 * i] + x[2 * i + 1]) / 2;
  const fs = sr / 2, minLag = Math.floor(fs / 400), maxLag = Math.floor(fs / 75), N = n - maxLag;
  let best = 0, bestLag = 0;
  for (let lag = minLag; lag <= maxLag; lag++) {
    let xy = 0, xx = 0, yy = 0;
    for (let i = 0; i < N; i++) { const p = d[i], q = d[i + lag]; xy += p * q; xx += p * p; yy += q * q; }
    const r = xy / Math.sqrt(xx * yy || 1);
    if (r > best) { best = r; bestLag = lag; }
  }
  return best > 0.85 ? fs / bestLag : 0;
}

// ---------- scoring ----------
function hasVoice() { return acc.base.pitch.length >= 5 && acc.test.pitch.length >= 5; }
function hasFace() { return acc.base.faceFrames > 10 && acc.test.faceFrames > 10; }
function contribution(s) {
  if ((s.face && !hasFace()) || (s.voice && !hasVoice())) return 0;
  return clamp01(s.score(s.val(acc.test), s.val(acc.base)));
}
function computeTarget() {
  let num = 0, den = 0;
  for (const s of SIGNALS) {
    if ((s.face && !hasFace()) || (s.voice && !hasVoice())) continue;
    num += contribution(s) * s.w;
    den += s.w;
  }
  if (!den) return 0;
  const raw = num / den;
  const ramp = clamp01(acc.test.time / 3);
  return 100 / (1 + Math.exp(-(raw - 0.3) * 9)) * ramp;
}

// ---------- UI updates ----------
function setPhaseText(html) { $('phase').innerHTML = html; }
function msg(t) { $('msg').textContent = t; }

function updateUI(now) {
  const secs = (now - phaseStart) / 1000;
  if (phase === 'baseline') {
    const baseLen = source === 'file' ? Math.min(BASE_SECS, (video.duration || 20) * 0.3) : BASE_SECS;
    const elapsed = source === 'file' ? video.currentTime : secs;
    const left = Math.max(0, Math.ceil(baseLen - elapsed));
    setPhaseText(source === 'cam'
      ? `<strong>Baseline ${left}s.</strong> Say something true and simple: your name and what you had for breakfast.`
      : `<strong>Baseline.</strong> Learning how this person looks and sounds when calm…`);
    if (elapsed >= baseLen) {
      phase = 'test';
      phaseStart = now;
      $('claimCardSub').textContent = 'Tell is analysing face and voice';
    }
  } else if (phase === 'test') {
    target = computeTarget();
    $('stopBtn').disabled = acc.test.time < MIN_TEST;
    if (source === 'cam') {
      setPhaseText(`<strong>Testing ${Math.floor(secs)}s.</strong> Say the claim out loud and keep explaining it. Lock the verdict when done.`);
      if (secs >= MAX_TEST) lock();
    } else setPhaseText('<strong>Testing.</strong> Comparing face and voice with the baseline…');
  }
  if (phase !== 'done') shown += (target - shown) * 0.08;
  const p = Math.round(shown);
  $('prob').firstChild.nodeValue = p;
  const bar = $('probBar');
  bar.style.width = p + '%';
  bar.style.background = p >= 65 ? 'var(--red)' : p >= 40 ? 'var(--amber)' : 'var(--cy)';

  for (const s of SIGNALS) {
    const unavailable = (s.face && !landmarker) || (s.voice && !analyser);
    const a = phase === 'baseline' ? acc.base : acc.test;
    const c = phase === 'test' || phase === 'done' ? contribution(s) : 0;
    const el = $('val-' + s.key);
    if (unavailable || phase === 'idle' || phase === 'ready') { el.textContent = unavailable ? 'off' : '–'; el.className = ''; }
    else {
      const word = phase === 'baseline' ? 'base' : c > 0.6 ? 'spike' : c > 0.3 ? 'up' : 'calm';
      el.textContent = `${s.fmt(s.val(a))} · ${word}`;
      el.className = phase === 'baseline' ? '' : c > 0.6 ? 'hi' : c > 0.3 ? 'mid' : 'lo';
    }
    const b = $('bar-' + s.key);
    b.style.width = Math.round(c * 100) + '%';
    b.style.background = c > 0.6 ? 'var(--red)' : c > 0.3 ? 'var(--amber)' : 'var(--cy)';
  }
}

// ---------- drawing ----------
function fit(canvas, ctx) {
  const dpr = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [w, h];
}
function hue() {
  const t = clamp01((shown - 30) / 50);
  return `rgb(${Math.round(95 + 160 * t)},${Math.round(212 - 135 * t)},${Math.round(232 - 138 * t)})`;
}

function drawOverlay() {
  const [w, h] = fit(overlay, octx);
  octx.clearRect(0, 0, w, h);
  if (!lastLm || !video.videoWidth) return;
  const s = Math.min(w / video.videoWidth, h / video.videoHeight);
  const vw = video.videoWidth * s, vh = video.videoHeight * s, ox = (w - vw) / 2, oy = (h - vh) / 2;
  const P = p => [ox + p.x * vw, oy + p.y * vh];
  const col = hue();
  octx.strokeStyle = col; octx.globalAlpha = 0.22; octx.lineWidth = 0.6;
  octx.beginPath();
  for (const e of EDGES) {
    const [x1, y1] = P(lastLm[e.start]), [x2, y2] = P(lastLm[e.end]);
    octx.moveTo(x1, y1); octx.lineTo(x2, y2);
  }
  octx.stroke();
  octx.globalAlpha = 0.9; octx.fillStyle = '#fff';
  for (let i = 0; i < lastLm.length; i += 6) {
    const [x, y] = P(lastLm[i]);
    octx.fillRect(x - 1, y - 1, 2, 2);
  }
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const p of lastLm) { const [x, y] = P(p); x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  const pad = (x1 - x0) * 0.18, L = (x1 - x0) * 0.12;
  x0 -= pad; y0 -= pad; x1 += pad; y1 += pad * 0.6;
  octx.globalAlpha = 1; octx.strokeStyle = col; octx.lineWidth = 2;
  octx.beginPath();
  [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]].forEach(([x, y, dx, dy]) => {
    octx.moveTo(x + dx * L, y); octx.lineTo(x, y); octx.lineTo(x, y + dy * L);
  });
  octx.stroke();
  octx.globalAlpha = 1;
}

let spin = 0;
function drawMesh() {
  const [w, h] = fit(mesh, mctx);
  mctx.clearRect(0, 0, w, h);
  const cx = w / 2, cy = h / 2, r = Math.min(w, h) / 2 - 4;
  mctx.strokeStyle = '#16324a'; mctx.lineWidth = 1;
  mctx.beginPath(); mctx.arc(cx, cy, r, 0, Math.PI * 2); mctx.stroke();
  mctx.beginPath(); mctx.arc(cx, cy, r * 0.82, -0.6, 1.2); mctx.stroke();
  if (!meshLm) return;
  spin += 0.012;
  const c = Math.cos(Math.sin(spin) * 0.9), sn = Math.sin(Math.sin(spin) * 0.9);
  const ar = (video.videoWidth / video.videoHeight) || 1.33;
  let mx = 0, my = 0, mz = 0;
  for (const p of meshLm) { mx += p.x; my += p.y; mz += p.z; }
  mx /= meshLm.length; my /= meshLm.length; mz /= meshLm.length;
  const fw = Math.hypot((meshLm[234].x - meshLm[454].x) * ar, meshLm[234].y - meshLm[454].y) || 0.2;
  const k = r * 1.25 / fw;
  const pts = meshLm.map(p => {
    const x = (p.x - mx) * ar, y = p.y - my, z = (p.z - mz) * ar;
    return [cx + (x * c + z * sn) * k, cy + y * k];
  });
  mctx.strokeStyle = hue(); mctx.globalAlpha = 0.5; mctx.lineWidth = 0.5;
  mctx.beginPath();
  for (let i = 0; i < EDGES.length; i += 2) {
    const a = pts[EDGES[i].start], b = pts[EDGES[i].end];
    mctx.moveTo(a[0], a[1]); mctx.lineTo(b[0], b[1]);
  }
  mctx.stroke();
  mctx.globalAlpha = 1;
}

function drawWave() {
  const [w, h] = fit(wave, wctx);
  wctx.clearRect(0, 0, w, h);
  const n = Math.max(60, Math.floor(w / 3));
  while (history.length > n) history.shift();
  const mid = h / 2, col = hue();
  wctx.fillStyle = '#5fd4e8';
  history.forEach((p, i) => {
    const a = Math.min(mid - 2, p.rms * h * 3.2);
    wctx.globalAlpha = 0.75;
    wctx.fillRect(i * 3, mid - a, 2, a * 2 || 1);
  });
  wctx.globalAlpha = 1; wctx.strokeStyle = col; wctx.lineWidth = 2;
  wctx.beginPath();
  let pen = false;
  history.forEach((p, i) => {
    if (!p.pitch) { pen = false; return; }
    const y = h - 6 - clamp01((p.pitch - 75) / 300) * (h - 12);
    pen ? wctx.lineTo(i * 3, y) : wctx.moveTo(i * 3, y);
    pen = true;
  });
  wctx.stroke();
}

// ---------- main loop ----------
function loop(now) {
  const dt = lastFrame ? Math.min(0.1, (now - lastFrame) / 1000) : 0;
  lastFrame = now;
  if (phase === 'baseline') acc.base.time += (source === 'file' && video.paused) ? 0 : dt;
  if (phase === 'test') acc.test.time += (source === 'file' && video.paused) ? 0 : dt;
  if (landmarker && source && video.readyState >= 2 && (source === 'cam' || video.currentTime !== lastVideoT)) {
    lastVideoT = video.currentTime;
    let ts = performance.now();
    if (ts <= lastTs) ts = lastTs + 1;
    lastTs = ts;
    try { analyzeFace(landmarker.detectForVideo(video, ts), dt, now); } catch (e) { console.warn(e); }
  }
  if (source) analyzeAudio(dt);
  updateUI(now);
  drawOverlay();
  drawMesh();
  drawWave();
  requestAnimationFrame(loop);
}

requestAnimationFrame(loop);
loadModel();
}
