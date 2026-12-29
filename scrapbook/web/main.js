'use strict';
/* Drawing, page turns, sounds and what every button does. */
const L = $('#L'), Rt = $('#R'), book = $('#book'), TOAST = $('#toast');
const pages = [{ tab: 'Album', html: albumPage }, { tab: 'Sort', html: sortPage }, { tab: 'History', html: pastPage }, { tab: 'Favorites', html: favPage }, { tab: 'Clean up', html: cleanPage }], ORDER = [0, 3, 1, 4, 2];
let moving = true, turning = false, toastTimer, undoIt = null;
const setting = change => api('settings', change).catch(e => say(e.message));
function say(t, undo) {
  (document.querySelector('dialog[open]') || document.body).append(TOAST); TOAST.textContent = t; undoIt = undo || null; if (undo) { const b = document.createElement('button'); b.dataset.undoit = ''; b.textContent = 'Undo'; TOAST.append(b); }
  TOAST.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { TOAST.hidden = true; undoIt = null; }, undo ? 8000 : Math.max(3200, t.length * 60));
}
function draw(focus) {
  [L.innerHTML, Rt.innerHTML] = pages[S.page].html(); if (S.page === 1) { T.shown = T.row; showStatus(); } setupGrid();
  const on = S.view === 'month' || S.view === 'day' ? +S.month.slice(0, 4) : S.year;
  $('#tabs').innerHTML = ORDER.map(i => `<button class="bm" data-go="${i}" ${i === S.page ? 'aria-current="page"' : ''}><span>${TABI[i]}${pages[i].tab}</span></button>`).join('') + (S.page === 0 && !bare() ? yearTabs(on) : '');
  if (document.activeElement !== $('#find') && !(S.page === 0 && S.view === 'search')) $('#find').value = '';
  if (focus) $(focus)?.focus({ preventScroll: true });
}
function fitBig() { // the book is drawn for 1320 x 800; past that, everything grows together
  document.documentElement.style.setProperty('--z', Math.max(1, Math.min(innerWidth / 1368, innerHeight / 952, 2.4)).toFixed(3));
}
const newest = () => innerWidth <= 1100 ? 3 : 4;
function yearTabs(on) { // newest year always at the far right; past the limit, older years share the Earlier tab
  const here = y => S.view !== 'all' && S.view !== 'search' && y === on ? 'aria-current="true"' : '', ys = yearsNow(), near = ys.slice(-newest()), old = ys.slice(0, -newest()), inOld = old.includes(on) && here(on), tens = [...new Set(old.map(y => Math.floor(y / 10) * 10))].reverse();
  return `<div class="years" role="group" aria-label="Years">${ys.length > 1 ? `<button class="yt" data-all ${S.view === 'all' ? 'aria-current="true"' : ''}>All</button>` : ''}${old.length ? `<span class="morew"><button class="yt" data-more aria-expanded="false" ${inOld ? 'aria-current="true"' : ''} aria-label="${inOld ? `${on}, choose an earlier year` : 'Earlier years'}">${inOld ? on : 'Earlier'}${moreI}</button><div class="menu older" hidden>${tens.map(t => `<div><b class="hand">${t}s</b><span>${old.filter(y => y >= t && y < t + 10).reverse().map(y => `<button data-y="${y}" ${here(y)}>${y}</button>`).join('')}</span></div>`).join('')}</div></span>` : ''}${near.map(y => `<button class="yt" data-y="${y}" ${here(y)}>${y}</button>`).join('')}</div>`;
}

