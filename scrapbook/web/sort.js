'use strict';
/* Sort: choices on the left, the folders you'll get on the right. */
const LEVEL = { year: 'Year', month: 'Month', date: 'Date', camera: 'Camera' };
const FM = { full: m => `${m.id} ${NAMES[m.m - 1]}`, num: m => `${pad(m.m)} ${NAMES[m.m - 1]}`, name: m => NAMES[m.m - 1], mine: m => `${pad(m.m)}-00-${m.y} (${['Jan.', 'Feb.', 'Mar.', 'Apr.', 'May', 'June', 'July', 'Aug.', 'Sept.', 'Oct.', 'Nov.', 'Dec.'][m.m - 1]} ${m.y})` };
const FD = { iso: (m, d) => `${m.id}-${pad(d)}`, us: (m, d) => `${pad(m.m)}-${pad(d)}-${m.y}`, eu: (m, d) => `${pad(d)}-${pad(m.m)}-${m.y}`, word: (m, d) => `${NAMES[m.m - 1]} ${d}`, day: (m, d) => pad(d) };
const samples = (F, ...a) => Object.fromEntries(Object.entries(F).map(([k, f]) => [k, f(...a)]));
const START = { levels: 'month', custom: ['year', 'month', 'camera'], fm: 'full', fd: 'iso', sep: { videos: true, shots: true, saved: true }, names: { photos: 'Photos', videos: 'Videos', shots: 'Screenshots', saved: 'Saved' } };
const T = { src: '', dst: '', mode: 'copy', ...structuredClone(START), renaming: false, stage: 'idle', plan: null, error: '', p: 0, of: 0, secs: 0, open: {}, row: '', notes: false, choice: '', result: null, last: false };
const levels = () => ({ month: ['year', 'month'], date: ['year', 'month', 'date'], custom: T.custom }[T.levels]);
const layoutNow = () => ({ levels: levels(), month: T.fm, date: T.fd, apart: Object.keys(T.sep).filter(k => T.sep[k]), names: T.names }), anySep = () => Object.values(T.sep).some(Boolean);
function useLayout(l) { // the last sort's choices. Move is never remembered: every sort starts on Copy.
  Object.assign(T, structuredClone(START)); T.last = !!l; if (!l) return; const v = l.levels.join();
  T.levels = v === 'year,month' ? 'month' : v === 'year,month,date' ? 'date' : 'custom'; if (T.levels === 'custom') T.custom = [...l.levels];
  T.fm = l.month; T.fd = l.date; for (const k in T.sep) T.sep[k] = l.apart.includes(k); T.names = { ...T.names, ...l.names }; T.last = JSON.stringify(layoutNow()) !== FRESH;
}
const FRESH = JSON.stringify(layoutNow()), busySort = () => ['copying', 'removing'].includes(T.stage), locked = () => busySort() || ['done', 'stopped'].includes(T.stage);
function formHTML() {
  const now = monthOf(TODAY), lv = levels(), own = [['videos', 'Videos'], ['shots', 'Screenshots'], ['saved', 'Chat photos']], named = [['photos', 'Photos'], ...own.filter(([k]) => T.sep[k])], loose = T.plan?.rows.flatMap(r => r.loose) || [], mess = even(loose, 4), spot = p => p ? `<span class="path">${esc(p)}</span>` : '<span class="small pickone">Choose a folder</span>';
  return `<fieldset class="form" ${locked() ? 'disabled' : ''}><legend class="sr">Sorting choices</legend>
    <div class="route"><div class="place" id="drop"><div class="mess" aria-hidden="true">${mess.length === 4 ? mess.map(k => `<img src="${small(k)}" alt="">`).join('') : '<i></i><i></i><i></i><i></i>'}</div><div><span class="lab">From</span>${spot(T.src)}${T.plan ? `<span class="small">${many(T.plan.found, 'photo or video', 'photos and videos')}</span>` : ''}<button class="link" type="button" data-from>${folderI}${T.src ? 'Change' : 'Choose'}</button>${locked() ? '' : '<span class="small">or drop one here</span>'}</div></div>
      ${art(arrow, '')}
      <div class="place"><div class="neat" aria-hidden="true">${bare() ? '<i></i>' : `<img src="${small(picks(filled().at(-1))[0])}" alt="">`}</div><div><span class="lab">To</span>${spot(T.dst)}${T.plan ? `<span class="small">${size(T.plan.free)} free</span>` : ''}<button class="link" type="button" data-to>${folderI}${T.dst ? 'Change' : 'Choose'}</button></div></div></div>
    <div class="line"><span class="lab">Folders</span><div><div class="seg">${Object.entries({ month: 'Year &gt; Month', date: 'Year &gt; Month &gt; Date', custom: 'Custom' }).map(([k, n]) => `<button type="button" data-levels="${k}" aria-pressed="${T.levels === k}">${n}</button>`).join('')}</div>
      ${T.levels === 'custom' ? `<ol class="lv">${T.custom.map((l, i) => `<li><select data-lv="${i}" aria-label="Folder level ${i + 1}">${opts(Object.fromEntries(Object.entries(LEVEL).filter(([k]) => k === l || !T.custom.includes(k))), l)}</select>${T.custom.length > 1 ? `<button class="link" type="button" data-del="${i}">Remove</button>` : ''}</li>`).join('')}</ol>${T.custom.length < 4 ? '<button class="link" type="button" data-add>Add a folder level</button>' : ''}` : ''}
      <div class="two">${lv.includes('month') ? `<label>Month folders look like<select id="fm">${opts(samples(FM, now), T.fm)}</select></label>` : ''}${lv.includes('date') ? `<label>Date folders look like<select id="fd">${opts(samples(FD, now, +TODAY.slice(8)), T.fd)}</select></label>` : ''}</div></div></div>
    <div class="line"><span class="lab">Keep apart</span><div><div class="apart">${own.map(([k, n]) => `<label class="check"><input type="checkbox" data-sep="${k}" ${T.sep[k] ? 'checked' : ''}>${n}</label>`).join('')}${anySep() ? `<button class="pencilled" type="button" data-renaming aria-expanded="${T.renaming}">${pencil}rename</button>` : ''}</div>
      ${T.renaming && anySep() ? `<div class="four">${named.map(([k, n]) => `<label>${n}<input type="text" data-fn="${k}" maxlength="60" value="${esc(T.names[k])}"></label>`).join('')}</div>` : ''}</div></div>
    <div class="line"><span class="lab">Copy or move</span><div class="how">${[['copy', 'Copy', 'Your files stay in both places'], ['move', 'Move', 'Your files leave the old folder']].map(([k, t, n]) => `<button type="button" data-mode="${k}" aria-pressed="${T.mode === k}"><b>${t}</b><span>${n}</span></button>`).join('')}<p class="small">${T.mode === 'copy' ? 'After every copy is checked, you can remove the files from the old folder.' : 'Each file is checked in its new folder before it leaves the old one.'}</p></div></div>${T.last && !locked() ? `<p class="small lastly">Set up like your last sort. <button class="link" type="button" data-startover>Use defaults</button></p>` : ''}
  </fieldset>`;
}
const LISTS_ = { same: ['duplicates', 'Exactly the same as a file that is already in the album, or on its way there. They stay where they are.', 'same as '], guess: ['no date inside', 'These files don\'t say when they were taken, so Scrapbook uses the day they were last changed. You can fix a date in the album later.', 'goes to '], left: ['left alone', 'Scrapbook doesn\'t touch these.', ''], skipped: ['skipped', 'These files stayed as they were.', ''] };
function listHTML(k) {
  const [title, why, before] = LISTS_[k], l = k === 'skipped' ? { n: T.result.skipped.length, list: T.result.skipped.map(([n, w]) => ['', n, w]) } : T.plan[k];
  return `<div class="inhead"><button class="kraft" data-row="${k}">Back to folders</button></div>${words(...title.split(' '))}<p class="small" style="margin-top:10px">${why}</p><div class="list"><ul class="filel">${l.list.map(([id, name, note]) => `<li>${id ? pic(id, 'loading="lazy"') : '<i></i>'}<span><b>${esc(name)}</b><span class="small">${before}${esc(note)}</span></span></li>`).join('')}</ul>${l.n > l.list.length ? `<p class="small">and ${num(l.n - l.list.length)} more</p>` : ''}</div>`;
}
const splitYear = f => { const at = f.search(/[\\/]/); return /^\d{4}[\\/]/.test(f) ? [f.slice(0, 4), f.slice(at + 1)] : ['', f]; };
function rowsHTML() {
  let out = '', last = null; const rows = T.plan.rows;
  rows.forEach((r, i) => {
    const [y, name] = splitYear(r.folder);
    if (y && y !== last) { const all = rows.filter(x => splitYear(x.folder)[0] === y); out += `<tr class="year"><th scope="rowgroup"><button data-year="${y}" aria-expanded="${!!T.open[y]}">${chev}${y}</button></th><td>${num(total(all, 'p'))}</td><td>${num(total(all, 'v'))}</td><td class="st" data-yr="${y}"></td></tr>`; } last = y;
    if (y && !T.open[y]) return;
    out += `<tr class="mon${y ? ' in' : ''}"><th scope="row"><button data-row="${i}" aria-label="${esc(name)}, see before and after">${r.loose[0] ? `<img src="${small(r.loose[0])}" alt="" width="32" height="32" loading="lazy">` : ''}<span>${esc(name === '.' ? 'The album folder' : name)}</span></button></th><td>${num(r.p)}</td><td>${num(r.v)}</td><td class="st" data-i="${i}"></td></tr>`;
  }); return out;
}
function insideHTML(r) { // one folder's files, loose and then sorted
  const [, name] = splitYear(r.folder);
  return `<div class="inhead"><button class="kraft" data-row="${T.row}">Back to folders</button></div>
    <div class="list ba"><h3>Before <span class="small">${many(r.p + r.v, 'file')}, loose in <span class="path">${esc(T.src)}</span></span></h3>
      <div class="loose">${r.loose.map((k, i) => `<img src="${small(k)}" alt="" style="rotate:${[-9, 6, -4, 11, -12, 5, -7, 9, -5][i]}deg;translate:0 ${[4, -3, 7, 0, 5, -4, 6, 1, 4][i]}px">`).join('')}</div>
      <h3>${T.stage === 'done' ? 'Now' : 'After'} <span class="path">${esc(name)}</span></h3>
      <ul class="into">${r.subs.map(s => `<li><div>${fold}<b>${esc(s.name || 'All files together')}</b><span class="small">${many(s.n, 'file')}</span></div><div class="strip">${s.show.map(([k, v]) => `<span class="${v ? 'video' : 'photo'}"><img src="${small(k)}" alt="">${v ? `<i>${play}</i>` : ''}</span>`).join('')}</div></li>`).join('')}</ul></div>`;
}
function sideHTML() {
  if (T.row in LISTS_ && (T.plan || T.result)) return listHTML(T.row); if (T.plan?.rows[T.row]) return insideHTML(T.plan.rows[T.row]);
  const head = words('your', 'folders');
  if (T.stage === 'looking' && !T.plan) return `${head}<p class="hand none" id="lookn">looking through your files</p>`;
  if (!T.plan) return `${head}<div class="hello tellme"><p>${T.error ? esc(T.error) : !T.src ? 'Choose the messy folder first. You\'ll see every new folder here before anything changes.' : 'Now choose where the album goes.'}</p></div>`;
  if (!T.plan.files) return `${head}<div class="hello tellme"><p>There is nothing new to sort. ${T.plan.same.n ? `${many(T.plan.same.n, 'file is', 'files are')} already in the album.` : 'No photos or videos were found in this folder.'}</p></div>`;
  return `${head}<p class="small eg"><span class="path">${esc(T.plan.example)}</span></p><div class="list"><table><thead><tr><th scope="col">Folder</th><th scope="col">Photos</th><th scope="col">Videos</th><td class="st"></td></tr></thead><tbody id="rows">${rowsHTML()}</tbody></table></div>`;
}
function footHTML() {
  const p = T.plan, r = T.result, word = T.mode === 'copy' ? 'Copy' : 'Move', notes = l => `<ul class="notes">${l.map(([k, t]) => `<li>${t}<button class="link" data-row="${k}">Review</button></li>`).join('')}</ul>`;
  if (T.stage === 'idle' || T.stage === 'looking' || T.stage === 'ready') {
    if (!p) return ''; const l = [['same', p.same.n && `${many(p.same.n, 'is an exact duplicate', 'are exact duplicates')}`], ['left', p.left.n && `${many(p.left.n, 'is left alone', 'are left alone')}`], ['guess', p.guess.n && `${many(p.guess.n, 'has', 'have')} no date inside`]].filter(x => x[1]), out = p.same.n + p.left.n, tight = p.needs > p.free;
    return `<div><b class="sum">${p.files ? `${many(p.files, 'file')}, ${size(p.bytes)}` : 'Nothing new to sort'}</b>${l.length ? `<button class="link" data-notes aria-expanded="${T.notes}">${out ? `${many(out, 'file')} won't be included` : `${many(p.guess.n, 'file has', 'files have')} no date inside`}</button>` : ''}${tight ? '<span class="small bad">There isn\'t enough free space for these.</span>' : ''}</div>${p.files ? `<button class="btn main big" data-start ${T.stage === 'ready' && !tight ? '' : 'disabled'}>${T.stage === 'looking' ? 'Updating' : `${word} ${many(p.files, 'file')}`}</button>` : ''}${T.notes && l.length ? notes(l) : ''}`;
  }
  if (T.stage === 'copying' || T.stage === 'removing') return `<div class="prog"><div class="between"><b class="sum" id="num"></b><span class="small" id="left"></span></div><div class="bar" id="barbox" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="100"><div id="bar"></div></div></div><button class="btn big" id="run">Stop</button>`;
  const skipped = r.skipped?.length ? `<button class="link" data-row="skipped">${many(r.skipped.length, 'file was skipped', 'files were skipped')}</button>` : '';
  if (T.stage === 'stopped') return `<div><b class="sum">Stopped after ${many(r.count, 'file')}</b><p class="small">${r.note && !/^You/.test(r.note) ? esc(r.note) : 'Finished files are safe. You can carry on, or undo this in History.'}</p></div><div class="acts"><button class="btn" data-show>See the album</button><button class="btn main" data-carryon>Continue</button></div>`;
  const done = (t, s) => `<div><b class="sum">${t}</b><p class="small">${s} ${skipped}</p></div><div class="acts"><button class="btn" data-again>Sort more</button><button class="btn main" data-show>See the album</button></div>`;
  if (T.choice === 'ask') return `<div><b class="sum">Remove ${many(r.count, 'file')} from the old folder?</b><p class="small">Every copy is checked again first. The files in ${esc(T.src)} go to the Recycle Bin.</p></div><div class="acts"><button class="btn" data-choice="">Go back</button><button class="btn danger" data-choice="gone">Remove files</button></div>`;
  if (T.mode === 'move') return done(`${many(r.count, 'file was', 'files were')} moved`, 'You can undo this in History.');
  if (T.choice === 'gone') return done(`${many(T.gone.count, 'file')} removed from the old folder`, `They're in the Recycle Bin. You can undo this in History.${T.gone.skipped.length ? ` ${many(T.gone.skipped.length, 'file was', 'files were')} kept: ${esc(T.gone.skipped[0][1])}.` : ''}`);
  if (T.choice === 'keep') return done('Your files are in both places', 'You can clear the old folder later in History.');
  return `<div><b class="sum">Every copy matches</b><p class="small">Still need them in the old folder? Removing them frees ${size(r.bytes)}. ${skipped}</p></div><div class="acts"><button class="btn" data-choice="ask">Remove from old folder</button><button class="btn main" data-choice="keep">Keep both</button></div>`;
}
const stampHTML = () => T.stage === 'done' && T.result.count ? `<div class="stamp">${T.mode === 'move' ? 'MOVED' : 'COPIED &amp; CHECKED'}<small>${SHORT[+TODAY.slice(5, 7) - 1].toUpperCase()} ${+TODAY.slice(8)} ${TODAY.slice(0, 4)}</small></div>` : '';
const sortPage = () => [`${words('sort', 'photos')}<div id="form">${formHTML()}</div><div class="scraps" aria-hidden="true"><div class="black">${cams}</div><div class="mothy">${moth}</div></div>`,
  `<div id="stampbox">${stampHTML()}</div><div class="col"><div id="side">${sideHTML()}</div><div class="foot" id="foot">${footHTML()}</div></div>`];

