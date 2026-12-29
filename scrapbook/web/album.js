'use strict';
/* The album: years, months, days, and forms for names, trips and dates. */
const isNew = m => S.fresh.has(m.id) ? '<span class="new">new</span>' : '';
const cell = (m, i) => m.p + m.v ? `<button class="snap" data-open="${m.id}" style="--r:${[-1.6, 1.2, -.7, 1.5, -1.1, .8][i % 6]}deg">${pic(picks(m)[0])}<span class="cap">${lower(NAMES[m.m - 1])}</span><span class="n">${num(m.p + m.v)}</span>${isNew(m)}</button>` : `<div class="gap"><span class="cap">${lower(NAMES[m.m - 1])}</span></div>`;
const half = { // each draws six months onto one page
  six: ms => `<div class="six">${ms.map(cell).join('')}</div>`,
  cal: ms => `<div class="cals">${ms.map(m => { const lead = new Date(m.y, m.m - 1, 1).getDay(), len = new Date(m.y, m.m, 0).getDate(), by = Object.fromEntries(m.days.map(d => [d.d, d.p + d.v])), any = m.p + m.v, t = any ? 'button' : 'div';
    return `<${t} class="mini" ${any ? `data-open="${m.id}" aria-label="${NAMES[m.m - 1]}, ${many(any, 'file')}"` : ''}><span class="mn">${NAMES[m.m - 1]}</span>${isNew(m)}<span class="dg">${'<i></i>'.repeat(lead)}${Array.from({ length: len }, (_, i) => `<i class="${!by[i + 1] ? '' : by[i + 1] > 14 ? 'd3' : by[i + 1] > 6 ? 'd2' : 'd1'}">${i + 1}</i>`).join('')}</span></${t}>`; }).join('')}</div>`
};
const counts = ms => `<p class="tot">${many(total(ms, 'p'), 'photo')}, ${many(total(ms, 'v'), 'video')}</p>`;
function yearPage() {
  const ms = yearOf(S.year), other = S.layout === 'cal' ? 'six' : 'cal';
  return [`<div class="ahead">${words(String(S.year))}${pastYears().length ? `<button class="scrap" data-today>${calI}On this day</button>` : ''}</div>` + half[S.layout](ms.slice(0, 6)),
    `<div class="ahead end">${counts(ms)}<button class="scrap" data-layout="${other}">${other === 'cal' ? calI + 'Calendar' : photoI + 'Photos'}</button></div>` + half[S.layout](ms.slice(6))];
}
const cover = (y, xl) => { const ms = yearOf(y); return `<button class="cover${xl ? ' xl' : ''}" data-y="${y}">${pic(picks(ms.reduce((a, b) => b.p + b.v > a.p + a.v ? b : a))[0])}<span class="plate">${y}</span><span class="n">${many(total(ms, 'p') + total(ms, 'v'), 'file')}</span></button>`; };
function allPage() {
  const ys = yearsNow().reverse(), first = `<div class="ahead">${words('all', 'years')}</div>${cover(ys[0], true)}`, rest = ys.slice(1);
  if (ys.length <= 6) return [first, `<div class="ahead end">${counts(filled())}</div><div class="covers">${rest.map(y => cover(y)).join('')}</div>`];
  const tens = [...new Set(rest.map(y => Math.floor(y / 10) * 10))];
  return [first, `<div class="col"><div class="ahead end">${counts(filled())}</div><div class="list">${tens.map(t => `<section class="ten"><h3 class="hand">${t}s</h3><div class="covers sm">${rest.filter(y => y >= t && y < t + 10).map(y => cover(y)).join('')}</div></section>`).join('')}</div></div>`];
}
const print = (x, s, cap = '', t = '') => `<figure class="print" style="${s}">${t}${pic(x)}<figcaption>${esc(cap)}</figcaption></figure>`;
const tp = [tape('left:26%;top:-14px;rotate:-5deg'), tape('right:-22px;top:-5px;rotate:38deg', 'plum'), tape('left:-26px;top:-2px;rotate:-40deg', 'mustard')];
const spread = (xs, spots, cap, w = 40) => xs.map((x, i) => print(x, `width:${w}%;left:${spots[i][0]}%;top:${spots[i][1]}%;--r:${spots[i][2]}deg`, cap(x), tp[(i + xs.length) % 3])).join('');
const twoPrints = (xs, cap = x => lower(pretty(x.id))) => `<div class="album pair">${spread(xs.slice(0, 2), [[2, 1, -5], [52, 7, 4]], cap)}</div><div class="album pair second">${spread(xs.slice(2, 4), [[7, 2, 3], [55, 0, -4]], cap)}</div>`;
const thumb = x => `<button class="th ${x.kind}" data-look="${x.key}" ${S.pick2 ? `aria-pressed="${S.pick2.keys.has(x.key)}"` : ''} aria-label="${{ photo: 'Photo', video: 'Video', shot: 'Screenshot', saved: 'Saved photo' }[x.kind]}, ${clock(x.t)}">${pic(x, 'loading="lazy"')}${x.vid ? `<span class="mark">${play}${x.secs ? length(x.secs) : ''}</span>` : x.kind === 'saved' ? `<span class="mark">${bubble}</span>` : ''}${S.pick2 ? '' : `<span class="hrt${S.fav.has(x.key) ? ' on' : ''}" title="Favorite">${heart}</span>`}</button>`;
function chips(list) {
  const here = [...new Set(list.map(x => x.cam))].filter(Boolean).sort(); if (S.cam && !here.includes(S.cam)) here.push(S.cam);
  return `<div class="kinds" role="group" aria-label="Show">${Object.entries(KINDS).map(([k, n]) => { const c = list.filter(x => inKind(x, k)).length; return c || S.kind === k ? `<button data-kind="${k}" aria-pressed="${S.kind === k}">${n} <b>${num(c)}</b></button>` : ''; }).join('')}${here.length ? `<select id="cam" aria-label="Camera">${opts({ '': 'All cameras', ...Object.fromEntries(here.map(c => [c, c])) }, S.cam)}</select>` : ''}${S.view === 'month' ? `<button class="scrap" data-folders>${S.folders ? photoI + 'Show photos' : folderI + 'Show folders'}</button>` : ''}</div>`;
}
function nameHTML(m, d) {
  const key = dayId(m, d), n = nameOf(m, d), day = `${NAMES[m.m - 1]} ${d}`; if (S.naming === key) return '';
  return n ? `<button class="named" data-rename="${key}" aria-label="${esc(n)}. Rename ${day}">${esc(n)}</button>` : `<button class="pencilled addn" data-rename="${key}" aria-label="Add a name to ${day}">${pencil}add a name</button>`;
}
const formEnd = (go, cancel, gone = '') => `<p class="err" id="te" role="alert"></p><div class="wide-l" id="pvbox"></div><div class="acts"><button class="btn main" type="submit">${go}</button><button class="btn" type="button" ${cancel}>Cancel</button>${gone}</div>`;
const dayForm = (m, d) => { const n = nameOf(m, d); return S.naming !== dayId(m, d) ? '' : `<form class="tf" id="df"><label class="wide-l">Name for ${NAMES[m.m - 1]} ${d}<input type="text" id="dn" maxlength="60" placeholder="Name this day" value="${esc(n)}" autocomplete="off"></label>${formEnd('Update folder', 'data-daycancel', n ? '<button class="link" type="button" data-daydel>Remove name</button>' : '')}</form>`; };
function tripForm() {
  const f = S.tripForm; if (!f) return '';
  return `<form class="tf" id="tf"><label class="wide-l">Name<input type="text" id="tn" maxlength="60" placeholder="Beach week" value="${esc(f.name)}" autocomplete="off"></label><label>First day<input type="date" id="ta" required value="${f.a}"></label><label>Last day<input type="date" id="tb" required value="${f.b}"></label>${formEnd('Update folders', 'data-tripcancel', f.old ? '<button class="link" type="button" data-tripdel>Remove name</button>' : '')}</form>`;
}
const moreMenu = w => `<span class="morew"><button class="scrap" data-more aria-expanded="false">More${moreI}</button><span class="menu" hidden><button data-fix>${calI}Fix dates</button><button data-copyto>${copyI}Copy to a folder</button><button data-sheet="${w}">${printI}Print a page</button><button data-reveal="${w}">${folderI}Open folder</button></span></span>`;