/* ----- sounds: real book pages, by Voltiment555 on OpenGameArt (CC0) ----- */
const sfx = { on: true, ac: null, buf: {}, last: {},
  async load() { const dec = new OfflineAudioContext(1, 1, 44100); await Promise.all(['smooth', 'full', 'gentle', 'quick', 'crisp', 'tab1', 'tab2', 'year1', 'year2'].map(async n => { this.buf[n] = await dec.decodeAudioData(await (await fetch(`/web/sounds/${n}.mp3`)).arrayBuffer()); })); },
  choose(what) { const l = what === 'tab' ? ['tab1', 'tab2'] : what === 'year' ? ['year1', 'year2'] : ['smooth', 'full', 'gentle', 'quick', 'crisp'], fresh = l.filter(n => n !== this.last[what]); return this.last[what] = fresh[Math.floor(Math.random() * fresh.length)]; }, // never the same one twice in a row
  play(what, dir = 0) { if (!this.on) return; const n = this.choose(what), b = this.buf[n]; if (!b) return; try { this.ac ||= new AudioContext(); if (this.ac.state === 'suspended') this.ac.resume(); this.start(this.ac, b, n, what, dir); } catch { } },
  start(ac, b, n, what, dir) { const s = ac.createBufferSource(), g = ac.createGain(), p = ac.createStereoPanner(), at = ac.currentTime + (n === 'quick' ? .14 : 0); s.buffer = b; s.playbackRate.value = .97 + Math.random() * .06; g.gain.value = what === 'flip' ? 1.6 : 1.3; p.pan.setValueAtTime(dir * .35, at); p.pan.linearRampToValueAtTime(-dir * .35, at + b.duration * .8); s.connect(g).connect(p).connect(ac.destination); s.start(at); } };

