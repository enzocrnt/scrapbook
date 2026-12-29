'use strict';
/* The photo viewer, search, On this day, Favorites, Clean up, slideshow, printed pages and History. */
const DLG = id => document.getElementById(id), LISTS = {}; // the photos behind each group of thumbnails, so the viewer can step through them
const thumbs = (name, list, shown = list) => { LISTS[name] = list; return `<div class="sheet" data-list="${name}">${shown.map(thumb).join('')}</div>`; };

/* ----- one photo or video at a time ----- */
let seen = null;
function look(key, name) { const x = byKey.get(key); if (!x) return; const on = LISTS[name]?.some(y => y.key === key) ? LISTS[name] : itemsOf(mon(x.id.slice(0, 7)), +x.id.slice(8)).filter(y => inKind(y)); const list = on.includes(x) ? on : [x]; seen = { on: [...list], at: list.indexOf(x) }; drawLook(); $('#look').showModal(); }
function drawLook(focus) {
  const { on, at } = seen, x = on[at], m = monthOf(x.id), d = +x.id.slice(8), trip = tripOf(x.id), n = S.names[x.id] || trip?.name, fav = S.fav.has(x.key);
  $('#look').innerHTML = `<figure class="print still"><button class="shut" data-shut aria-label="Close">${cross}</button><div class="shotbox">${x.vid ? `<video src="/file/${x.key}" poster="${small(x)}" controls preload="metadata"></video>` : `<img src="${big(x)}" alt="${esc(x.name)}" draggable="false" style="background-image:url(${small(x)})">`}</div><figcaption>${lower(pretty(x.id))}${n ? `, ${esc(n)}` : ''}</figcaption></figure>
    <p class="lk">${pretty(x.id)}, ${x.id.slice(0, 4)}, ${clock(x.t)}${{ photo: '', video: x.secs ? `, ${length(x.secs)} video` : ', video', shot: ', screenshot', saved: ', saved from a chat' }[x.kind]}${x.cam ? `, ${esc(x.cam)}` : ''}, ${size(x.size)}${x.also ? `, ${esc(x.also)}` : ''}<button class="fname" data-showfile="${x.key}" title="Show in folder">${esc(x.name)}</button></p>
    <div class="lookbar"><button class="btn" data-step="-1" ${at ? '' : 'disabled'}>${left}Previous</button><span>${num(at + 1)} of ${num(on.length)}</span><button class="btn" data-step="1" ${at < on.length - 1 ? '' : 'disabled'}>Next${right}</button></div>
    <div class="lookacts"><button class="scrap hb${fav ? ' on' : ''}" data-fav="${x.key}" aria-pressed="${fav}">${heart}Favorite</button>${trip ? `<span class="morew"><button class="scrap" data-more aria-expanded="false">${coverI}Use as cover</button><span class="menu up" hidden><button data-cover="${x.key}">${NAMES[m.m - 1]} cover</button><button data-cover="${x.key}" data-trip="1">${esc(trip.name)} cover</button></span></span>` : `<button class="scrap" data-cover="${x.key}">${coverI}Use as cover</button>`}<button class="scrap" data-fixone="${x.key}">${calI}Fix date</button><button class="scrap del" data-binone="${x.key}">${binI}Delete</button></div>`;
  const v = $('#look video'); if (v) v.addEventListener('error', () => { v.replaceWith(Object.assign(document.createElement('div'), { className: 'cantplay', innerHTML: `${pic(x)}<p>This video can't play here.</p><button class="btn" data-playout="${x.key}">${playI}Open in your video player</button>` })); });
  for (const y of [on[at + 1], on[at - 1]]) if (y && !y.vid) new Image().src = big(y); // ready before you ask for it
  if (!TOAST.hidden) $('#look').append(TOAST);
  if (focus === 'fav') $('#look [data-fav]').focus(); else if (focus) ($(`#look [data-step="${focus}"]:not(:disabled)`) || $('#look [data-shut]')).focus();
}
const step = n => { if (seen.on[seen.at + n]) { seen.at += n; drawLook(n); } };
function heartIt(key) {
  const on = !S.fav.has(key); on ? S.fav.add(key) : S.fav.delete(key); document.querySelectorAll(`.th[data-look="${key}"] .hrt`).forEach(h => h.classList.toggle('on', on));
  if ($('#look').open) drawLook('fav'); else if (S.page === 3) recl(); say(on ? 'Added to Favorites.' : 'Removed from Favorites.');
  const m = MON.get(byKey.get(key)?.id.slice(0, 7)); if (m) m.picks = null; api('favorite', { id: key, on }).then(r => { S.version = r.version; }).catch(e => { on ? S.fav.delete(key) : S.fav.add(key); say(e.message); });
}
async function setCover(d) {
  const x = byKey.get(d.cover), t = tripOf(x.id), what = d.trip ? `t:${t.name}` : `m:${x.id.slice(0, 7)}`;
  try { S.version = (await api('cover', { what, id: x.key })).version; S.covers[what] = x.key; mon(x.id.slice(0, 7)).picks = null; keep(() => draw()); drawLook(); $('#look [data-shut]').focus(); say(`${d.trip ? t.name : `${NAMES[+x.id.slice(5, 7) - 1]} ${x.id.slice(0, 4)}`} has a new cover.`); } catch (e) { say(e.message); }
}

