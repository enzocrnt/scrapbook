'use strict';
/* The album as the server read it, and small helpers every page uses. */
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sept', 'Oct', 'Nov', 'Dec'];
const num = n => n.toLocaleString('en'), pad = n => String(n).padStart(2, '0'), lower = s => s.toLowerCase();
const many = (n, one, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`;
const size = b => b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b >= 1e7 ? `${Math.round(b / 1e6)} MB` : b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`;
const bytes = l => l.reduce((n, x) => n + x.size, 0);
const even = (list, n) => list.length <= n ? list : Array.from({ length: n }, (_, i) => list[Math.floor(i * list.length / n)]); // a few from across the day
const clock = t => `${(Math.floor(t / 60) + 11) % 12 + 1}:${pad(t % 60)} ${t < 720 ? 'AM' : 'PM'}`;
const length = s => s >= 3600 ? `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}` : `${Math.floor(s / 60)}:${pad(s % 60)}`;
const opts = (list, on) => Object.entries(list).map(([k, n]) => `<option value="${esc(k)}" ${k === on ? 'selected' : ''}>${esc(n)}</option>`).join('');

/* ----- talking to the server ----- */
async function api(path, body) {
  let answer;
  try { answer = await fetch(`/api/${path}`, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); }
  catch { throw new Error('Scrapbook stopped answering. Close it and open it again.'); }
  const data = await answer.json(); if (!answer.ok) throw new Error(data.error || 'Something went wrong.'); return data;
}
const pause = ms => new Promise(done => setTimeout(done, ms));
let working = 0; // while something runs, the page doesn't look for outside changes
async function run(path, body = {}, tick) { // start something and wait for it, with progress on the way
  working++;
  try {
    let job = await api(path, body); const id = job.id;
    while (job.state === 'running') { tick?.(job); await pause(180); job = await api('job'); if (job.id !== id) throw new Error('Something else started. Try again.'); }
    if (job.state === 'failed') throw new Error(job.error); return job;
  } finally { working--; }
}

/* ----- state ----- */
const S = {
  page: 0, view: 'year', layout: 'six', year: 0, month: '', day: 0, kind: 'main', cam: '', naming: '', tripForm: null, pick2: null, folders: false, hot: [],
  names: {}, trips: [], covers: {}, fav: new Set(), fresh: new Set(), root: '', cams: [''], loaded: false, ask: true,
  q: '', hit: 0, back: null, favY: '', clean: 'space', bin: new Set(), binAsk: false, spaceY: 0, twins: null, runs: null, runId: null, runInfo: null,
};
let TODAY = '', HOME = {};
const byKey = new Map(), MON = new Map();
const KINDCODE = { p: 'photo', v: 'video', s: 'shot', c: 'saved' };
const KINDS = { main: 'Photos and videos', video: 'Only videos', shot: 'Screenshots', saved: 'Saved from chats', all: 'Everything' };

function setAlbum(data) {
  byKey.clear(); MON.clear(); S.loaded = true; S.twins = null;
  Object.assign(S, { root: data?.root || '', names: data?.names || {}, trips: data?.trips || [], covers: data?.covers || {}, cams: data?.cams || [''], fresh: new Set(data?.fresh || []), fav: new Set() });
  for (const [key, id, t, k, cam, bytes, name, dir, secs, fav, vid, also] of data?.files || []) addItem({ key, id, t, kind: KINDCODE[k], cam: data.cams[cam], size: bytes, name, dir: data.dirs[dir], secs, vid: !!vid, also }, fav);
  finish();
}
function addItem(x, fav) {
  byKey.set(x.key, x); if (fav) S.fav.add(x.key);
  const mid = x.id.slice(0, 7), d = +x.id.slice(8); let m = MON.get(mid);
  if (!m) MON.set(mid, m = { id: mid, y: +mid.slice(0, 4), m: +mid.slice(5), days: [], at: new Map(), p: 0, v: 0 });
  let day = m.at.get(d); if (!day) { m.at.set(d, day = { d, items: [], p: 0, v: 0 }); m.days.push(day); }
  day.items.push(x); x.vid ? (day.v++, m.v++) : (day.p++, m.p++);
}
function finish() { for (const m of MON.values()) { m.days.sort((a, b) => a.d - b.d); m.picks = null; } monthsInOrder = null; }
let monthsInOrder = null;
function dropItems(keys) { // deleted photos leave the page right away
  const all = [...byKey.values()].filter(x => !keys.includes(x.key)), fav = new Set(S.fav); byKey.clear(); MON.clear(); S.fav = new Set(); all.forEach(x => addItem(x, fav.has(x.key))); finish();
}

/* ----- asking the album things ----- */
const mon = id => MON.get(id) || { id, y: +id.slice(0, 4), m: +id.slice(5, 7), days: [], at: new Map(), p: 0, v: 0, picks: [] };
const filled = () => monthsInOrder ||= [...MON.values()].sort((a, b) => a.id < b.id ? -1 : 1);
const yearsNow = () => [...new Set(filled().map(m => m.y))], latest = () => yearsNow().at(-1) || +TODAY.slice(0, 4), bare = () => !byKey.size;
const yearOf = y => NAMES.map((_, i) => mon(`${y}-${pad(i + 1)}`));
const total = (list, k) => list.reduce((n, x) => n + x[k], 0);
const itemsOf = (m, d) => m.at.get(d)?.items || [];
const between = (a, b) => filled().filter(m => a.slice(0, 7) <= m.id && m.id <= b.slice(0, 7)).flatMap(m => m.days.filter(d => a <= dayId(m, d.d) && dayId(m, d.d) <= b).flatMap(d => d.items));
const everything = () => [...byKey.values()], media = l => l.filter(x => x.kind === 'photo' || x.kind === 'video');
const kindIs = (x, k) => k === 'all' || (k === 'main' ? x.kind === 'photo' || x.kind === 'video' : k === 'video' ? x.vid : x.kind === k), inKind = (x, k = S.kind) => (!S.cam || x.cam === S.cam) && kindIs(x, k);
const picks = m => { // a month's cover first, then favorites, then a few from across the month
  if (m.picks) return m.picks; const all = m.days.flatMap(d => d.items), photos = all.filter(x => x.kind === 'photo'), from = photos.length ? photos : all, cover = byKey.get(S.covers[`m:${m.id}`]);
  return m.picks = [...new Set([...(cover ? [cover] : []), ...even(from.filter(x => S.fav.has(x.key)), 4), ...even(from, 6)])];
};
const dayId = (m, d) => `${m.id}-${pad(d)}`, monthOf = id => ({ id: id.slice(0, 7), y: +id.slice(0, 4), m: +id.slice(5, 7) });
const tripOf = id => S.trips.find(t => t.a <= id && id <= t.b), tripsIn = m => S.trips.filter(t => t.a.slice(0, 7) <= m.id && m.id <= t.b.slice(0, 7));
const pretty = id => `${SHORT[+id.slice(5, 7) - 1]} ${+id.slice(8)}`, prettyLong = id => `${NAMES[+id.slice(5, 7) - 1]} ${+id.slice(8)}, ${id.slice(0, 4)}`;
const spanOf = t => t.a === t.b ? pretty(t.a) : `${pretty(t.a)} to ${t.a.slice(0, 7) === t.b.slice(0, 7) ? +t.b.slice(8) : pretty(t.b)}`;
const utc = id => Date.UTC(+id.slice(0, 4), +id.slice(5, 7) - 1, +id.slice(8)), gapDays = (a, b) => Math.round((utc(b) - utc(a)) / 864e5);
const nameOf = (m, d) => S.names[dayId(m, d)] || '', weekday = (m, d) => new Date(m.y, m.m - 1, d).toLocaleDateString('en', { weekday: 'long' }), short = m => SHORT[m.m - 1];
const small = x => `/small/${typeof x === 'string' ? x : x.key}`, big = x => `/big/${x.key}`;
const pic = (x, more = '') => `<img src="${small(x)}" alt="" decoding="async" draggable="false" ${more}>`;
const whatIs = x => x.vid ? 'video' : x.kind === 'shot' ? 'screenshot' : 'photo';