function monthPage() {
  const m = mon(S.month), all = filled(), at = all.indexOf(m), trips = tripsIn(m), pre = all[at - 1], next = all[at + 1], files = m.days.flatMap(d => d.items);
  const secs = m.days.map(d => ({ d, on: d.items.filter(x => inKind(x)) })).filter(x => x.on.length), step = (x, way, art) => x ? `<button class="scrap nav" data-open="${x.id}" aria-label="${way}: ${NAMES[x.m - 1]} ${x.y}">${way === 'Earlier' ? art : ''}${short(x)} ${x.y}${way === 'Later' ? art : ''}</button>` : '';
  const day = ({ d, on }, i) => {
    const id = dayId(m, d.d), t = tripOf(id), was = i ? tripOf(dayId(m, secs[i - 1].d.d)) : null, nx = secs[i + 1] ? tripOf(dayId(m, secs[i + 1].d.d)) : null, cap = on.length > 100 ? 12 : 6, n = S.trips.indexOf(t);
    return `${t && t !== was ? `<div class="trip"><div class="th-row"><b class="hand">${esc(t.name)}</b><span class="small">${spanOf(t)}</span><button class="pencilled playt" data-reel="trip:${n}" aria-label="Play ${esc(t.name)} as a slideshow">${playI}play</button><button class="pencilled" data-tripedit="${n}" aria-label="Edit ${esc(t.name)}">${pencil}edit</button></div>` : ''}<section data-sec="${d.d}"><div class="dh"><button class="date-b" data-day="${d.d}">${short(m)} ${d.d}</button><span class="small">${weekday(m, d.d)}</span>${nameHTML(m, d.d)}</div>${dayForm(m, d.d)}<div class="sheet">${even(on, on.length > cap ? cap - 1 : cap).map(thumb).join('')}${on.length > cap ? `<button class="th rest" data-day="${d.d}" aria-label="See all ${on.length}"><span>See all<b>${num(on.length)}</b></span></button>` : ''}</div></section>${t && t !== nx ? '</div>' : ''}`;
  };
  return [`<div class="lcol"><div class="turn"><button class="kraft" data-y="${m.y}">Back to ${m.y}</button><span></span>${step(pre, 'Earlier', left)}${step(next, 'Later', right)}</div>
    ${words(lower(NAMES[m.m - 1]), String(m.y))}
    ${trips.length ? `<div class="labels">${trips.slice(0, 2).map((t, i) => torn(`<button class="hand" data-totrip="${t.a}">${esc(t.name)}</button><span class="small">${spanOf(t)}</span>`, `rotate:${i ? 1 : -1.5}deg`)).join('')}</div>` : ''}
    ${chips(files)}${S.folders ? folderHTML(m) : twoPrints(picks(m))}</div>`,
  `<div class="col"><div class="ahead tools">${counts([m])}<span class="acts"><button class="scrap" data-reel="month">${playI}Slideshow</button><button class="scrap" data-tripnew>${pencil}Name a trip</button>${moreMenu('month')}</span></div>${tripForm()}${fixForm()}<div class="list days">${secs.length ? secs.map(day).join('') : `<p class="hand none">nothing like this in ${NAMES[m.m - 1]}</p>`}</div></div>`];
}
function folderHTML(m) { // this month as File Explorer shows it
  const own = new Map(), add = (p, n) => own.set(p, (own.get(p) || 0) + n), items = m.days.flatMap(d => d.items);
  for (const x of items) { const parts = x.dir ? x.dir.split(/[\\/]/) : []; if (!parts.length) add(S.root.split(/[\\/]/).pop(), 1); for (let i = parts.length > 1 && /^\d{4}$/.test(parts[0]) ? 2 : 1; i <= parts.length; i++) add(parts.slice(0, i).join('\\'), 1); }
  const paths = [...own.keys()].sort((a, b) => a < b ? -1 : 1), least = Math.min(...paths.map(p => p.split('\\').length));
  return `<div class="fold" tabindex="0" role="region" aria-label="Folders for ${NAMES[m.m - 1]}"><ul>${paths.map(p => { const parts = p.split('\\'); return `<li style="--l:${parts.length - least}" class="${S.hot.includes(p) ? 'hot' : ''}">${fold}<span>${esc(parts.at(-1))}</span><b>${num(own.get(p))}</b></li>`; }).join('')}</ul></div>`;
}
function dayPage() {
  const m = mon(S.month), i = m.days.findIndex(d => d.d === S.day), d = m.days[i], files = d.items, on = files.filter(x => inKind(x)), pre = m.days[i - 1], next = m.days[i + 1], id = dayId(m, d.d), t = tripOf(id), photos = files.filter(x => x.kind === 'photo');
  return [`<div class="turn"><button class="kraft" data-open="${m.id}">Back to ${NAMES[m.m - 1]}</button><span></span>${pre ? `<button class="scrap nav" data-day="${pre.d}" aria-label="Earlier: ${NAMES[m.m - 1]} ${pre.d}">${left}${short(m)} ${pre.d}</button>` : ''}${next ? `<button class="scrap nav" data-day="${next.d}" aria-label="Later: ${NAMES[m.m - 1]} ${next.d}">${short(m)} ${next.d}${right}</button>` : ''}</div>
    ${words(lower(NAMES[m.m - 1]), String(d.d), String(m.y))}<p class="tot" style="margin-top:12px">${weekday(m, d.d)}${t ? `, day ${gapDays(t.a, id) + 1} of ${gapDays(t.a, t.b) + 1} in ${esc(t.name)}` : ''}</p><div class="bigname">${nameHTML(m, d.d)}</div>${dayForm(m, d.d)}
    ${chips(files)}${twoPrints(even(photos.length ? photos : files, 4))}`,
  `<div class="col"><div class="ahead"><p class="tot">${many(on.length, 'file')}</p><span class="acts"><button class="scrap" data-reel="day">${playI}Slideshow</button>${moreMenu('day')}</span></div>${fixForm()}<div class="vg" id="vg" tabindex="-1"><div id="vgin"></div></div></div>`];
}
const firstPage = () => HOME.problem ? [`<div class="ahead">${words('your', 'album')}</div><div class="hello"><p>${esc(HOME.problem)}</p><button class="btn main big" data-retry>Try again</button><p class="small"><button class="link" data-openalbum>Open a different album</button></p></div>`, blankPage()]
  : !S.loaded || S.opening ? [`<div class="ahead">${words('your', 'album')}</div><div class="hello"><p id="opening">Opening your album.</p></div>`, blankPage()]
  : [`<div class="ahead">${words('your', 'album')}</div><div class="hello"><p>${S.root ? 'There are no photos in this album yet.' : 'Your photos will appear here by year and month once you sort them.'}</p><button class="btn main big" data-go="1">Sort your first photos</button><p class="small already">Already have a sorted folder? <button class="link" data-openalbum>Open it as an album</button></p></div>${art(spiral, 'width:76px;left:58px;bottom:34px', 'wide')}${art(moth, 'width:128px;right:70px;bottom:52px;rotate:14deg;filter:drop-shadow(0 5px 4px #0006)')}`, blankPage()];