/* ----- delete: one plain question, which Settings can turn off ----- */
function askBin(forever) {
  const x = seen.on[seen.at], many2 = x.also ? ` All its files go together (${esc(x.also)}).` : ''; if ($('.sure')) return; if (!S.ask && !forever) return binOne(x.key); TOAST.hidden = true; undoIt = null; menusOff();
  $('#look').insertAdjacentHTML('beforeend', `<div class="sure" role="alertdialog" aria-modal="true" aria-labelledby="sureq" aria-describedby="surep"><div><span class="tape plum" aria-hidden="true"></span><b id="sureq">Are you sure you want to delete this ${whatIs(x)}?</b>${forever ? `<p id="surep"><strong>It will be gone for good.</strong> It can't go to the Recycle Bin because ${esc(forever)}.${many2}</p>` : `<p id="surep">It moves to the Recycle Bin, so you can still get it back.${many2}</p><label><input type="checkbox" id="noask">Don't ask me again</label><p class="small">You can turn this back on in Settings.</p>`}<div class="acts"><button class="btn" data-sureno>Keep it</button><button class="btn danger" data-sureyes="${forever ? 1 : ''}">${forever ? 'Delete for good' : 'Delete'}</button></div></div></div>`);
  $('#look').querySelectorAll(':scope > :not(.sure)').forEach(e => e.inert = true); $('[data-sureno]').focus();
}
function unask() { $('.sure').remove(); $('#look').querySelectorAll(':scope > *').forEach(e => e.inert = false); $('#look [data-binone]')?.focus(); }
let binning = false;
async function binOne(key, forever = false) {
  if (binning) return; binning = true; const mine = seen, at = seen.at, x = seen.on[at], what = whatIs(x);
  try {
    $('#look video')?.removeAttribute('src'); $('#look video')?.load(); // a playing video can't be deleted
    const r = (await run('delete', { ids: [key], forever })).result; if (r.forever) { drawLook(); return askBin(r.forever); }
    if (r.skipped.length) { drawLook(); return say(`This ${what} wasn't deleted: ${r.skipped[0][1]}.`); }
    S.version = r.version; S.runs = null; dropItems([key]); S.bin.delete(key); for (const k in LISTS) LISTS[k] = LISTS[k].filter(o => o.key !== key); mine.on = mine.on.filter(o => o.key !== key); mine.at = Math.max(0, Math.min(at, mine.on.length - 1));
    if (mine.on.length && $('#look').open) { redrawBehind(); drawLook(); $('#look [data-binone]').focus(); } else { $('#look').close(); redrawBehind(); }
    say(forever ? `Deleted this ${what} for good.` : `Moved this ${what} to the Recycle Bin.`, forever ? null : async () => { // put just this one back
      try { const u = (await run('undo', { run: r.run })).result; if (u.left.length) return say(`It couldn't be put back: ${u.left[0][1]}.`); S.runs = null; await reload(); redrawBehind(); const y = byKey.get(key); if (y && $('#look').open && seen === mine) { mine.on.splice(at, 0, y); mine.at = at; drawLook(); $('#look [data-binone]').focus(); } say(`The ${what} is back in your album.`); } catch (e) { say(e.message); } });
  } catch (e) { if (seen === mine && $('#look').open) drawLook(); say(e.message); } finally { binning = false; }
}
const redrawBehind = () => S.page ? recl() : keep(() => draw());

/* ----- search ----- */
function hits() { // trips, named days, dates and months that match every word typed
  let ts = lower(S.q).split(/[\s,]+/).filter(Boolean), cam = '';
  for (const c of S.cams.filter(Boolean)) { const w = [...lower(c).split(/[\s-]+/), ...lower(c).split(' ')], used = ts.filter(t => t.length > 2 && /[a-z]/.test(t) && w.some(x => x.startsWith(t))); if (used.length && !cam) { cam = c; ts = ts.filter(t => !used.includes(t)); } }
  const fits = (t, ws) => ws.some(w => /^\d+$/.test(t) ? w === t : w.startsWith(t)), all = ws => ts.every(t => fits(t, ws)), split = t => lower(t).split(/[\s,]+/).filter(Boolean), mw = m => [lower(NAMES[m.m - 1]), lower(short(m)), String(m.y), m.id], out = [];
  const add = h => { const l = between(h.a, h.b).filter(x => !cam || x.cam === cam); if (l.length) out.push({ ...h, l }); };
  if (ts.length) S.trips.forEach(t => { if (all([...split(t.name), ...mw(monthOf(t.a)), ...mw(monthOf(t.b))]) && ts.some(x => fits(x, split(t.name)))) add({ name: t.name, sub: `${spanOf(t)}, ${t.a.slice(0, 4)}`, a: t.a, b: t.b, trip: true, hand: true, k: byKey.get(S.covers[`t:${t.name}`]) }); });
  if (ts.length) for (const m of filled()) for (const d of m.days) { if (out.length > 30) break; const id = dayId(m, d.d), n = S.names[id] || '', own = [...split(n), String(d.d), id]; if (ts.some(t => fits(t, own)) && all([...own, ...mw(m)])) add({ name: n || `${NAMES[m.m - 1]} ${d.d}`, sub: n ? `${pretty(id)}, ${m.y}` : String(m.y), a: id, b: id, day: true, hand: !!n }); }
  for (const m of [...filled()].reverse()) if (all(mw(m))) add({ name: NAMES[m.m - 1], sub: String(m.y), a: `${m.id}-01`, b: `${m.id}-31`, k: byKey.get(S.covers[`m:${m.id}`]) });
  return { cam, list: out };
}
function searchPage() {
  const { cam, list } = hits(), h = list[S.hit] || list[0], pics = h ? h.l.some(x => kindIs(x, 'main')) ? media(h.l) : h.l : []; S.found = h; S.foundCam = cam; const eg = S.trips[0]?.name;
  return [`<div class="col"><div class="ahead">${words('search')}</div><p class="tot" style="margin-top:12px">${list.length ? many(list.length, 'match', 'matches') : 'Nothing'} for ${esc(S.q)}${cam ? `, taken with ${esc(cam)}` : ''}</p>
    ${list.length ? `<div class="list hits">${list.map((x, i) => `<button data-hit="${i}" aria-pressed="${x === h}">${pic(x.k || media(x.l)[0] || x.l[0])}<span><b class="${x.hand ? 'hand' : 'plain'}">${esc(x.name)}</b><span class="small">${x.sub}</span></span><span class="n2">${num(x.l.length)}</span></button>`).join('')}</div>` : `<p class="small nohit">Try a ${eg ? `trip or day name like ${esc(eg)}` : 'day name'}, a month like April ${latest()}, a date like April 4, or a camera.</p>`}</div>`,
  h ? `<div class="col"><div class="ahead tools"><p class="tot">${many(pics.length, 'file')}</p><span class="acts"><button class="scrap" data-reel="found">${playI}Slideshow</button><button class="scrap" data-openhit>${photoI}Open ${h.day ? 'day' : h.trip ? 'trip' : 'month'}</button></span></div><div class="list">${thumbs('found', pics, even(pics, 48))}${pics.length > 48 ? `<p class="small" style="margin-top:12px">Showing 48 of ${num(pics.length)}. Open it to see them all.</p>` : ''}</div></div>` : ''];
}