/* ----- doing it ----- */
const onSort = () => S.page === 1 && $('#form');
const rows = f => { if (!onSort()) return; const l = $('#side .list'), y = l ? l.scrollTop : 0, was = T.shown; $('#side').innerHTML = sideHTML(); if (was === T.row && $('#side .list')) $('#side .list').scrollTop = y; T.shown = T.row; $('#side').classList.toggle('stale', T.stage === 'looking' && !!T.plan); showStatus(); if (f) $(f)?.focus({ preventScroll: true }); };
const foot = f => { if (!onSort()) return; $('#foot').innerHTML = footHTML(); showStatus(); if (f) $(f)?.focus({ preventScroll: true }); };
const form = f => { if (!onSort()) return; const y = $('#form').scrollTop; $('#form').innerHTML = formHTML(); $('#form').scrollTop = y; rows(f); foot(); };
let planning = 0, planTimer;
function planSoon(ms = 0) { clearTimeout(planTimer); const n = ++planning; if (T.src && T.dst) T.stage = 'looking'; planTimer = setTimeout(() => planNow(n), ms); }
async function planNow(n = ++planning, again = false) {
  if (!T.src || !T.dst) { T.stage = 'idle'; T.plan = null; T.error = ''; form(); return false; }
  T.stage = 'looking'; T.error = ''; foot(); if (!T.plan) rows();
  while (T.running) { api('stop', { job: T.running }).catch(() => {}); await pause(60); if (n !== planning) return false; }
  T.running = -1;
  try {
    const job = await run('plan', { source: T.src, album: T.dst, mode: T.mode, layout: layoutNow(), again }, j => { T.running = j.id; if ($('#lookn') && j.done) $('#lookn').textContent = j.total ? `comparing files, ${num(j.done)} of ${num(j.total)}` : `looking through your files, ${num(j.done)} so far`; });
    if (n !== planning || job.state !== 'done') return false;
    const first = !T.plan; T.plan = job.result; T.stage = 'ready'; if (first || T.row !== '') T.row = ''; if (first) { const y = T.plan.rows.map(r => splitYear(r.folder)[0]).filter(Boolean).at(-1); T.open = y ? { [y]: true } : {}; }
    if (document.activeElement?.closest?.('#form')) { rows(); foot(); if (first) { const a = document.activeElement; if (!a.matches('input[type=text], select')) form(); } } else form(); return true;
  } catch (e) { if (n === planning) { T.plan = null; T.stage = 'idle'; T.error = e.message; rows(); foot(); } return false; } finally { T.running = 0; }
}
async function startSort() {
  T.stage = 'copying'; T.p = T.secs = 0; T.of = T.plan.files; T.choice = ''; T.row = ''; form(); $('#run')?.focus(); sfx.play('flip', 1);
  try {
    const job = await run('sort', {}, j => { T.job = j.id; if (j.total) { T.p = j.done; T.of = j.total; } T.secs = j.seconds; showStatus(true); }), r = job.result;
    if (!r) throw new Error('It was stopped before anything changed.'); T.result = r; T.stage = r.state === 'done' ? 'done' : 'stopped'; T.p = T.stage === 'done' ? T.of : r.count; T.last = true; S.runs = null; await reload(); S.year = latest(); form(); if (onSort()) { $('#stampbox').innerHTML = stampHTML(); stamp(); }
  } catch (e) { T.stage = 'idle'; T.plan = null; T.error = e.message; form(); planSoon(); say(e.message); }
}
async function carryOn() { T.plan = null; if (await planNow(++planning, true)) { if (T.plan.files) startSort(); } }
async function removeOld() {
  T.stage = 'removing'; T.p = T.secs = 0; T.of = T.result.count; foot();
  try { const job = await run('remove', { run: T.result.run }, j => { T.job = j.id; T.p = j.done; T.of = j.total || T.of; T.secs = j.seconds; showStatus(); }); T.gone = job.result; T.choice = 'gone'; S.runs = null; } catch (e) { T.choice = ''; say(e.message); }
  T.stage = 'done'; foot('#foot button');
}
function stamp() { const s = $('.stamp'); if (s && moving) s.animate([{ transform: 'scale(1.5)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }], { duration: 220, easing: 'cubic-bezier(.23,1,.32,1)' }); }
function showStatus(fresh) { // ticks, progress bar and counts
  if (!onSort() || !T.plan) return; const on = T.stage !== 'ready' && T.stage !== 'looking' && T.stage !== 'idle', files = T.stage === 'done' || T.stage === 'removing' ? Infinity : T.p; let sum = 0;
  const done = T.plan.rows.map(r => (sum += r.n) <= files && on), now = T.stage === 'copying' ? done.indexOf(false) : -1;
  document.querySelectorAll('#rows .st[data-i]').forEach(td => set(td, done[td.dataset.i], +td.dataset.i === now));
  document.querySelectorAll('#rows .st[data-yr]').forEach(td => { const ix = T.plan.rows.map((r, i) => splitYear(r.folder)[0] === td.dataset.yr ? i : -1).filter(i => i >= 0); set(td, ix.every(i => done[i]), ix.includes(now)); });
  function set(td, ok, busy) { const v = ok ? 'ok' : busy ? 'busy' : ''; if (td.dataset.v === v) return; td.dataset.v = v; td.innerHTML = ok ? tick : busy ? '<span class="dot" role="img" aria-label="Working on it"></span>' : ''; if (ok && fresh && moving) td.firstChild.animate([{ transform: 'scale(.6)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }], { duration: 180, easing: 'cubic-bezier(.23,1,.32,1)' }); }
  if ($('#bar')) { const pc = T.of ? T.p / T.of * 100 : 0, rest = T.p > 3 && T.secs > 3 ? T.secs / T.p * (T.of - T.p) : 0; $('#bar').style.width = `${pc}%`; $('#barbox').setAttribute('aria-valuenow', Math.round(pc)); $('#num').textContent = T.stage === 'removing' ? `${num(T.p)} of ${num(T.of)} checked again` : T.p < T.of || !T.of ? `${num(T.p)} of ${num(T.of)} ${T.mode === 'move' ? 'moved' : 'copied'}` : 'Opening the album'; $('#left').textContent = !rest ? '' : rest < 60 ? 'Less than a minute left' : `About ${Math.ceil(rest / 60)} min left`; }
}
async function chooseFolder(which) {
  try { const { path } = await api('pick', { title: which === 'src' ? 'Choose the messy folder' : 'Choose where the album goes', start: T[which] }); if (path) useFolder(which, path); } catch (e) { say(e.message); }
}
function useFolder(which, path) { T[which] = path; T.plan = null; T.row = ''; T.error = ''; form(which === 'src' ? '[data-from]' : '[data-to]'); planSoon(); }
window.dropped = async found => { // called by the window, which knows where the folder is
  dropGlow(false); if (S.page !== 1 || locked()) return; if (found.length !== 1) return say(found.length ? 'Drop one folder at a time.' : 'That can\'t be used. Drop a folder from File Explorer.');
  try { useFolder('src', (await api('dropped', { path: found[0] })).path); } catch (e) { say(e.message); }
};
const relayout = f => { form(f); planSoon(120); };
