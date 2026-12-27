// One audio element for everything: iPhones only allow sound from an element
// that a tap has already started.
{
  const el = new Audio();
  el.preload = 'auto';
  let run = 0, unlocked = false, stream = null, rec = null, wake = () => {};
  const STOP = Symbol('stop');
  // 0.05 s of silence, played inside the tap so later sounds are allowed.
  const HUSH = 'data:audio/wav;base64,UklGRrQBAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YZABAACA' + 'gICA'.repeat(133);
  const packs = {};

  // One file holds a whole surah; cut it into its ayahs by byte length.
  function pack(n) {
    if (packs[n]) return packs[n];
    const p = packs[n] = { part: 0 };
    p.urls = (async () => {
      const r = await fetch(`audio/${String(n).padStart(3, '0')}.mp3`);
      if (!r.ok) throw new Error('sound');
      const total = AUDIO[n].reduce((a, b) => a + b, 0), chunks = [], reader = r.body.getReader();
      let got = 0;
      for (let c; !(c = await reader.read()).done;) { chunks.push(c.value); got += c.value.length; p.part = got / total; }
      if (got !== total) throw new Error('sound');
      const all = new Blob(chunks); let at = 0;
      return AUDIO[n].map(len => URL.createObjectURL(all.slice(at, at += len, 'audio/mpeg')));
    })();
    p.urls.catch(() => { delete packs[n]; });
    return p;
  }

  const Player = window.Player = {
    onIdle: null,
    onLoad: null,
    // Runs an async sequence; starting another one, or stop(), ends it cleanly.
    async sequence(job, end) {
      Player.stop();
      if (!unlocked) { unlocked = true; el.src = HUSH; el.play().catch(() => { unlocked = false; }); }
      const me = ++run, live = () => { if (me !== run) throw STOP; };
      let error = null;
      try { await job(live); } catch (e) { if (e !== STOP) error = e; }
      if (me === run) { run++; Player.onIdle?.(); }
      end?.(error);
    },
    stop() { run++; el.pause(); wake(); if (rec?.state === 'recording') rec.stop(); Player.onIdle?.(); },
    src(url) {
      return new Promise((ok, no) => {
        const clean = f => () => { el.onended = el.onerror = null; f(); };
        wake = clean(ok);
        el.onended = clean(() => ok(el.duration || 0));
        el.onerror = clean(() => no(new Error('sound')));
        el.src = url;
        el.play().catch(e => { if (e.name !== 'AbortError') clean(() => no(e))(); });
      });
    },
    async ayah(n, a) {
      const me = run, p = pack(n);
      const tick = setInterval(() => { if (me === run && p.part < 1) Player.onLoad?.(p.part); }, 400);
      try {
        const urls = await p.urls;
        if (me !== run) throw STOP;
        return await Player.src(urls[a - 1]);
      } finally { clearInterval(tick); }
    },
    load(n) { pack(n).urls.catch(() => { /* tried again, and reported, on play */ }); },
    wait: ms => new Promise(ok => { const t = setTimeout(ok, ms); wake = () => { clearTimeout(t); ok(); }; }),

    canRecord: () => !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder),
    async mic() { stream ??= await navigator.mediaDevices.getUserMedia({ audio: true }); },
    micOff() { stream?.getTracks().forEach(t => t.stop()); stream = null; },
    // Records for ms, then hands back a local link to it. Nothing is saved or sent.
    async record(ms) {
      const parts = [];
      rec = new MediaRecorder(stream);
      const stopped = new Promise(ok => { rec.onstop = ok; });
      rec.ondataavailable = e => parts.push(e.data);
      rec.start();
      await Player.wait(ms);
      if (rec.state === 'recording') rec.stop();
      await stopped;
      return URL.createObjectURL(new Blob(parts, { type: rec.mimeType }));
    },
  };
}