/* ----- On this day ----- */
const pastYears = () => bare() ? [] : yearsNow().filter(y => y < +TODAY.slice(0, 4)).map(y => `${y}${TODAY.slice(4)}`).map(id => ({ id, l: media(itemsOf(mon(id.slice(0, 7)), +id.slice(8))) })).filter(x => x.l.length).reverse();
function todayPage() {
  const ys = pastYears(), ago = id => { const n = +TODAY.slice(0, 4) - id.slice(0, 4); return n === 1 ? 'One year ago' : `${n} years ago`; }, all = LISTS.today = ys.flatMap(x => x.l);
  return [`<div class="turn"><button class="kraft" data-y="${S.year}">Back to ${S.year}</button></div>${words(lower(NAMES[+TODAY.slice(5, 7) - 1]), String(+TODAY.slice(8)))}<p class="tot" style="margin-top:12px">Photos from this day in past years</p>${twoPrints(even(ys.flatMap(x => even(x.l, 4)), 4), x => x.id.slice(0, 4))}`,
    `<div class="col"><div class="ahead tools"><p class="tot">${many(all.length, 'file')}</p><span class="acts"><button class="scrap" data-reel="today">${playI}Slideshow</button></span></div><div class="list days">${ys.map(x => `<section><div class="dh"><button class="date-b" data-jump="${x.id}">${x.id.slice(0, 4)}</button><span class="small">${ago(x.id)}</span>${S.names[x.id] ? `<span class="hand" style="font-size:28px">${esc(S.names[x.id])}</span>` : ''}</div>${thumbs(`y${x.id}`, x.l, even(x.l, 12))}</section>`).join('')}</div></div>`];
}