/* ----- turning pages ----- */
const copyOf = el => { const c = el.cloneNode(true); c.removeAttribute('id'); c.querySelectorAll('[id]').forEach(x => x.removeAttribute('id')); const a = el.querySelectorAll('select'), b = c.querySelectorAll('select'); a.forEach((x, i) => b[i].value = x.value); c.inert = true; return c; };
async function turn(fwd, change) {
  if (turning) return; sfx.play('flip', fwd ? 1 : -1); const oldL = copyOf(L), oldR = copyOf(Rt); change(); if (!moving || document.hidden) return;
  if (innerWidth <= 900) { book.animate([{ opacity: .4 }, { opacity: 1 }], 180); return; }
  // The turning page swings past the window's edge. Without this, a scrollbar flashes up and nudges the book.
  turning = true; const leaf = document.createElement('div'), under = fwd ? oldL : oldR; leaf.className = 'leaf';
  const front = fwd ? oldR : copyOf(Rt), back = fwd ? copyOf(L) : oldL; back.classList.add('back'); leaf.append(front, back); under.classList.add('under'); under.style.left = fwd ? '0' : '50%'; document.body.style.overflowY = document.documentElement.scrollHeight > document.documentElement.clientHeight ? 'scroll' : 'hidden'; book.append(under, leaf);
  try { await leaf.animate([{ transform: `rotateY(${fwd ? 0 : -180}deg)` }, { transform: `rotateY(${fwd ? -180 : 0}deg)` }], { duration: 520, easing: 'cubic-bezier(.45,.05,.3,1)', fill: 'forwards' }).finished; } finally { leaf.remove(); under.remove(); document.body.style.overflowY = ''; turning = false; }
}
const go = (i, f = '#tabs [aria-current]') => { if (i === S.page) return; return turn(ORDER.indexOf(i) > ORDER.indexOf(S.page), () => { S.page = i; S.pick2 = null; S.tripForm = null; S.naming = ''; S.oldAsk = false; S.binAsk = false; if (i === 4) S.bin = new Set(S.clean === 'dup' ? (S.twins || []).map(([a]) => a) : []); if (S.view === 'search') S.view = 'year'; if (i === 1 && !locked() && !T.plan && T.stage !== 'looking') { T.dst ||= S.root; planSoon(); } draw(f); }); };
const where = () => S.view === 'all' ? 0 : S.view === 'search' ? 1 : S.view === 'today' ? S.year * 10000 + 1 : S.view === 'year' ? S.year * 10000 : +S.month.replace('-', '') * 100 + (S.view === 'day' ? S.day : 0);
function show(view, val) { // move around inside the album
  const pick = () => ({ view: S.view, year: S.year, month: S.month, day: S.day }), old = pick(), was = where(); S.view = view; S.naming = ''; S.tripForm = null;
  if (view === 'year') S.year = val; if (view === 'month') { S.month = val; S.year = +val.slice(0, 4); } if (view === 'day') S.day = val;
  const now = where(), next = pick(); if (now === was) return; Object.assign(S, old);
  return turn(now > was, () => {
    if (view === 'year' || view === 'all') { S.kind = 'main'; S.cam = ''; } if (view === 'month' && old.view !== 'day' && S.kind === 'main' && !mon(val).days.some(d => d.items.some(x => kindIs(x, 'main')))) S.kind = 'all';
    Object.assign(S, next); if (!(view === 'day' && old.view === 'month')) S.pick2 = null; draw(view === 'month' || view === 'day' ? '#L .turn button' : '.years [aria-current]');
    if (view === 'month' && old.view === 'day') { const e = $(`[data-sec="${old.day}"]`); if (e) $('.days').scrollTop = e.offsetTop - $('.days').offsetTop; } paintFix();
  });
}
function land(id) { S.page = 0; S.view = id.length > 7 ? 'day' : 'month'; S.month = id.slice(0, 7); S.year = +id.slice(0, 4); if (id.length > 7) S.day = +id.slice(8); S.kind = 'main'; S.cam = ''; S.pick2 = null; S.naming = ''; S.tripForm = null; if (!media(id.length > 7 ? itemsOf(mon(S.month), S.day) : mon(S.month).days.flatMap(d => d.items)).length) S.kind = 'all'; draw('#L .turn button'); }
function keep(fn) { const l = $('.days'), y = l ? l.scrollTop : 0; fn(); if ($('.days')) $('.days').scrollTop = y; } // redraw without losing your place
const recs = f => { const l = $('.hits'), y = l ? l.scrollTop : 0; draw(f); if ($('.hits')) $('.hits').scrollTop = y; };
let searchTimer;
function searching(q) {
  const here = S.page === 0 && S.view === 'search'; if (q.length < 2) { if (here && S.back) { Object.assign(S, S.back); S.back = null; draw(); } return; }
  if (!here) S.back = { page: S.page, view: S.view, year: S.year, month: S.month, day: S.day }; Object.assign(S, { page: 0, view: 'search', q, hit: 0, naming: '', tripForm: null, pick2: null }); draw();
}
function openHit() { const h = S.found, cam = S.foundCam; if (!h) return; $('#find').blur(); turn(true, () => { land(h.day ? h.a : h.a.slice(0, 7)); if (cam) { S.cam = cam; draw('#L .turn button'); } if (h.trip) toTrip(h.a); }); }
const menusOff = but => document.querySelectorAll('[data-more][aria-expanded=true]').forEach(b => { if (b !== but) { b.setAttribute('aria-expanded', false); b.nextElementSibling.hidden = true; } });
function menu(b) {
  if (b.matches('.yt')) sfx.play('year'); menusOff(b); const n = b.nextElementSibling, open = b.getAttribute('aria-expanded') !== 'true'; b.setAttribute('aria-expanded', open); n.hidden = !open; if (!open) return;
  if (!n.matches('.up')) { n.style.cssText = ''; if (n.getBoundingClientRect().left < book.getBoundingClientRect().left + 8) n.style.cssText = 'left:0;right:auto'; const q = n.getBoundingClientRect(), wide = document.documentElement.clientWidth, off = q.right > wide - 8 ? wide - 8 - q.right : q.left < 8 ? 8 - q.left : 0; if (off) n.style.translate = `${off}px 0`; }
  (n.querySelector('[aria-current]') || n.querySelector('button, select, input')).focus();
}