const blankPage = () => `<div class="six" style="margin-top:62px" aria-hidden="true">${'<div class="gap"></div>'.repeat(6)}</div>`;
function albumPage() {
  if (bare()) return firstPage();
  if (S.view === 'year' && !yearsNow().includes(S.year)) S.year = latest();
  if (S.view === 'day' && !mon(S.month).at.has(S.day)) S.view = 'month';
  if (S.view === 'month' && !MON.has(S.month)) { S.view = 'year'; S.year = yearsNow().includes(+S.month.slice(0, 4)) ? +S.month.slice(0, 4) : latest(); }
  return { year: yearPage, all: allPage, month: monthPage, day: dayPage, search: searchPage, today: todayPage }[S.view]();
}

/* ----- names, trips and dates: the server says what would change, then does exactly that ----- */
const changesHTML = c => !c.length ? '' : `<p class="pvh">In File Explorer</p><ul class="pv">${c.slice(0, 4).map(([a, b, n]) => `<li><span class="path old">${esc(inside(a))}</span><span class="path">${turnIn}${esc(inside(b))}</span><span class="small">${many(n, 'file')}</span></li>`).join('')}</ul>${c.length > 4 ? `<p class="small">and ${many(c.length - 4, 'more folder')}</p>` : ''}<p class="small">Editing apps like Premiere may ask you to find files that moved.</p>`;
const inside = p => p === '.' ? 'The album folder' : p.replace(/^\d{4}[\\/]/, '');
function formBody() { // what the open form asks for
  if ($('#df')) return { what: 'day', day: S.naming, name: $('#dn').value.trim() };
  if ($('#tf')) { const f = S.tripForm; return { what: 'trip', old: f.old, new: { a: $('#ta').value, b: $('#tb').value, name: $('#tn').value.trim() } }; }
  if ($('#mf')) return { what: 'date', ids: [...S.pick2.keys], day: $('#md').value }; return null;
}
let seal = null, asking = 0, askTimer;
const blankForm = b => !b || (b.what === 'day' && !b.name && !S.names[b.day]) || (b.what === 'trip' && b.new && (!b.new.name || !b.new.a || !b.new.b)) || (b.what === 'date' && (!b.ids.length || !b.day)) || (b.what === 'day' && b.name === (S.names[b.day] || ''));
function livePreview() { clearTimeout(askTimer); seal = null; askTimer = setTimeout(showPreview, 160); }
async function showPreview() {
  const b = formBody(), n = ++asking; if (blankForm(b)) { if ($('#pvbox')) { $('#pvbox').innerHTML = ''; $('#te').textContent = ''; } return null; }
  try {
    const p = await api('preview', b); if (n !== asking || !$('#pvbox')) return null; seal = p.seal; $('#te').textContent = '';
    $('#pvbox').innerHTML = p.folders.length ? changesHTML(p.folders) : b.what === 'date' ? `<p class="small">Same folder, new day in the album: ${pretty(b.day)}.</p>` : ''; return p;
  } catch (e) { if (n === asking && $('#te')) { $('#te').textContent = e.message; $('#pvbox').innerHTML = ''; } return null; }
}
async function save(body, title, focus) {
  if (S.saving) return; S.saving = true;
  try {
    if (body.gone) { seal = (await api('preview', body)).seal; } else if (!seal) { clearTimeout(askTimer); if (!await showPreview()) return; }
    const job = await run('change', { ...body, seal }, j => { const m = $('.tf .btn.main'); if (m) { m.disabled = true; m.textContent = j.total ? `${num(j.done)} of ${num(j.total)}` : 'Working'; } });
    const r = job.result || {}; S.naming = ''; S.tripForm = null; S.pick2 = null; S.runs = null; await reload();
    if (body.what === 'date') { const to = body.day; S.month = to.slice(0, 7); S.year = +to.slice(0, 4); if (S.view === 'day') S.day = +to.slice(8); }
    keep(() => draw(focus)); say(r.skipped?.length ? `${title} ${many(r.skipped.length, 'file')} stayed where ${r.skipped.length === 1 ? 'it was' : 'they were'}: ${r.skipped[0][1]}.` : `${title} You can undo this in History.`);
  } catch (e) { const t = $('#te'); if (t) { t.textContent = e.message; const m = $('.tf .btn.main'); if (m) m.disabled = false; livePreview(); } else say(e.message); }
  finally { S.saving = false; }
}
function saveTrip() {
  const b = formBody(), f = b.new, fail = (t, el) => { $('#te').textContent = t; $(el).focus(); };
  if (!f.name) return fail('Give the trip a name.', '#tn'); if (f.b < f.a) return fail('The last day is before the first day.', '#tb');
  if (f.a === f.b && !b.old) { S.naming = f.a; return save({ what: 'day', day: f.a, name: f.name }, `Named ${pretty(f.a)} ${f.name}.`, '[data-tripnew]'); }
  save(b, `${f.name} has its own folder.`, '[data-tripnew]').then(() => f.a.slice(0, 7) <= S.month && S.month <= f.b.slice(0, 7) && toTrip(f.a));
}
function saveDay() {
  const b = formBody(), had = S.names[b.day]; if (!b.name && !had) { $('#te').textContent = 'Type a name first.'; return $('#dn').focus(); }
  if (b.name === had) { S.naming = ''; return keep(() => draw(`[data-rename="${b.day}"]`)); }
  save(b, b.name ? `Named ${pretty(b.day)} ${b.name}.` : `Removed the name from ${pretty(b.day)}.`, `[data-rename="${b.day}"]`);
}
function saveFix() {
  const b = formBody(), fail = t => { $('#te').textContent = t; }; if (!b.ids.length) return fail('Select at least one file first.');
  if (!b.day) { fail('Choose the correct date.'); return $('#md').focus(); } save(b, `Moved ${many(b.ids.length, 'file')} to ${prettyLong(b.day)}.`, '[data-more]');
}
function toTrip(a) { const t = S.trips.find(x => x.a === a), box = $('.days'); if (!t || !box) return; const e = [...document.querySelectorAll('.trip')].find(x => x.querySelector('.hand').textContent === t.name); if (e) { box.scrollTo({ top: e.offsetTop - box.offsetTop }); if (innerWidth <= 900) e.scrollIntoView(); } }
const fixForm = () => { const f = S.pick2; return !f ? '' : f.mode === 'copy' ? copyForm() : `<form class="tf" id="mf"><div class="wide-l pickline"><b id="mn"></b>${S.view === 'day' ? '<button class="link" type="button" data-allpick>Select all shown</button>' : ''}</div><label class="wide-l">Correct date<input type="date" id="md" max="${TODAY}" value="${f.to}"></label>${formEnd('Move to this date', 'data-pickoff')}</form>`; };
function paintFix() {
  const f = S.pick2; if (!f) return; if (f.mode === 'copy') return paintCopy(); if (!$('#mf')) return;
  f.to = $('#md').value; $('#mn').textContent = f.keys.size ? `${many(f.keys.size, 'file')} selected` : 'Click the photos with the wrong date'; paintPicked(); livePreview();
}
function paintPicked() { document.querySelectorAll('.page [data-look]').forEach(b => b.setAttribute('aria-pressed', S.pick2.keys.has(b.dataset.look))); }
function startFix(keys) { S.pick2 = { keys: new Set(keys), to: '' }; S.tripForm = null; S.naming = ''; keep(() => draw(keys.length ? '#md' : '[data-pickoff]')); paintFix(); }