/* ----- Favorites, and copying chosen photos into a new folder ----- */
const favAll = () => [...S.fav].map(k => byKey.get(k)).filter(Boolean).sort((a, b) => a.id === b.id ? a.t - b.t : a.id < b.id ? 1 : -1), favList = () => favAll().filter(x => !S.favY || x.id.startsWith(S.favY));
function favPage() {
  const all = favAll(), ys = [...new Set(all.map(x => x.id.slice(0, 4)))]; if (!ys.includes(S.favY)) S.favY = ''; const l = LISTS.fav = favList(), groups = []; let last = '';
  if (!all.length) return [`<div class="ahead">${words('favorites')}</div><div class="hello"><p>Click the heart on a photo while you browse, and it shows up here.</p><button class="btn main big" data-go="0">Open the album</button></div>`, ''];
  for (const x of l) { const t = tripOf(x.id), g = t ? t.name : `${NAMES[+x.id.slice(5, 7) - 1]} ${x.id.slice(0, 4)}`; if (g !== last) groups.push({ g, hand: !!t, sub: t ? `${spanOf(t)}, ${t.a.slice(0, 4)}` : '', l: [] }); last = g; groups.at(-1).l.push(x); }
  return [`<div class="ahead">${words('favorites')}</div><p class="tot" style="margin-top:12px">${many(l.length, 'file')}, ${size(bytes(l))}</p>
    ${ys.length > 1 ? `<div class="kinds" role="group" aria-label="Year"><button data-favy="" aria-pressed="${!S.favY}">All years</button>${ys.map(y => `<button data-favy="${y}" aria-pressed="${S.favY === y}">${y}</button>`).join('')}</div>` : ''}
    ${S.pick2 ? copyForm() : `<div class="favacts"><button class="btn main" data-copyto>${copyI}Copy to a folder</button><button class="btn" data-reel="fav">${playI}Slideshow</button></div><div class="album pair">${spread(even(l, 2), [[4, 3, -5], [52, 8, 4]], x => lower(pretty(x.id)))}</div>`}`,
  `<div class="col"><div class="list days favs" style="margin-top:0">${groups.map(g => `<section><div class="dh"><b class="${g.hand ? 'hand' : ''}">${esc(g.g)}</b><span class="small">${g.sub}</span></div><div class="sheet" data-list="fav">${g.l.map(thumb).join('')}</div></section>`).join('')}</div></div>`];
}
const BAD = n => /[<>:"/\\|?*]/.test(n) ? 'Folder names can\'t use < > : " / \\ | ? *' : /\.$/.test(n) ? 'Folder names can\'t end with a period.' : '';
function startCopy() { const fav = S.page === 3, id = S.view === 'day' ? dayId(mon(S.month), S.day) : ''; S.pick2 = { mode: 'copy', place: HOME.desktop, keys: new Set(fav ? favList().map(x => x.key) : []), name: fav ? 'Favorites' : id ? S.names[id] || tripOf(id)?.name || '' : '' }; S.tripForm = null; S.naming = ''; keep(() => draw('#cn')); paintCopy(); }
function copyForm() { return `<form class="tf" id="cf"><div class="wide-l pickline"><b id="mn"></b>${S.view === 'day' || S.page === 3 ? '<button class="link" type="button" data-allpick>Select all shown</button>' : ''}</div><label class="wide-l">New folder<input type="text" id="cn" maxlength="60" placeholder="Beach edit" value="${esc(S.pick2.name)}" autocomplete="off"></label><p class="err" id="te" role="alert"></p><p class="small wide-l" style="margin:0"><span class="path" id="cp"></span> <button class="link" type="button" data-copyplace>Change</button></p><div class="acts"><button class="btn main" type="submit" id="cgo">Copy</button><button class="btn" type="button" data-pickoff>Cancel</button></div></form>`; }
function paintCopy() {
  const f = S.pick2; if (!$('#cf')) return; f.name = $('#cn').value; const l = [...f.keys].map(k => byKey.get(k)).filter(Boolean), n = l.length;
  $('#mn').textContent = n ? `${many(n, 'file')}, ${size(bytes(l))}` : 'Click the photos you want'; $('#te').textContent = BAD(f.name.trim()); $('#cp').textContent = `${f.place.replace(/[\\/]$/, '')}\\${f.name.trim() || '...'}`; $('#cgo').textContent = n ? `Copy ${many(n, 'file')}` : 'Copy'; paintPicked();
}
async function saveCopy() {
  const f = S.pick2, name = f.name.trim(), n = f.keys.size, fail = t => { $('#te').textContent = t; }; if (!n) return fail('Select at least one photo first.'); if (!name) { fail('Name the new folder.'); return $('#cn').focus(); } if (BAD(name)) return $('#cn').focus();
  try { $('#cgo').disabled = true; const r = (await run('copyto', { ids: [...f.keys], place: f.place, name }, j => { if ($('#cgo') && j.total) $('#cgo').textContent = `${num(j.done)} of ${num(j.total)}`; })).result; S.pick2 = null; S.runs = null; keep(() => draw(S.page === 3 ? '[data-copyto]' : '[data-more]')); say(r.skipped.length ? `${many(r.skipped.length, 'file')} couldn't be copied: ${r.skipped[0][1]}.` : `Copied ${many(n, 'file')} to ${name}. Your album didn't change.`); }
  catch (e) { if ($('#cf')) { $('#cgo').disabled = false; paintCopy(); fail(e.message); } else say(e.message); }
}

/* ----- Clean up: see what's big, then choose what goes to the Recycle Bin ----- */
const junk = () => { const year = `${TODAY.slice(0, 4) - 1}${TODAY.slice(4)}`, all = everything(); return { all, dup: (S.twins || []).map(([a]) => byKey.get(a)).filter(Boolean), shot: all.filter(x => x.kind === 'shot' && x.id < year), vid: all.filter(x => x.vid && x.size > 5e8).sort((a, b) => b.size - a.size) }; };
async function findTwins() {
  if (S.twins || S.finding || bare()) return; S.finding = true; const pick = !S.bin.size;
  try { const job = await run('twins', {}, j => { const e = $('#twinn'); if (e && j.total) e.textContent = `Comparing ${num(j.done)} of ${num(j.total)}`; }); S.twins = job.state === 'stopped' ? null : job.result?.pairs || []; if (pick && S.clean === 'dup') S.bin = new Set(S.twins.map(([a]) => a)); } catch (e) { S.twins = null; S.twinError = e.message; } finally { S.finding = false; }
  if (S.page === 4) recl();
}
const tickable = x => `<button class="th bt" data-bin="${x.key}" aria-pressed="${S.bin.has(x.key)}" aria-label="${esc(x.name)}, ${size(x.size)}">${pic(x, 'loading="lazy"')}</button>`;
const bars = (rows, max) => rows.map(x => `<${x.at ? 'button' : 'div'} class="spr${x.sub ? ' sub' : ''}" ${x.at || ''}><span>${x.n}</span><span class="spb"><i style="width:${Math.max(1, x.size / max * 100)}%"></i></span><b>${size(x.size)}</b></${x.at ? 'button' : 'div'}>`).join('');
function cleanPage() {
  if (bare()) return [`<div class="ahead">${words('clean', 'up')}</div><div class="hello"><p>Once your album has photos, you can find duplicates, old screenshots and large videos here.</p><button class="btn main big" data-go="1">Sort your photos</button></div>`, ''];
  if (!S.twins && !S.finding) setTimeout(findTwins); const j = junk(), kind = S.clean, list = j[kind], sel = kind === 'space' ? [] : list.filter(x => S.bin.has(x.key)), face = l => (l[0] ? pic(l[0]) : '<i class="noface"></i>');
  const lines = [['space', 'Space used', many(j.all.length, 'file'), size(bytes(j.all)), even(j.all, 3).slice(1)], ['dup', 'Duplicates', S.twins ? j.dup.length ? many(j.dup.length, 'extra copy', 'extra copies') : 'None found' : '<span id="twinn">Looking</span>', j.dup.length ? size(bytes(j.dup)) : '', j.dup], ['shot', 'Old screenshots', j.shot.length ? `${num(j.shot.length)}, over a year old` : 'None found', j.shot.length ? size(bytes(j.shot)) : '', j.shot], ['vid', 'Large videos', j.vid.length ? `${num(j.vid.length)}, over 500 MB each` : 'None found', j.vid.length ? size(bytes(j.vid)) : '', j.vid]];
  const L1 = `<div class="ahead">${words('clean', 'up')}</div><div class="hits cl">${lines.map(([k, n, sub, b, l]) => `<button data-clean="${k}" aria-pressed="${k === kind}">${face(l)}<span><b class="plain">${n}</b><span class="small">${sub}</span></span><span class="n2">${b}</span></button>`).join('')}</div>`;
  if (kind === 'space') {
    const by = f => bytes(j.all.filter(f)), ys = yearsNow().reverse().map(y => ({ y, size: bytes(yearOf(y).flatMap(m => m.days.flatMap(d => d.items))) })), max = Math.max(1, ...ys.map(x => x.size)), types = [['Videos', 'video'], ['Photos', 'photo'], ['Saved from chats', 'saved'], ['Screenshots', 'shot']].map(([n, k]) => ({ n, size: by(x => x.kind === k) })).filter(x => x.size);
    return [L1, `<div class="col"><div class="ahead">${words('space', 'used')}</div><div class="list"><h3 class="sph">By type</h3>${bars(types, Math.max(1, ...types.map(x => x.size)))}<h3 class="sph">By year</h3>${ys.map(x => bars([{ n: `${chev}${x.y}`, size: x.size, at: `data-spacey="${x.y}" aria-expanded="${S.spaceY === x.y}"` }], max) + (S.spaceY === x.y ? bars(yearOf(x.y).filter(m => m.p + m.v).map(m => ({ n: NAMES[m.m - 1], sub: 1, size: bytes(m.days.flatMap(d => d.items)), at: `data-land="${m.id}" aria-label="Open ${NAMES[m.m - 1]} ${m.y}"` })), max) : '')).join('')}</div></div>`];
  }
  LISTS.clean = list; const stays = Object.fromEntries(S.twins || []), when = x => `${pretty(x.id)}, ${x.id.slice(0, 4)}`;
  const title = { dup: ['duplicates'], shot: ['old', 'screenshots'], vid: ['large', 'videos'] }[kind], why = { dup: 'Each pair is exactly the same. One copy always stays.', shot: 'Click the ones you no longer need.', vid: 'Largest first. Watch one before you decide.' }[kind];
  const body = kind === 'dup' && !S.twins ? '<p class="hand none">looking for duplicates</p>' : !list.length ? '<p class="hand none">nothing to clean up here</p>' : kind === 'dup' ? `<div class="pairs">${list.map(x => { const y = byKey.get(stays[x.key]); return `<div><span class="th">${y ? pic(y, 'loading="lazy"') : ''}<span class="mark">stays</span></span>${tickable(x)}<span class="small" title="${esc(x.dir)}">${when(x)}</span></div>`; }).join('')}</div>` : kind === 'shot' ? `<div class="sheet">${list.map(tickable).join('')}</div>`
    : `<div class="vids">${list.map(x => `<div>${tickable(x)}<span><b>${size(x.size)}</b><span class="small">${when(x)}${x.secs ? `, ${length(x.secs)}` : ''}</span></span><button class="pencilled" data-look="${x.key}" data-from-list="clean">${playI}watch</button></div>`).join('')}</div>`;
  const end = !list.length ? '' : S.binAsk ? `<div><b class="sum">Move ${many(sel.length, 'file')} to the Recycle Bin?</b><p class="small">You can put them back from History until the Recycle Bin is emptied.</p></div><div class="acts"><button class="btn" data-binask="">Go back</button><button class="btn danger" data-bingo>Move ${many(sel.length, 'file')}</button></div>` : `<div><b class="sum">${sel.length ? `${num(sel.length)} selected, ${size(bytes(sel))}` : 'Nothing selected'}</b><button class="link" data-binall>${sel.length === list.length ? 'Clear selection' : kind === 'dup' ? 'Select every extra copy' : 'Select all'}</button></div><button class="btn main" data-binask="1" ${sel.length ? '' : 'disabled'}>${binI}Move to Recycle Bin</button>`;
  return [L1, `<div class="col"><div class="ahead">${words(...title)}</div><p class="small" style="margin-top:10px">${list.length ? why : ''}</p><div class="list" style="margin-top:12px">${body}</div><div class="foot cf${S.binAsk ? ' ask' : ''}">${end}</div></div>`];
}
const recl = f => { const l = $('#R .list'), y = l ? l.scrollTop : 0; draw(f); if ($('#R .list')) $('#R .list').scrollTop = y; };
async function toBin() {
  const list = junk()[S.clean].filter(x => S.bin.has(x.key)), ids = list.map(x => x.key), b = $('[data-bingo]'); b.disabled = true;
  try { const r = (await run('clean', { ids, twins: S.clean === 'dup' }, j => { if (j.total) b.textContent = `${num(j.done)} of ${num(j.total)}`; })).result, before = S.twins; S.bin = new Set(); S.binAsk = false; S.runs = null; await reload(); S.twins = before?.filter(([a, c]) => byKey.has(a) && byKey.has(c)) || null; draw(`[data-clean=${S.clean}]`); const n = ids.filter(k => !byKey.has(k)).length; say(r.skipped.length ? `Moved ${many(n, 'file')}. ${many(r.skipped.length, 'file')} stayed: ${r.skipped[0][1]}.` : `Moved ${many(n, 'file')} to the Recycle Bin, ${size(bytes(list))}. You can undo this in History.`); }
  catch (e) { S.binAsk = false; recl(); say(e.message); }
}

/* ----- slideshow ----- */
let reel = null;
function reelList(w) { const m = mon(S.month); if (['fav', 'found', 'today'].includes(w)) return LISTS[w] || []; if (w.startsWith('trip:')) { const t = S.trips[w.slice(5)]; return media(between(t.a, t.b)); } const l = w === 'day' ? itemsOf(m, S.day) : m.days.flatMap(d => d.items), some = l.filter(x => inKind(x)); return some.length ? some : l; }
function startReel(w) { const on = reelList(w); if (!on.length) return say('There are no photos here to play.'); reel = { on, at: 0, play: true, t: 0 }; DLG('reel').innerHTML = `<button class="shut" data-reelx aria-label="Close slideshow">${cross}</button><div class="screen" id="screen"></div><p class="hand" id="rcap"></p><div class="reelbar"><button class="btn" data-reelgo="-1">${left}Previous</button><button class="btn" data-reelplay></button><button class="btn" data-reelgo="1">Next${right}</button></div><p class="small" id="rnum"></p>`; DLG('reel').showModal(); drawReel(); $('[data-reelplay]').focus(); }
function drawReel() {
  const x = reel.on[reel.at], n = S.names[x.id] || tripOf(x.id)?.name, el = document.createElement(x.vid ? 'video' : 'img'), next = reel.on[(reel.at + 1) % reel.on.length], wait = ms => { clearTimeout(reel.t); if (reel.play) reel.t = setTimeout(() => reelGo(1), ms); };
  if (x.vid) { Object.assign(el, { src: `/file/${x.key}`, poster: small(x), muted: true, playsInline: true }); el.onended = () => reel.play && reelGo(1); el.onerror = () => { const im = document.createElement('img'); im.src = small(x); el.replaceWith(im); wait(3500); }; if (reel.play) el.play().catch(() => {}); wait(60000); } else { el.src = big(x); el.alt = x.name; wait(3500); if (!next.vid) new Image().src = big(next); }
  $('#screen').replaceChildren(el); if (moving) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 450, easing: 'ease-out' }); $('#rcap').textContent = `${lower(pretty(x.id))}, ${x.id.slice(0, 4)}${n ? `, ${n}` : ''}`; $('#rnum').textContent = `${num(reel.at + 1)} of ${num(reel.on.length)}`; $('[data-reelplay]').textContent = reel.play ? 'Pause' : 'Play';
}
const reelGo = n => { reel.at = (reel.at + n + reel.on.length) % reel.on.length; drawReel(); };