/* ----- the album on disk ----- */
async function reload() { const a = await api('album'), s = await api('state'); S.version = s.version; HOME.problem = s.problem; TODAY = s.today; setAlbum(a); $('#albumat').textContent = S.root || 'None yet'; }
async function openAlbum(folder) {
  S.opening = true; draw(); let failed = '';
  try { await run('open', folder ? { folder } : {}, j => { if ($('#opening') && j.done) $('#opening').textContent = `Opening your album. ${num(j.done)} files so far.`; }); } catch (e) { failed = e.message; }
  S.opening = false; await reload(); if (!yearsNow().includes(S.year)) S.year = latest(); if (folder && !failed) { S.view = 'year'; S.year = latest(); S.page = 0; S.runs = null; T.dst = S.root; T.plan = null; } draw(); if (failed) say(failed);
}
async function changeAlbum() { try { const { path } = await api('pick', { title: 'Choose your sorted folder', start: S.root }); if (path) openAlbum(path); } catch (e) { say(e.message); } }
let lastLook = Date.now();
async function lookAgain() { // folders renamed in File Explorer show up when you come back
  if (working || !S.root || S.opening || Date.now() - lastLook < 4000 || document.querySelector('dialog[open], .tf, .sure') || S.view === 'search') return; lastLook = Date.now();
  try { await run('open'); const s = await api('state'); if (s.version !== S.version && !working && !document.querySelector('dialog[open], .tf')) { await reload(); S.page ? recl() : keep(() => draw()); } } catch { /* it's tried again next time */ }
}
addEventListener('focus', lookAgain); document.addEventListener('visibilitychange', () => { if (!document.hidden) lookAgain(); });

