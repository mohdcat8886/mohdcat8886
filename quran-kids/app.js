{
const S = Store, P = Player, Q = QURAN;
const $ = q => document.querySelector(q), app = $('#app'), top_ = $('#top');
const esc = t => String(t).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const surah = n => Q.find(x => x.n === n);
const GOAL = 10, COLORS = ['#ffc93d', '#ff8a6b', '#8fe0d2', '#c9e265', '#ffb3d1', '#9fd3ff'];
const I = {
  play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15a1 1 0 0 0 1.5.9l12-7.5a1 1 0 0 0 0-1.8l-12-7.5A1 1 0 0 0 7 4.500z"/></svg>',
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="3"/></svg>',
  back: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.500 4 7 12l8.500 8 2-2-6.500-6 6.500-6z"/></svg>',
  star: '<svg viewBox="0 0 24 24" aria-label="done"><path d="m12 2 3 6.600 7.200.800-5.400 4.800 1.500 7.100L12 17.700l-6.300 3.600 1.500-7.100L1.800 9.400 9 8.600z"/></svg>',
  flag: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 2h2v20H5zM8 3h12l-4 5 4 5H8z"/></svg>',
  again: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5V1L6 6.500 12 12V8a5 5 0 1 1-5 5H4a8 8 0 1 0 8-8z"/></svg>',
};
const TABS = [['listen', 'Listen'], ['repeat', 'Repeat'], ['hide', 'Hide'], ['order', 'Order']];
let tab = 'listen', view = {}, draft = '', meaning = false;

// Quran words. A pause sign stands beside its word, so it stays attached to it.
const words = t => t.split(' ').reduce((o, w) => (/[\u0621-\u064a\u0671]/.test(w) || !o.length ? o.push(w) : o[o.length - 1] += ' ' + w, o), []);
const num = a => `<span class="num">${a}</span>`;
const say = t => { const e = $('#say'); e.textContent = t; e.classList.add('on'); clearTimeout(say.t); say.t = setTimeout(() => e.classList.remove('on'), 3500); };
const on = (q, f, ev = 'click') => app.querySelectorAll(q).forEach(e => e.addEventListener(ev, () => f(e)));
const go = h => { if (location.hash === '#' + h) route(); else location.hash = h; };
const stars = n => TABS.filter(t => S.has(n, t[0])).length;
const soundProblem = e => { if (e) say(e.name === 'NotAllowedError' ? 'Tap play once more to start the sound.' : 'That recording did not load. Check the internet and try again.'); };

function header(inner) {
  const k = S.kid();
  top_.innerHTML = (inner ? `<button class="icon" id="home" aria-label="Back to the lanterns">${I.back}</button>` : '')
    + '<span class="grow"></span>'
    + (k ? `<button class="link" id="parents">Parents</button><button class="kid" id="who"><span class="disc" style="background:${k.color}">${esc(k.name[0])}</span>${esc(k.name)}</button>` : '');
  top_.querySelector('#home')?.addEventListener('click', () => go('home'));
  top_.querySelector('#parents')?.addEventListener('click', () => go('parents'));
  top_.querySelector('#who')?.addEventListener('click', () => go('who'));
}

/* ---------- who is reading ---------- */
function who() {
  header(!!S.kid());
  const kids = S.kids();
  app.innerHTML = `<section class="lesson"><h1 style="font-size:clamp(34px,6vw,48px)">Who is reading today?</h1>
    <div class="kids">${kids.map(k => `<button data-id="${esc(k.id)}"><span class="disc" style="background:${k.color}">${esc(k.name[0])}</span>${esc(k.name)}</button>`).join('')}</div>
    <h2>${kids.length ? 'Add another reader' : 'Write your name to begin'}</h2>
    <form id="addform"><input type="text" id="name" aria-label="Name" placeholder="Name" maxlength="20" autocomplete="off"><button class="btn">Start</button></form></section>`;
  on('.kids button', b => { S.choose(b.dataset.id); go('home'); });
  const f = $('#name'); f.value = draft;
  f.addEventListener('input', () => { draft = f.value; });
  $('#addform').addEventListener('submit', e => {
    e.preventDefault();
    const n = f.value.trim(); if (!n) return f.focus();
    S.add(n, COLORS[kids.length % COLORS.length]); draft = ''; go('home');
  });
}

/* ---------- home ---------- */
const lagoon = `<svg viewBox="0 0 1200 250" preserveAspectRatio="xMinYMax slice" aria-hidden="true">
<circle cx="850" cy="150" r="54" fill="#fff1c9"/>
<path d="M0 158h1200v92H0z" fill="#12889a"/>
<path d="M730 172h240M770 188h160M800 204h100M830 220h44" stroke="#ffd9a8" stroke-width="6" stroke-linecap="round"/>
<g fill="#0b6270"><path d="M120 160v-46h22c0-26 20-34 38-50 18 16 38 24 38 50h22v46zM92 160V74l9-20 9 20v86zM250 160V74l9-20 9 20v86z"/><path d="M178 48h4v18h-4z"/><path d="M185 34a9 9 0 1 0 4 14 10 10 0 0 1-4-14z"/></g>
<g fill="#ffd98a"><path d="M168 160v-26a12 13 0 0 1 24 0v26zM134 146v-12a6 7 0 0 1 12 0v12zM214 146v-12a6 7 0 0 1 12 0v12z"/></g>
<path d="M0 160c120-14 300-12 420 4H0z" fill="#ffe3b8"/>
<path d="M0 196c200-20 420 14 640 8s380-22 560-4v50H0z" fill="#0b6270"/>
<path d="M0 224c240-16 460 12 700 4s340-10 500 0v22H0z" fill="#063f4a"/></svg>`;

const lamp = `<svg viewBox="0 0 110 112" aria-hidden="true"><circle class="glow" cx="55" cy="68" r="46"/>
<path d="M-6 6Q55 34 116 6" fill="none" stroke="#5fb0ba" stroke-width="2.500"/><path d="M55 20v12" stroke="#5fb0ba" stroke-width="2.500"/>
<path d="M40 44q15-22 30 0z" fill="#e9b44c"/><rect x="36" y="43" width="38" height="6" rx="3" fill="#f7cf73"/>
<path class="glass" d="M39 49h32l7 22-9 24H41l-9-24z"/>
<path d="M50 49h5v46h-5l-5-24z" fill="#fff" opacity=".22"/>
<path class="flame" d="M55 57c9 11 10 15 10 20a10 10 0 0 1-20 0c0-5 1-9 10-20z" fill="#fff6d6"/>
<path d="M39 49h32l7 22-9 24H41l-9-24z" fill="none" stroke="#e9b44c" stroke-width="3"/>
<rect x="38" y="94" width="34" height="6" rx="3" fill="#f7cf73"/><path d="M55 100v9" stroke="#e9b44c" stroke-width="3" stroke-linecap="round"/></svg>`;

function plan() {
  const k = S.kid();
  const open = Q.filter(s => !S.is('heart', s.n));
  const learn = open.filter(s => stars(s.n) || k.last[s.n]).sort((a, b) => (k.last[b.n] || 0) - (k.last[a.n] || 0))[0] || open[0];
  const known = Q.filter(s => S.is('heart', s.n) && S.day(new Date(k.last[s.n] || 0)) !== S.day());
  const revise = known.sort((a, b) => (k.last[a.n] || 0) - (k.last[b.n] || 0))[0];
  const t = Object.entries(k.tricky).find(([, v]) => v.on);
  return { learn, revise, tricky: t && t[0].split(':').map(Number) };
}

function home() {
  header(false);
  const k = S.kid(), done = k.days[S.day()] || 0, lit = Q.filter(s => S.is('heart', s.n)).length, p = plan();
  const row = (id, ic, a, b, ar) => `<button id="${id}"><span class="icon">${ic}</span><span>${a}<b>${esc(b)}</b></span><span class="arname">${ar}</span></button>`;
  app.innerHTML = `<section class="sky">${lagoon}<div class="hero"><div><h1>Assalamu alaikum, ${esc(k.name)}</h1>
      <p>${done >= GOAL ? 'You finished today’s ten repeats. Well done!' : done ? `${done} of ${GOAL} repeats done today.` : 'Repeat ten ayahs after the Sheikh today.'}</p>
      <div class="goal" aria-hidden="true">${Array.from({ length: GOAL }, (_, i) => `<i class="${i < done ? 'on' : ''}"></i>`).join('')}</div></div>
    <div class="plan">${p.learn ? row('pl', I.play, 'Learn', p.learn.en, p.learn.ar) : ''}
      ${p.revise ? row('pr', I.again, 'Revise from memory', p.revise.en, p.revise.ar) : ''}
      ${p.tricky ? row('pt', I.flag, 'Tricky ayah', `${surah(p.tricky[0]).en}, ayah ${p.tricky[1]}`, surah(p.tricky[0]).ar) : ''}</div></div></section>
  <section class="lanterns"><h2>${lit ? `${lit} of ${Q.length} lanterns lit` : 'Light your first lantern'}</h2><p>A lantern lights when you know its surah by heart.</p>
    <ul class="grid">${Q.map(s => { const h = S.is('heart', s.n), c = stars(s.n);
      return `<li><button class="lamp ${h ? 'on' : c ? 'some' : ''}" data-n="${s.n}" aria-label="${esc(s.en)}, ${s.v.length} ayahs${h ? ', known by heart' : c ? ', started' : ''}">${lamp}<b>${esc(s.en)}</b><span class="arname">${s.ar}</span></button></li>`; }).join('')}</ul></section>`;
  on('.lamp', b => { tab = 'listen'; go('surah-' + b.dataset.n); });
  on('#pl', () => { tab = stars(p.learn.n) ? 'repeat' : 'listen'; go('surah-' + p.learn.n); });
  on('#pr', () => { tab = 'hide'; view = { level: 2 }; go('surah-' + p.revise.n); });
  on('#pt', () => { tab = 'repeat'; view = { from: p.tricky[1], to: p.tricky[1] }; go('surah-' + p.tricky[0]); });
}

/* ---------- one surah ---------- */
function lesson(n) {
  const s = surah(n);
  P.load(n); if (n !== 1) P.load(1);
  header(true);
  app.innerHTML = `<section class="lesson"><div class="title"><div><h1>${esc(s.en)}</h1><p>${esc(s.mean)}. ${s.v.length} ayahs.</p></div><span class="arname">${s.ar}</span></div>
    <nav class="tabs" aria-label="Ways to learn">${TABS.map(([id, t]) => `<button data-t="${id}" aria-current="${tab === id}">${t}${S.has(n, id) ? I.star : ''}</button>`).join('')}</nav>
    <div id="body"></div></section>`;
  on('.tabs button', b => { P.stop(); P.micOff(); tab = b.dataset.t; view = {}; lesson(n); });
  ({ listen, repeat, hide, order })[tab](s, $('#body'));
}
const earn = (n, name) => { const fresh = !S.has(n, name); S.step(n, name); if (fresh) { say('You earned a star!'); const b = app.querySelector(`.tabs [data-t=${name}]`); if (b && !b.querySelector('svg')) b.insertAdjacentHTML('beforeend', I.star); } };

function listen(s, el) {
  el.innerHTML = `<p class="hint">Listen and follow with your finger. Flag an ayah if it is tricky.</p>
    ${s.n === 1 ? '' : `<p class="quran bism" id="bism">${surah(1).v[0][0]}</p>`}
    ${s.v.map((v, i) => `<div class="ayah" id="a${i + 1}"><div class="side"><button class="icon play" data-a="${i + 1}" aria-label="Play ayah ${i + 1}">${I.play}</button><button class="icon mark" data-a="${i + 1}" aria-pressed="${S.is('tricky', s.n + ':' + (i + 1))}" aria-label="Ayah ${i + 1} is tricky">${I.flag}</button></div><p class="quran" lang="ar">${v[0]}${num(i + 1)}</p><p class="mean" lang="en" ${meaning ? '' : 'hidden'}>${esc(v[1])}</p></div>`).join('')}
    <div class="bar"><button class="btn" id="all"></button><label class="check"><input type="checkbox" id="mean" ${meaning ? 'checked' : ''}>Show meaning</label></div>`;
  let playing = false;
  const btn = () => { $('#all').innerHTML = playing ? I.stop + 'Stop' : I.play + 'Play the surah'; };
  const now = id => { el.querySelectorAll('.now').forEach(e => e.classList.remove('now')); const e = id && $(id); if (e) { e.classList.add('now'); e.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); } };
  const start = (from, to, whole) => {
    P.sequence(async live => {
      playing = true; btn();
      if (whole && s.n !== 1) { now('#bism'); await P.ayah(1, 1); live(); }
      for (let a = from; a <= to; a++) { now('#a' + a); await P.ayah(s.n, a); live(); }
      if (whole) earn(s.n, 'listen'); else S.touch(s.n);
    }, e => { if (!el.isConnected) return; soundProblem(e); });
  };
  P.onIdle = () => { playing = false; if (el.isConnected && $('#all') && tab === 'listen') { btn(); now(); } };
  btn();
  on('#all', () => { if (playing) P.stop(); else start(1, s.v.length, true); });
  on('.play', b => start(+b.dataset.a, +b.dataset.a, false));
  on('.mark', b => b.setAttribute('aria-pressed', S.toggle('tricky', s.n + ':' + b.dataset.a)));
  on('#mean', c => { meaning = c.checked; el.querySelectorAll('.mean').forEach(m => { m.hidden = !meaning; }); }, 'change');
}