/* ----- a page to print or save. The preview and the saved page are the same drawing. ----- */
let sheet = null;
function sheetOptions() { const m = mon(S.month), o = { [`m:${m.id}`]: `${NAMES[m.m - 1]} ${m.y}` }; tripsIn(m).forEach(t => { o[`t:${S.trips.indexOf(t)}`] = t.name; }); if (S.view === 'day') o[`d:${dayId(m, S.day)}`] = nameOf(m, S.day) || `${NAMES[m.m - 1]} ${S.day}`; return o; }
function startSheet(w) { const o = Object.keys(sheetOptions()); sheet = { of: w === 'day' ? o.at(-1) : o[0], n: 6, turn: 0 }; drawSheet(); DLG('sheetd').showModal(); }
function sheetPlan() {
  const w = sheet.of[0], v = sheet.of.slice(2), t = w === 't' ? S.trips[v] : null, [a, b] = t ? [t.a, t.b] : w === 'd' ? [v, v] : [`${v}-01`, `${v}-31`], l = between(a, b).filter(x => x.kind === 'photo'), fav = l.filter(x => S.fav.has(x.key)), rest = l.filter(x => !S.fav.has(x.key)), n = Math.min(sheet.n, l.length), hearts = sheet.turn ? [] : even(fav, n), pool = sheet.turn ? l : rest, need = n - hearts.length, more = [];
  for (let i = 0; more.length < need; i++) { let at = (Math.floor(more.length * pool.length / need) + sheet.turn * 7) % pool.length; while (more.includes(pool[at])) at = (at + 1) % pool.length; more.push(pool[at]); }
  const m = monthOf(a), named = t?.name || (w === 'd' && S.names[v]); return { pics: [...hearts, ...more].sort((x, y) => x.id === y.id ? x.t - y.t : x.id < y.id ? -1 : 1), named, title: named || `${lower(NAMES[m.m - 1])}${w === 'd' ? ` ${+v.slice(8)}` : ''} ${m.y}`, sub: named ? `${t ? spanOf(t) : pretty(v)}, ${a.slice(0, 4)}` : '' };
}
const loadPic = src => new Promise(done => { const im = new Image(); im.onload = () => done(im); im.onerror = () => done(null); im.src = src; });
async function paintSheet() {
  const p = sheetPlan(), mine = sheet.paint = {}, pics = await Promise.all(p.pics.map(x => loadPic(big(x)))), c = $('#paper'); if (sheet.paint !== mine || !c) return; await document.fonts.ready; const g = c.getContext('2d'), W = c.width = 1654, H = c.height = 2339, css = getComputedStyle(document.documentElement), color = n => css.getPropertyValue(n).trim(), font = (px, f) => { g.font = `${px}px ${color(f)}`; };
  g.fillStyle = color('--page'); g.fillRect(0, 0, W, H); for (const [x, y, r] of [[W * .92, H * .06, 620], [W * .04, H * .96, 720]]) { const l = g.createRadialGradient(x, y, 0, x, y, r); l.addColorStop(0, '#a87f4538'); l.addColorStop(1, '#a87f4500'); g.fillStyle = l; g.fillRect(0, 0, W, H); }
  g.fillStyle = color('--ink'); g.textBaseline = 'alphabetic'; let top = 250; if (p.named) { font(190, '--hand'); g.fillText(p.title, 110, 240, W - 220); font(44, '--ui'); g.fillText(p.sub, 116, 310); top = 370; } else { font(118, '--type'); g.fillText(p.title, 110, 220, W - 220); top = 300; }
  const cols = sheet.n === 9 ? 3 : 2, lines = Math.ceil(pics.length / cols) || 1, gap = sheet.n === 9 ? 54 : 74, w = (W - 220 - gap * (cols - 1)) / cols, h = Math.min((H - top - 110 - gap * (lines - 1)) / lines, w * 1.18), cap = sheet.n === 9 ? 78 : 96, edge = 26;
  pics.forEach((im, i) => {
    g.save(); g.translate(110 + (i % cols) * (w + gap) + w / 2, top + Math.floor(i / cols) * (h + gap) + h / 2); g.rotate([-2.5, 2, -1.2, 1.8, -2, 1.4, 2.2, -1.6, 1][i % 9] * Math.PI / 180); g.shadowColor = '#0006'; g.shadowBlur = 22; g.shadowOffsetY = 8; g.fillStyle = color('--frame'); g.fillRect(-w / 2, -h / 2, w, h); g.shadowColor = 'transparent';
    const iw = w - edge * 2, ih = h - edge - cap; if (im) { const s = Math.max(iw / im.naturalWidth, ih / im.naturalHeight), sw = iw / s, sh = ih / s; g.drawImage(im, (im.naturalWidth - sw) / 2, (im.naturalHeight - sh) / 2, sw, sh, -w / 2 + edge, -h / 2 + edge, iw, ih); }
    g.fillStyle = color('--ink'); font(sheet.n === 9 ? 66 : 84, '--hand'); g.textAlign = 'center'; g.fillText(lower(pretty(p.pics[i].id)), 0, h / 2 - cap * .26); if (i % 3 === 0) { g.rotate(-.09); g.globalAlpha = .9; g.fillStyle = color(['--tape-green', '--tape-mustard', '--tape-plum'][i / 3 % 3]); g.fillRect(-w * .16, -h / 2 - 34, w * .32, 66); } g.restore();
  }); sheet.ready = true; document.querySelectorAll('[data-savepage]').forEach(b => { b.disabled = false; });
}
function drawSheet(focus) {
  sheet.ready = false; const none = !sheetPlan().pics.length;
  DLG('sheetd').innerHTML = `<div class="printer"><canvas class="paper" id="paper" role="img" aria-label="The page as it will print"></canvas>
    <div class="pctl"><button class="shut" data-sheetx aria-label="Close">${cross}</button><label>Page for<select id="pof">${opts(sheetOptions(), sheet.of)}</select></label><div><span class="plab">Photos</span><div class="seg">${[4, 6, 9].map(k => `<button data-pn="${k}" aria-pressed="${sheet.n === k}">${k}</button>`).join('')}</div></div><button class="btn" data-shuffle>Try other photos</button><p class="small">${none ? 'There are no photos here to print.' : 'Favorites are picked first.'}</p><button class="btn main" data-savepage="pdf" disabled>${printI}Save as PDF</button><button class="btn" data-savepage="jpg" disabled>${photoI}Save as picture</button></div></div>`;
  if (!none) paintSheet(); if (focus) $(focus)?.focus();
}
async function savePage(kind) { const p = sheetPlan(); try { const r = await api('page', { picture: $('#paper').toDataURL('image/jpeg', .93), name: `${p.title}${p.named ? ` ${p.sub}` : ''}`, kind }); say(`Saved ${r.name} on your Desktop.`); } catch (e) { say(e.message); } }