/* ----- what every button does ----- */
let wasNew = newest(); addEventListener('resize', () => { fitBig(); if (grid) setupGrid(); if (newest() !== wasNew) { wasNew = newest(); if (!turning && !document.activeElement.closest?.('input, dialog')) keep(() => draw()); } });
DLG('reel').addEventListener('close', () => { clearTimeout(reel.t); reel.play = false; $('#screen')?.replaceChildren(); });
DLG('sheetd').addEventListener('click', e => { if (e.target === DLG('sheetd')) DLG('sheetd').close(); });
document.querySelectorAll('dialog').forEach(d => d.addEventListener('close', () => { if (d.contains(TOAST)) document.body.append(TOAST); }));
$('#look').addEventListener('close', () => { $('#look video')?.pause(); if (S.page === 3) recl(); });
$('#look').addEventListener('cancel', e => { if ($('.sure')) { e.preventDefault(); unask(); } });
$('#look').addEventListener('click', e => { if (e.target === $('#look')) $('#look').close(); });
document.addEventListener('error', e => { const i = e.target; if (i.tagName === 'IMG' && !i.dataset.none) { i.dataset.none = 1; i.src = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80"><rect width="80" height="80" fill="#cfc5ae"/><path d="M22 26h36v28H22zM22 48l10-9 8 7 6-5 12 10" fill="none" stroke="#7b6f5a" stroke-width="2.500" stroke-linejoin="round"/></svg>'); } }, true);
document.addEventListener('submit', e => { e.preventDefault(); ({ tf: saveTrip, df: saveDay, mf: saveFix, cf: saveCopy, findf: () => S.view === 'search' && openHit() })[e.target.id]?.(); });
document.addEventListener('keydown', e => {
  const looking = $('#look').open;
  if (e.key === 'Escape' && document.querySelector('[data-more][aria-expanded=true]')) { const b = document.querySelector('[data-more][aria-expanded=true]'); menusOff(); b.focus(); if (looking) e.preventDefault(); return; }
  if (e.key === 'Escape' && !document.querySelector('dialog[open]')) { if (S.naming) { const k = S.naming; S.naming = ''; keep(() => draw(`[data-rename="${k}"]`)); } else if (S.tripForm) { S.tripForm = null; keep(() => draw('[data-tripnew]')); } else if (S.pick2) { S.pick2 = null; keep(() => draw('[data-more]')); } else if (e.target.id === 'find') { e.target.value = ''; searching(''); } }
  if ((e.key === 'f' || e.key === 'F') && !$('.sure') && !e.ctrlKey && !e.metaKey && !e.target.closest('input, select')) { const k = looking ? seen.on[seen.at].key : !S.pick2 && e.target.dataset?.look; if (k) heartIt(k); }
  if (e.ctrlKey && e.key === 'f') { e.preventDefault(); $('#find').focus(); }
  const way = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0; if (way && DLG('reel').open) reelGo(way); if (way && looking && !$('.sure') && e.target.tagName !== 'VIDEO') step(way);
  if (e.key === 'Delete' && looking && !e.repeat) askBin();
});
const CLICKS = { // one line per button, by its data- name
  undoit: () => undoIt?.(), binone: () => askBin(), sureno: () => unask(),
  sureyes: v => { if ($('#noask')?.checked) { S.ask = false; setting({ ask: false }); label(); } unask(); binOne(seen.on[seen.at].key, !!v); },
  fav: v => heartIt(v), cover: (v, d) => setCover(d), reel: v => startReel(v), reelgo: v => reelGo(+v), reelplay: () => { reel.play = !reel.play; drawReel(); }, reelx: () => DLG('reel').close(),
  sheet: v => startSheet(v), pn: v => { sheet.n = +v; sheet.turn = 0; drawSheet(`[data-pn="${v}"]`); }, shuffle: () => { sheet.turn++; drawSheet('[data-shuffle]'); }, sheetx: () => DLG('sheetd').close(), savepage: v => savePage(v),
  showfile: v => api('reveal', { id: v, select: true }).catch(e => say(e.message)), playout: v => api('reveal', { id: v, play: true }).catch(e => say(e.message)),
  reveal: v => { const m = mon(S.month), l = v === 'day' ? itemsOf(m, S.day) : m.days.flatMap(d => d.items); api('reveal', { id: l[0].key, month: v === 'month' }).catch(e => say(e.message)); },
  today: () => show('today'), jump: v => turn(true, () => land(v)), land: v => turn(true, () => land(v)), hit: v => { S.hit = +v; recs(`[data-hit="${v}"]`); }, openhit: () => openHit(),
  favy: v => { S.favY = v; if (S.pick2) S.pick2.keys = new Set(favList().map(x => x.key)); draw(`[data-favy="${v}"]`); paintFix(); },
  clean: v => { S.clean = v; S.binAsk = false; S.bin = new Set(v === 'dup' ? (S.twins || []).map(([a]) => a) : []); draw(`[data-clean=${v}]`); }, spacey: v => { S.spaceY = S.spaceY === +v ? 0 : +v; recl(`[data-spacey="${v}"]`); },
  bin: v => { S.bin.has(v) ? S.bin.delete(v) : S.bin.add(v); S.binAsk = false; recl(`[data-bin="${v}"]`); }, binall: () => { const l = junk()[S.clean], full = l.every(x => S.bin.has(x.key)); S.bin = new Set(full ? [] : l.map(x => x.key)); recl('[data-binall]'); }, binask: v => { S.binAsk = !!v; recl(v ? '.cf .btn' : '[data-binall]'); }, bingo: () => toBin(),
  go: v => go(+v), open: v => show('month', v), y: v => show('year', +v), all: () => show('all'), day: v => show('day', +v), layout: v => { S.layout = v; setting({ view: v }); draw('[data-layout]'); }, kind: v => { S.kind = v; draw(`[data-kind="${v}"]`); paintFix(); },
  rename: v => { S.pick2 = null; S.naming = v; S.tripForm = null; keep(() => draw('#dn')); $('#dn')?.select(); }, daycancel: () => { const k = S.naming; S.naming = ''; keep(() => draw(`[data-rename="${k}"]`)); }, daydel: () => save({ what: 'day', day: S.naming, name: '', gone: true }, `Removed the name from ${pretty(S.naming)}.`, `[data-rename="${S.naming}"]`),
  folders: () => { S.folders = !S.folders; keep(() => draw('[data-folders]')); },
  tripnew: () => { S.pick2 = null; const m = mon(S.month), x = m.days[0].d; S.tripForm = { old: null, name: '', a: dayId(m, x), b: dayId(m, Math.min(x + 2, new Date(m.y, m.m, 0).getDate())) }; S.naming = ''; keep(() => draw('#tn')); }, tripedit: v => { const t = S.trips[v]; S.pick2 = null; S.naming = ''; S.tripForm = { ...t, old: [t.a, t.b, t.name] }; keep(() => draw('#tn')); $('.tf')?.scrollIntoView({ block: 'nearest' }); },
  tripcancel: () => { S.tripForm = null; keep(() => draw('[data-tripnew]')); }, tripdel: () => save({ what: 'trip', old: S.tripForm.old, new: null, gone: true }, `Removed the name ${S.tripForm.old[2]}.`, '[data-tripnew]'), totrip: v => toTrip(v),
  fix: () => startFix([]), copyto: () => startCopy(), copyplace: async () => { const f = S.pick2; try { const { path } = await api('pick', { title: 'Choose where to put the new folder', start: f.place }); if (path && S.pick2 === f) { f.place = path; paintCopy(); } } catch (e) { say(e.message); } },
  fixone: v => { const x = byKey.get(v); $('#look').close(); if (S.page || !['month', 'day'].includes(S.view) || S.month !== x.id.slice(0, 7)) land(x.id); startFix([v]); }, pickoff: () => { S.pick2 = null; keep(() => draw(S.page === 3 ? '[data-copyto]' : '[data-more]')); },
  allpick: () => { (S.page === 3 ? favList() : itemsOf(mon(S.month), S.day).filter(x => inKind(x))).forEach(x => S.pick2.keys.add(x.key)); paintFix(); },
  look: (v, d, b) => { if (S.pick2) { const k = S.pick2.keys; k.has(v) ? k.delete(v) : k.add(v); return paintFix(); } look(v, d.fromList || b.closest('[data-list]')?.dataset.list); }, step: v => step(+v), shut: () => $('#look').close(),
  openalbum: () => { menusOff(); changeAlbum(); }, retry: () => openAlbum(),
  from: () => chooseFolder('src'), to: () => chooseFolder('dst'), startover: () => { useLayout(null); api('forget-layout', {}).catch(() => {}); relayout('[data-levels=month]'); }, renaming: () => { T.renaming = !T.renaming; form(T.renaming ? '[data-fn]' : '[data-renaming]'); },
  levels: v => { T.levels = v; relayout(`[data-levels=${v}]`); }, del: v => { T.custom.splice(+v, 1); relayout('[data-add]'); }, add: () => { T.custom.push(Object.keys(LEVEL).find(k => !T.custom.includes(k))); relayout(`[data-lv="${T.custom.length - 1}"]`); }, mode: v => { T.mode = v; relayout(`[data-mode=${v}]`); },
  year: v => { T.open[v] = !T.open[v]; rows(`[data-year="${v}"]`); }, row: v => { const was = T.row; T.row = T.row === v ? '' : v; rows(T.row === '' ? `[data-row="${was}"]` : '#side .kraft'); }, notes: () => { T.notes = !T.notes; foot('[data-notes]'); }, start: () => startSort(), carryon: () => carryOn(),
  choice: v => { if (v === 'gone') return removeOld(); T.choice = v; foot('#foot button'); }, again: () => { Object.assign(T, { stage: 'idle', plan: null, choice: '', row: '', mode: 'copy', result: null, src: '' }); draw('[data-from]'); }, show: () => { S.view = 'year'; S.year = latest(); const back = T.stage === 'stopped' ? null : { stage: 'idle', plan: null, choice: '', row: '', mode: 'copy', result: null, src: '' }; go(0, '.years [aria-current]'); if (back) Object.assign(T, back); },
  run: v => { S.runId = +v; S.oldAsk = false; loadRun().then(() => { const y = $('.hist').scrollTop; draw(`[data-run="${v}"]`); $('.hist').scrollTop = y; }).catch(e => say(e.message)); }, undo: () => undoRun(), oldask: v => { S.oldAsk = !!v; draw(v ? '[data-oldask]' : '[data-oldask="1"]'); }, oldgo: () => removeOldRun(), stopjob: v => api('stop', { job: +v }).catch(() => {}),
};
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b?.matches('[data-more]') && !e.target.closest('.mockm')) menusOff(); if (!b || b.disabled) return; const d = b.dataset;
  if (e.target.closest('.hrt') && d.look && !S.pick2) return heartIt(d.look); if ('more' in d) return menu(b);
  if (!turning && !b.hasAttribute('aria-current')) { if (b.matches('.bm')) sfx.play('tab'); else if (b.matches('.yt, .older button')) sfx.play('year'); }
  if (b.id === 'run') return void api('stop', { job: T.job }).then(() => { b.disabled = true; b.textContent = 'Stopping'; });
  const k = Object.keys(d).find(k => Object.hasOwn(CLICKS, k)); if (k) CLICKS[k](d[k], d, b);
});
document.addEventListener('input', e => {
  const t = e.target, d = t.dataset; if (t.closest('#df, #tf')) livePreview(); if (t.id === 'md') paintFix(); if (t.id === 'cn') paintCopy(); if (t.id === 'find') { clearTimeout(searchTimer); searchTimer = setTimeout(() => searching(t.value.trim()), 90); }
  if (t.id === 'cam') { S.cam = t.value; keep(() => draw('#cam')); paintFix(); } if (t.id === 'pof') { sheet.of = t.value; sheet.turn = 0; drawSheet('#pof'); }
  if (t.id === 'askdel') setting({ ask: S.ask = t.checked }); if (t.id === 'motion') setting({ motion: moving = t.checked }); if (t.id === 'sound') { setting({ sound: sfx.on = t.checked }); sfx.play('tab'); }
  if (t.id === 'fm') { T.fm = t.value; if (T.fm === 'mine' && T.names.photos === 'Photos' && T.names.videos === 'Videos') Object.assign(T.names, { photos: 'Pics', videos: 'Vids' }); relayout('#fm'); } if (t.id === 'fd') { T.fd = t.value; relayout('#fd'); }
  if (d.lv) { T.custom[+d.lv] = t.value; relayout(`[data-lv="${d.lv}"]`); } if (d.sep) { T.sep[d.sep] = t.checked; relayout(`[data-sep=${d.sep}]`); } if (d.fn) { T.names[d.fn] = t.value; planSoon(450); foot(); }
});
// Dropping a folder anywhere on the Sort page. The window hears about the drop too, and calls dropped() with the full path.
const hasFiles = e => [...(e.dataTransfer?.types || [])].includes('Files'), dropGlow = on => book.classList.toggle('dropping', on);
document.addEventListener('dragover', e => { if (!hasFiles(e)) return; e.preventDefault(); const ok = S.page === 1 && !locked(); e.dataTransfer.dropEffect = ok ? 'copy' : 'none'; dropGlow(ok); });
document.addEventListener('dragleave', e => { if (!e.relatedTarget) dropGlow(false); });
document.addEventListener('drop', e => { if (!hasFiles(e)) return; e.preventDefault(); dropGlow(false); if (!HOME.picker && S.page === 1) say('Dropping folders works in Scrapbook\'s own window.'); });
const label = () => { $('#motion').checked = moving; $('#sound').checked = sfx.on; $('#askdel').checked = S.ask; };
(async () => {
  document.documentElement.style.setProperty('--tear', jag(0)); fitBig(); sfx.load().catch(() => {});
  const s = await api('state'), o = s.settings; HOME = s; TODAY = s.today; S.ask = o.ask; sfx.on = o.sound; moving = o.motion ?? !matchMedia('(prefers-reduced-motion: reduce)').matches; S.layout = o.view === 'cal' ? 'cal' : 'six'; S.root = o.album; useLayout(o.layout); T.dst = o.album; label(); $('#albumat').textContent = o.album || 'None yet';
  if (o.album) await openAlbum(); else { S.loaded = true; draw(); }
})().catch(e => { draw(); say(e.message); });