function repeat(s, el) {
  const len = s.v.length, v = view = { from: 1, to: Math.min(len, 5), times: 3, mic: false, ...view };
  const opts = (sel, lo = 1) => s.v.map((_, i) => i + 1).filter(i => i >= lo).map(i => `<option ${i === sel ? 'selected' : ''}>${i}</option>`).join('');
  el.innerHTML = `<div class="set"><label>From ayah <select id="from">${opts(v.from)}</select></label><label>to <select id="to">${opts(v.to, v.from)}</select></label>
      <label>Times <select id="times">${[1, 3, 5, 7, 10].map(t => `<option ${t === v.times ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      ${P.canRecord() ? `<label class="check"><input type="checkbox" id="mic" ${v.mic ? 'checked' : ''}>Record me</label>` : ''}</div>
    <div class="stage" id="stage"><p class="who" id="turn">Listen, then say it like the Sheikh</p><p class="quran" lang="ar" id="text"></p><div class="time"><i id="fill"></i></div><div class="dots" id="dots"></div></div>
    <div class="bar"><button class="btn" id="go"></button></div>`;
  const stage = $('#stage'), turn = $('#turn'), fill = $('#fill');
  let playing = false;
  const btn = () => { $('#go').innerHTML = playing ? I.stop + 'Stop' : I.play + 'Start'; };
  const show = (a, r) => { $('#text').innerHTML = s.v[a - 1][0] + num(a); $('#dots').innerHTML = Array.from({ length: v.times }, (_, i) => `<i class="${i < r ? 'on' : ''}"></i>`).join(''); };
  const mode = (c, t) => { stage.className = 'stage ' + c; turn.textContent = t; };
  const count = ms => { fill.style.transition = 'none'; fill.style.transform = 'scaleX(1)'; void fill.offsetWidth; fill.style.transition = `transform ${ms}ms linear`; fill.style.transform = 'scaleX(0)'; };
  const clear = () => { fill.style.transition = 'none'; fill.style.transform = 'scaleX(0)'; };
  show(v.from, 0); btn();
  P.onIdle = () => { playing = false; if (el.isConnected && tab === 'repeat') { btn(); clear(); } };
  on('#from', e => { P.stop(); v.from = +e.value; v.to = Math.max(v.to, v.from); repeat(s, el); }, 'change');
  on('#to', e => { P.stop(); v.to = +e.value; }, 'change');
  on('#times', e => { P.stop(); v.times = +e.value; show(v.from, 0); }, 'change');
  on('#mic', async e => {
    P.stop(); v.mic = false;
    if (!e.checked) return P.micOff();
    try { await P.mic(); v.mic = e.isConnected && e.checked; if (!v.mic) P.micOff(); }
    catch { e.checked = false; say('The microphone is not available here. You can still repeat out loud.'); }
  }, 'change');
  on('#go', () => {
    if (playing) return P.stop();
    P.sequence(async live => {
      playing = true; btn();
      for (let a = v.from; a <= v.to; a++) {
        for (let r = 0; r < v.times; r++) {
          show(a, r); mode('', 'Sheikh Mishary recites');
          const d = await P.ayah(s.n, a); live();
          const ms = d * 1250 + 1500;
          mode('you', v.mic ? 'Your turn. Recording' : 'Your turn'); count(ms);
          if (v.mic) {
            const url = await P.record(ms); live(); clear();
            mode('back', 'This is you'); await P.src(url); URL.revokeObjectURL(url); live();
          } else { await P.wait(ms); live(); }
          S.repeat(); show(a, r + 1);
        }
      }
      S.touch(s.n);
      const more = v.to < len;
      mode('', more ? 'Well done! Ready for the next ayahs?' : 'Well done! You reached the end');
      if (more) { const size = v.to - v.from; v.from = v.to + 1; v.to = Math.min(len, v.from + size); repeat(s, el); $('#turn').textContent = 'Well done! Here are the next ayahs'; }
      else earn(s.n, 'repeat');
    }, e => { if (el.isConnected) soundProblem(e); });
  });
}

function hide(s, el) {
  const v = view = { level: 1, ...view };
  const heart = () => S.is('heart', s.n);
  // Level 1 hides every third word, 2 leaves only the first word of each ayah, 3 hides all.
  const hid = (i, a) => v.level === 3 || (v.level === 2 ? i > 0 : (i + a) % 3 === 2);
  el.innerHTML = `<div class="set"><div class="seg" role="group" aria-label="How much to hide">${['Some', 'Most', 'All'].map((t, i) => `<button data-l="${i + 1}" aria-pressed="${v.level === i + 1}">${t}</button>`).join('')}</div></div>
    <p class="hint">Recite from memory. Tap a covered word to peek, or play the ayah to check.</p>
    ${s.v.map((x, i) => `<div class="ayah" id="a${i + 1}"><div class="side"><button class="icon play" data-a="${i + 1}" aria-label="Check ayah ${i + 1}">${I.play}</button></div><p class="quran" lang="ar">${words(x[0]).map((w, j) => hid(j, i) ? `<button class="w hid" aria-label="Covered word">${w}</button>` : w).join(' ')}${num(i + 1)}</p></div>`).join('')}
    <div class="bar"><button class="btn" id="heart"></button></div>`;
  const label = () => { $('#heart').innerHTML = heart() ? 'Lantern lit. Tap to undo' : I.star + 'I know it by heart'; };
  label(); P.onIdle = () => el.isConnected && el.querySelectorAll('.now').forEach(e => e.classList.remove('now'));
  on('.seg button', b => { P.stop(); v.level = +b.dataset.l; hide(s, el); });
  on('.w', b => { b.classList.toggle('hid'); b.toggleAttribute('aria-label', b.classList.contains('hid')); if (b.classList.contains('hid')) b.setAttribute('aria-label', 'Covered word'); });
  on('.play', b => P.sequence(async live => { const row = $('#a' + b.dataset.a); row.classList.add('now'); row.querySelectorAll('.hid').forEach(w => { w.classList.remove('hid'); w.removeAttribute('aria-label'); }); await P.ayah(s.n, +b.dataset.a); live(); }, e => el.isConnected && soundProblem(e)));
  on('#heart', () => {
    P.stop();
    if (S.toggle('heart', s.n)) { earn(s.n, 'hide'); el.innerHTML = `<div class="cheer"><h2>MashaAllah! The lantern is lit</h2><p>Now recite ${esc(s.en)} to someone at home without looking.</p><button class="btn dark" id="see">See my lanterns</button><button class="btn quiet" id="redo">Stay here</button></div>`; on('#see', () => go('home')); on('#redo', () => hide(s, el)); }
    else label();
  });
}

function order(s, el) {
  const len = s.v.length, size = len <= 6 ? len : 4;
  const v = view = { at: 0, ...view };
  const part = s.v.slice(v.at, v.at + size), end = v.at + part.length;
  let next = 0;
  const mix = part.map((x, i) => [Math.random(), i]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
  if (mix.length > 1 && mix.every((x, i) => x === i)) mix.push(mix.shift());
  el.innerHTML = `<p class="hint">Tap the ayahs in the right order. ${len > size ? `This is ayah ${v.at + 1} to ${end} of ${len}.` : ''}</p><div class="done" id="done"></div><div class="pick" id="pick">${mix.map(i => `<button class="quran" lang="ar" data-i="${i}">${part[i][0]}</button>`).join('')}</div>`;
  P.onIdle = null;
  on('.pick button', b => {
    if (part[+b.dataset.i][0] !== part[next][0]) { b.classList.add('no'); setTimeout(() => b.classList.remove('no'), 700); return say('Not yet. Recite the last ayah and think what comes after it.'); }
    const a = v.at + ++next;
    $('#done').insertAdjacentHTML('beforeend', `<p class="quran" lang="ar">${s.v[a - 1][0]}${num(a)}</p>`);
    b.remove();
    const last = next === part.length;
    P.sequence(async live => { await P.ayah(s.n, a); live(); }, e => el.isConnected && soundProblem(e));
    if (!last) return;
    const more = end < len;
    if (!more) earn(s.n, 'order'); else S.touch(s.n);
    $('#pick').innerHTML = `<div class="cheer"><h2>${more ? 'Right order!' : 'You finished the surah!'}</h2><button class="btn dark" id="n">${more ? 'Next ayahs' : 'Play again'}</button></div>`;
    on('#n', () => { P.stop(); v.at = more ? end : 0; order(s, el); });
  });
}

/* ---------- parents ---------- */
function parents() {
  header(true);
  const k = S.kid(), week = Array.from({ length: 7 }, (_, i) => { const d = new Date(); d.setDate(d.getDate() - 6 + i); return [d.toLocaleDateString('en', { weekday: 'short' }), k.days[S.day(d)] || 0]; });
  const max = Math.max(GOAL, ...week.map(w => w[1])), known = Q.filter(s => S.is('heart', s.n));
  const tricky = Object.entries(k.tricky).filter(t => t[1].on).map(t => t[0].split(':').map(Number));
  app.innerHTML = `<section class="lesson"><h1 style="font-size:clamp(32px,5vw,44px)">${esc(k.name)}’s progress</h1>
    <h2>Repeats this week</h2><div class="week">${week.map(([d, c]) => `<div><b>${c}</b><i style="height:${4 + 130 * c / max}px"></i><span>${d}</span></div>`).join('')}</div>
    <h2>Known by heart: ${known.length} of ${Q.length} surahs</h2><p>${known.map(s => esc(s.en)).join(', ') || 'None yet. The child lights a lantern from the Hide page. Ask to hear the surah when one lights up.'}</p>
    <h2>Tricky ayahs</h2>${tricky.length ? `<ul class="rows">${tricky.map(([n, a]) => `<li><span class="grow">${esc(surah(n).en)}, ayah ${a}</span><button data-k="${n}:${a}" class="clear">Solved</button></li>`).join('')}</ul>` : '<p>No ayahs are flagged.</p>'}
    <h2>Readers</h2><ul class="rows">${S.kids().map(c => `<li><span class="disc" style="background:${c.color}">${esc(c.name[0])}</span><span class="grow">${esc(c.name)}</span><button class="del" data-id="${esc(c.id)}">Remove</button></li>`).join('')}</ul>
    <h2>A good daily routine</h2><div class="prose"><p>Listen to the surah once. Repeat three to five ayahs, three times each. Then hide the words and recite. Finish with one older surah from memory.</p>
    <p>The app plays the correct recitation but does not judge the child’s. A teacher or parent should still listen for tajweed. Recordings are played back once and never saved or sent.</p></div>
    <h2>Sources</h2><div class="prose"><p>Recitation: Sheikh Mishary Rashid Alafasy, from <a href="https://everyayah.com/">everyayah.com</a>. Free, non-commercial use for learning.</p><p>Quran text: <a href="https://qul.tarteel.ai/">Quranic Universal Library</a> by Tarteel, checked against <a href="https://quranenc.com/">QuranEnc</a>. Meaning: Saheeh International. Font: Amiri Quran.</p></div></section>`;
  on('.clear', b => { S.toggle('tricky', b.dataset.k); parents(); });
  on('.del', b => {
    if (b.dataset.sure) { S.remove(b.dataset.id); return S.kid() ? parents() : go('who'); }
    b.dataset.sure = 1; b.textContent = 'Tap again to remove all progress'; b.style.color = '#b3261e';
  });
}

P.onLoad = part => say(`Getting the recitation ready, ${Math.round(part * 100)}%`);

function route() {
  P.onIdle = null; P.stop(); P.micOff();
  const h = location.hash.slice(1), m = /^surah-(\d+)$/.exec(h);
  if (!S.kid() || h === 'who') who();
  else if (m && surah(+m[1])) lesson(+m[1]);
  else if (h === 'parents') parents();
  else home();
  scrollTo(0, 0);
}
addEventListener('hashchange', () => { route(); app.focus({ preventScroll: true }); });
S.onChange(() => { const h = location.hash.slice(1); if (!/^surah/.test(h) && !draft) route(); });
self.claude?.hot?.snapshot?.(() => ({ draft, tab }));
const boot = d => { draft = d?.draft || ''; tab = d?.tab || 'listen'; route(); };
if (self.claude?.hot?.ready) self.claude.hot.ready(boot); else boot(self.claude?.hot?.data);
}