/* ----- History ----- */
async function loadRuns() { // photos deleted in one sitting are one line
  const out = []; for (const r of await api('history')) { const l = out.at(-1); if (l && l.kind === 'delete' && r.kind === 'delete' && l.state === r.state && new Date(l.last) - new Date(r.when) < 6e5) { l.ids.push(r.id); l.n += r.n; l.last = r.when; l.title = `Moved ${many(l.n, 'file')} to the Recycle Bin`; } else out.push({ ...r, ids: [r.id], last: r.when }); }
  S.runs = out; if (!out.some(r => r.id === S.runId)) S.runId = out[0]?.id ?? null; await loadRun();
}
async function loadRun() {
  const r = S.runs.find(x => x.id === S.runId); S.runInfo = null; if (!r) return; const parts = await Promise.all(r.ids.slice(0, 60).map(id => api(`run?id=${id}`))); if (S.runId !== r.id) return; const [first] = parts, sum = new Map(); for (const p of parts) for (const [a, b, n] of p.groups) sum.set(`${a}|${b}`, [a, b, (sum.get(`${a}|${b}`)?.[2] || 0) + n]);
  S.runInfo = { ...first, title: r.title, when: r.when, ids: r.ids, n: r.n, groups: [...sum.values()], undoable: parts.some(p => p.undoable), blocked: parts.map(p => p.blocked).find(b => b && !r.ids.includes(b)) || null, skipped: parts.flatMap(p => p.skipped) };
}
const STATES = { undone: 'undone', 'partly undone': 'partly undone', stopped: 'stopped early' }, longDay = iso => prettyLong(iso.slice(0, 10));
function pastPage() {
  if (!S.runs) { loadRuns().then(() => S.page === 2 && draw()).catch(e => say(e.message)); return [words('history'), '']; }
  if (!S.runs.length) return [`${words('history')}<div class="hello"><p>Everything Scrapbook does to your files is written down here, so you can undo it.</p></div>`, ''];
  const i = S.runInfo, kept = i?.skipped.length ? `<details class="kept"><summary>${many(i.skipped.length, 'file was', 'files were')} skipped</summary><ul>${i.skipped.slice(0, 50).map(([n, w]) => `<li><b>${esc(n)}</b> <span class="small">${esc(w)}</span></li>`).join('')}</ul></details>` : '';
  const undo = !i ? '' : i.state === 'undone' ? '<p class="small">This was undone.</p>' : i.blocked ? '<p class="small">Undo the newer changes to these files first.</p>' : i.undoable ? `<button class="btn" data-undo>${i.kind === 'copy' || i.kind === 'move' ? 'Undo this sort' : 'Undo this change'}</button>` : '<p class="small">This can\'t be undone.</p>';
  const facts = i && ['copy', 'move', 'remove'].includes(i.kind) ? `<dl><dt>${i.kind === 'remove' ? 'Old folder' : 'From'}</dt><dd class="path">${esc(i.from)}</dd><dt>${i.kind === 'remove' ? 'Album' : 'To'}</dt><dd class="path">${esc(i.to)}</dd><dt>Result</dt><dd>${many(i.n, 'file')} ${{ copy: 'copied and checked', move: 'moved', remove: 'sent to the Recycle Bin' }[i.kind]}</dd>${i.kind === 'copy' && i.state !== 'undone' ? `<dt>Old folder</dt><dd>${i.removable ? `Still has these files, using ${size(i.bytes)}` : 'Files removed'}</dd>` : ''}</dl>` : i ? changesHTML(i.groups).replace('In File Explorer', 'What changed').replace(/<p class="small">Editing apps[^<]*<\/p>/, '') : '';
  const ask = S.oldAsk ? `<p style="margin-top:18px"><b>Send these files to the Recycle Bin?</b> Every copy is checked again first.</p><div class="acts" style="margin-top:12px"><button class="btn" data-oldask="">Go back</button><button class="btn danger" data-oldgo>Remove files</button></div>` : `<div class="acts" style="margin-top:18px">${i?.removable && i.state !== 'undone' ? '<button class="btn" data-oldask="1">Remove from old folder</button>' : ''}${undo}</div>`;
  return [`${words('history')}<div class="list hist" style="margin-top:34px"><table><thead><tr><th scope="col">Change</th><th scope="col">Files</th></tr></thead><tbody>${S.runs.map(r => `<tr class="mon pickrow${r.id === S.runId ? ' on' : ''}"><th scope="row"><button data-run="${r.id}" aria-pressed="${r.id === S.runId}"><span class="fi">${fold}</span><span>${esc(r.title)}<br><span class="small">${longDay(r.when)}${STATES[r.state] ? `, ${STATES[r.state]}` : ''}</span></span></button></th><td>${num(r.n)}</td></tr>`).join('')}</tbody></table></div>`,
    !i ? '' : `<div class="col"><div class="list"><div class="card" style="margin:58px 6px 20px">${tape('left:-14px;top:-9px;rotate:-24deg', 'mustard')}<h2 class="date">${esc(i.title)}</h2><p class="small" style="margin:-8px 0 14px">${longDay(i.when)}, ${clock(+i.when.slice(11, 13) * 60 + +i.when.slice(14, 16))}</p>${i.show.length ? `<div class="sheet" style="margin:0 0 16px">${i.show.map(k => pic(k)).join('')}</div>` : ''}${facts}${i.note ? `<p class="small" style="margin-top:12px">${esc(i.note)}</p>` : ''}${kept}<div id="histact">${ask}</div></div></div></div>${art(moth, 'width:130px;right:60px;bottom:36px;rotate:-14deg;filter:drop-shadow(0 6px 5px #0006)', 'wide behind')}`];
}
const histTick = j => { const e = $('#histact'); if (e) e.innerHTML = `<p style="margin-top:18px"><b>${j.total && j.done < j.total ? `${num(j.done)} of ${num(j.total)}` : 'Working'}</b></p><button class="btn" data-stopjob="${j.id}" style="margin-top:10px">Stop</button>`; };
async function undoRun() {
  const i = S.runInfo; let count = 0; const left = []; let note = '';
  try { for (const id of i.ids) { const r = (await run('undo', { run: id }, histTick)).result; count += r.count; left.push(...r.left); note ||= r.note; } } catch (e) { say(e.message); }
  S.runs = null; S.hot = []; await reload(); await loadRuns(); if (S.page === 2) draw('#L tbody [aria-pressed=true]'); if (T.stage !== 'copying') { T.plan = null; if (T.stage !== 'idle') { T.stage = 'idle'; T.result = null; T.choice = ''; } }
  if (count || left.length) say(left.length ? `${many(count, 'file is', 'files are')} back. ${many(left.length, 'file')} stayed: ${left[0][1]}.` : i.kind === 'copy' || i.kind === 'copyto' ? `Undone. The ${many(count, 'copy', 'copies')} went to the Recycle Bin.` : `Undone. ${many(count, 'file is', 'files are')} back where ${count === 1 ? 'it was' : 'they were'}.`);
}
async function removeOldRun() {
  S.oldAsk = false; try { const r = (await run('remove', { run: S.runId }, histTick)).result; say(r.skipped.length ? `Removed ${many(r.count, 'file')}. ${many(r.skipped.length, 'file was', 'files were')} kept: ${r.skipped[0][1]}.` : `Removed ${many(r.count, 'file')} from the old folder, ${size(r.bytes)}. They're in the Recycle Bin.`); } catch (e) { say(e.message); }
  S.runs = null; await loadRuns(); if (S.page === 2) draw('#L tbody [aria-pressed=true]');
}