/* ----- the day grid only draws the rows on screen, so 500 files cost about the same as 50 ----- */
let grid = null;
function setupGrid() {
  const box = $('#vg'); if (!box) { grid = null; return; }
  const on = itemsOf(mon(S.month), S.day).filter(x => inKind(x)), w = box.clientWidth, cols = Math.max(3, Math.round(w / 92)), h = w / cols, rows = []; let y = 0;
  for (let i = 0; i < on.length; i += cols) { rows.push({ y, h, x: on.slice(i, i + cols) }); y += h; }
  $('#vgin').style.height = `${y}px`; $('#vgin').innerHTML = ''; grid = { box, rows, cols, live: new Map() }; box.onscroll = paintGrid; paintGrid();
}
function paintGrid() {
  const { box, rows, cols, live } = grid, a = box.scrollTop - 250, b = box.scrollTop + box.clientHeight + 250;
  rows.forEach((r, i) => {
    const want = r.y + r.h > a && r.y < b, el = live.get(i);
    if (want && !el) { const e = document.createElement('div'); e.className = 'vr'; e.style.cssText = `top:${r.y}px;height:${r.h}px;--cols:${cols}`; e.innerHTML = r.x.map(thumb).join(''); live.set(i, e); const after = [...live.keys()].filter(k => k > i).sort((p, q) => p - q)[0]; $('#vgin').insertBefore(e, after === undefined ? null : live.get(after)); }
    if (!want && el && !el.contains(document.activeElement)) { el.remove(); live.delete(i); }
  });
}
