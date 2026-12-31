// The thinking map: the question, what was read, what was thought, where it went wrong, and the answer.
{
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const svg = (tag, at) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in at) e.setAttribute(k, at[k]); return e; };
const tidy = t => t.replace(/<\/?(think|tool_call)>|<\|(im_end|eot_id|end)\|>|^ANSWER:|\*\*/g, '').trim();
const doing = t => { try { const c = JSON.parse(t.match(/\{[\s\S]*\}/)[0]); return c.name == 'list_files' ? 'Looked in the folder' : c.name == 'read_file' ? `Opened ${c.arguments.path}` : c.name; } catch { return 'Tried to use a tool'; } };
const words = s => s.kind == 'tool_call' ? doing(s.text) : tidy(s.text);
const SOURCE = { tool: 'From a file or tool', model: 'Written by the model', bridge: 'Written by the Micro-Healer', user: 'Written by you', kept: 'Flagged, and kept by you' };
const MONITOR = { rules: 'Fixed rules', provenance: 'Source check', guard: 'Safety model', forecast: 'Forecast', consensus: 'Critics', engine: 'mide itself' };

let tree = null, turn = 0, line = 0, picked = null, places = new Map(), view = { x: 0, y: 0, k: 1 }, moved = false, waiting = 0, wanted = '', size = { w: 0, h: 0 }, open = new Set(), made = new Map(), lines = new Map(), fresh = true;
const small = () => $('dgraph').clientWidth < 700, still = matchMedia('(prefers-reduced-motion: reduce)');
const post = async (url, body) => {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }), d = await r.json();
  if (!r.ok) throw Error(typeof d.detail == 'string' ? d.detail : 'That could not be done.'); return d;
};
const T = () => tree?.turns[turn], L = () => T()?.lines[line];

async function refresh() {
  waiting = 0; if ($('debug-page').hidden) return;
  let next; try { next = await (await fetch('/api/chat/tree')).json(); } catch { $('dnote').textContent = 'mide is not answering.'; return; }
  const had = tree ? JSON.stringify([tree.turns.length, tree.turns[tree.at]?.lines.length]) : ''; tree = next;
  const now = JSON.stringify([tree.turns.length, tree.turns[tree.at]?.lines.length]);
  if (had != now) show(Math.max(0, tree.at)); else draw();
}
const soon = () => { if (!waiting) waiting = setTimeout(refresh, 140); };
function show(n) { const other = n != turn || !made.size; turn = n; line = T()?.shown ?? 0; picked = null; moved = false; if (other) { open.clear(); fresh = true; made.clear(); lines.clear(); $('dnodes').replaceChildren(); $('dedges').replaceChildren(); } draw(); }

function draw() {
  const some = !!T(); $('dempty').hidden = some; $('dbody').hidden = !some; if (!some) return;
  const n = tree.turns.length; $('dturns').hidden = n < 2; $('dcount').textContent = `Question ${turn + 1} of ${n}`; $('dprev').disabled = !turn; $('dnext').disabled = turn == n - 1;
  drawMap(); drawInspector(); const l = L(); $('duse').hidden = tree.running || l.status != 'completed' || (turn == tree.at && line == T().shown);
}
$('dprev').onclick = () => show(turn - 1); $('dnext').onclick = () => show(turn + 1);

// what goes on the map
const PUT = { bridge: 'mide put this in', user: 'You put this in', kept: 'You kept this' }, KIND = { tool_call: 'Read', tool_result: 'Read', reasoning: 'Thought', answer: 'Answer' };
const fileOf = s => { try { return JSON.parse(s.text.match(/\{[\s\S]*\}/)[0]).arguments.path; } catch { return ''; } };
const blame = s => (s?.causes || []).find(c => c.share >= .2 && c.kind == 'document')?.name;
function gather() {
  const t = T(), home = new Map(), seen = new Set(), order = [t.shown, ...t.lines.keys()].filter((x, i, a) => t.lines[x] && a.indexOf(x) == i), splits = new Map(), groups = [], cuts = [];
  for (const j of order) { const path = t.lines[j].path, at = path.findIndex(h => !seen.has(h)); if (j != order[0]) splits.set(j, at < 0 ? path.at(-1) : path[at - 1]); path.forEach(h => seen.add(h)); }
  const forks = new Set(splits.values()), blamed = new Set(Object.values(t.steps).map(blame)); seen.clear(); places = new Map([['root', { id: 'root', root: true, key: 'root', text: t.text }]]);
  for (const j of order) {
    const l = t.lines[j], first = j == order[0], out = []; let before = first ? 'root' : home.get(splits.get(j)) || 'root', call = null;
    const add = c => { c.line = j; c.key = c.id; places.set(c.id, c); out.push(c); return c; };
    if (first) t.documents.forEach((d, n) => add({ id: 'doc' + n, doc: true, file: d, text: d, tag: 'You attached this', group: 'Read', keep: blamed.has(d) }));
    for (const h of l.path) {
      if (seen.has(h)) continue; seen.add(h); const s = t.steps[h], text = words(s), cut = s.note.cut, group = KIND[s.kind], last = out.at(-1);
      if (s.kind == 'tool_result' && call) { call.result = tidy(s.text); if (cut.length) { call.s = s; call.tag = 'One line taken out'; call.keep = true; } home.set(h, call.id); if (forks.has(h)) call.keep = true; side(cut, h, call); call = null; continue; }
      if (!text && !cut.length) { home.set(h, last?.id || before); if (last && forks.has(h)) last.keep = true; continue; }
      const plain = s.source == 'model' && !cut.length;
      if (s.kind == 'answer' && plain && last?.sum && !open.has('Answer' + j) && !forks.has(last.ids.at(-1))) { last.text += ' ' + text; last.ids.push(h); home.set(h, last.id); if (forks.has(h)) last.keep = true; continue; }
      const c = add({ id: h, s, text: text || 'End of reply', group, ids: [h], sum: s.kind == 'answer' && plain, tag: PUT[s.source] || (cut.length ? 'Its next try' : ''), keep: !plain || forks.has(h), file: s.kind == 'tool_call' ? fileOf(s) : '' });
      if (blamed.has(c.file)) c.keep = true; home.set(h, c.id); call = s.kind == 'tool_call' ? c : null; side(cut, h, c);
    }
    function side(cut, h, by) { cut.forEach((c, n) => { const s = t.steps[h], from = blame(s); cuts.push({ id: c.hash, key: c.hash, cut: c, of: h, n, line: j, by: by.id, text: words(c), from, main: first }); }); }
    l.ended_by.forEach((c, n) => cuts.push({ id: c.hash + j, key: c.hash + j, cut: c, of: l.path.at(-1), n, line: j, by: out.at(-1)?.id || before, text: words(c), end: true, main: first }));
    // fold: what matters always shows, then the first and the last
    const fold = (name, all, max) => {
      const key = name + j; let list = all;
      if (all.length > max + 1 && !open.has(key)) { const keep = new Set(all.filter(c => c.keep || c.id == picked)); for (const c of [all[0], ...all.slice(1).reverse()]) if (keep.size < max) keep.add(c); list = all.filter(c => keep.has(c)); all.forEach(c => { if (!keep.has(c)) places.delete(c.id); }); }
      const hidden = all.length - list.length;
      if (hidden || open.has(key)) list = [...list, { id: 'more' + key, key: 'more' + key, more: key, text: hidden ? `${hidden} more` : 'Show less', line: j }];
      list.forEach(c => places.set(c.id, c)); return list;
    };
    if (first) for (const name of ['Read', 'Thought', 'Answer']) { const all = out.filter(c => c.group == name); if (all.length) groups.push({ id: 'g' + name, name, cards: fold(name, all, name == 'Thought' ? 3 : 4), line: j, from: 'root' }); }
    else { const kept = l.path.length && t.steps[l.path.find(h => home.get(h) == out[0]?.id)], twin = kept?.source == 'kept' && cuts.find(c => c.cut.text == kept.text && c.line != j); groups.push({ id: 't' + j, name: l.label, status: out.length ? STATUS[l.status] || '' : 'Came out the same', cards: out.length ? fold('Try', out, 3) : [], line: j, from: twin ? twin.id : before, extra: true }); }
  }
  cuts.forEach(c => { if (!places.has(c.by)) c.by = 'root'; if (c.id == c.by) c.id = c.key += 'x'; places.set(c.id, c); });
  return { groups, cuts };
}
const STATUS = { running: 'Thinking', completed: 'Finished', halted: 'Stopped', budget: 'Ran out of steps', error: 'Broke' };

// drawing it: every card is as tall as its words
const RW = 236, CW = 440, SW = 272, GAP = 60;
function card(c, w, n) {
  let e = made.get(c.id); if (!e) { e = el(c.label ? 'div' : 'button', ''); e.style.setProperty('--d', (fresh ? n : 0) + 'ms'); e.dataset.id = c.id; e.classList.add('in'); made.set(c.id, e); $('dnodes').append(e); if (!c.label) { e.type = 'button'; e.onpointerenter = m => { if (m.pointerType == 'mouse') light(e.dataset.id); }; e.onpointerleave = () => light(null); e.onclick = () => c.more || e.dataset.more ? unfold(e.dataset.more) : pick(picked == e.dataset.id ? null : e.dataset.id); } }
  const lit = c.root || c.line == T().shown || c.line == line, kind = c.label ? 'glabel' : 'gnode ' + (c.root ? 'root' : c.more ? 'more' : c.cut ? 'cut' : c.s && c.tag && c.s.source != 'model' && !c.result ? 'new' : c.group == 'Answer' ? 'say' : c.group == 'Read' ? 'act' : '');
  e.className = `${kind}${lit ? '' : ' off'}${e.classList.contains('in') ? ' in' : ''}${e.classList.contains('lit') ? ' lit' : ''}`; if (c.more) e.dataset.more = c.more; if (!c.label) { e.setAttribute('aria-pressed', c.id == picked); e.tabIndex = c.id == (picked || 'root') || c.more ? 0 : -1; }
  const note = c.cut ? (c.end ? 'Stopped here' : c.cut.kind == 'tool_result' ? 'Taken out' : 'Cut out') + (c.from && c.cut.kind != 'tool_result' ? `. It came from ${c.from}` : '') : c.label ? c.status : c.tag, body = c.result && !c.tag ? c.result.replace(/\s+/g, ' ').slice(0, 160) : '', key = JSON.stringify([c.text, note, body]);
  if (e.dataset.key != key) { e.dataset.key = key; e.replaceChildren(el('span', '', c.text), ...(body ? [el('small', 'peek', body)] : []), ...(note ? [el('small', '', note)] : [])); }
  e.style.width = w ? w + 'px' : ''; c.w = e.offsetWidth; c.h = e.offsetHeight; return c;
}
const put = (c, x, y) => { c.x = x; c.y = y; const e = made.get(c.id); e.style.transform = `translate(${x}px,${y}px)`; };
function drawMap() {
  const { groups, cuts } = gather(), tight = small(), edges = [], box = $('dgraph').clientWidth; if (!box) return; $('dgraph').classList.toggle('tall', tight);
  let n = 0; const root = card(places.get('root'), tight ? box - 32 : RW, 0), labels = new Map();
  for (const g of groups) { const l = { id: g.id, label: true, text: g.name, status: g.extra ? g.status : '', line: g.line }; places.set(g.id, l); labels.set(g, card(l, 0, g.extra ? 1200 : 260)); g.cards.forEach(c => { c.g = g; card(c, c.more ? 0 : tight ? box - 56 : CW, g.extra ? 1200 + 25 * n++ : c.s?.note.cut.length ? (n++, 1780) : 450 + 45 * Math.min(n++, 12)); }); }
  cuts.forEach(c => card(c, tight ? box - 80 : SW, 1050));
  if (tight) {
    let y = 0; put(root, 0, y); y += root.h + 26;
    for (const g of groups) { const l = labels.get(g); put(l, 0, y); const top = y + l.h; y = top + 8; let end = y; for (const c of g.cards) { put(c, 24, y); end = y + Math.min(c.h / 2, 26); edges.push([g.id + c.id, `M8 ${end - 14} Q8 ${end} 24 ${end}`, c.line]); y += c.h + 10; for (const k of cuts.filter(k => k.by == c.id)) { put(k, 48, y); edges.push([k.id, `M36 ${y - 10} V${y + k.h / 2} H48`, k.line, 'cut']); y += k.h + 10; } } if (g.cards.length) edges.push([g.id, `M8 ${top + 4} V${end - 14}`, g.line]); y += 20; }
    for (const k of cuts) if (k.x == null) { put(k, 24, y); y += k.h + 10; } size = { w: box - 32, h: y };
  } else {
    // columns: question, branch names, cards, what was cut, then the other tries in the same way
    const LX = RW + GAP, wide = Math.max(...groups.filter(g => !g.extra).map(g => labels.get(g).w), 0), CX = LX + wide + 44, col = new Map(), full = [];
    const beside = (list, x, floor = 0) => { let low = floor; for (const c of list.sort((a, b) => a.want - b.want)) { put(c, x, Math.max(low, c.want)); low = c.y + c.h + 14; full.push(c); } };
    let y = 0; for (const g of groups.filter(g => !g.extra)) { const l = labels.get(g), top = y; g.cards.forEach(c => { put(c, CX, y); c.d = 0; y += c.h + 12; }); put(l, LX, (top + y - 12 - l.h) / 2); y += 24; }
    let tall = Math.max(0, y - 36); const mains = cuts.filter(c => c.main); mains.forEach(c => { const by = places.get(c.by), of = mains.filter(k => k.by == c.by), h = of.reduce((s, k) => s + k.h + 14, -14); c.want = (by.y ?? 0) + (by.h - h) / 2 + of.slice(0, of.indexOf(c)).reduce((s, k) => s + k.h + 14, 0); c.d = 0; });
    let x = CX + CW + GAP; if (mains.length) { beside(mains, x); x += SW + GAP; }
    // a try stands in the first column to the right of where it split off
    const left = groups.filter(g => g.extra); for (let d = 1; left.length && d < 20; d++) {
      const now = left.filter(g => { const f = places.get(g.from); return f && (f.d ?? 0) < d && f.y != null || d == 19; }); let low = 0, cutsHere = [], w = CW;
      for (const g of now) { left.splice(left.indexOf(g), 1); const l = labels.get(g), f = places.get(g.from), mine = cuts.filter(c => !c.main && c.line == g.line); let at = Math.max(low, (f?.y ?? 0)); put(l, x, at); l.d = d; at += l.h + 10; g.cards.forEach(c => { put(c, x, at); c.d = d; at += c.h + 12; }); mine.forEach(c => { c.want = (places.get(c.by)?.y ?? l.y); c.d = d; }); cutsHere.push(...mine); low = at + 26; }
      tall = Math.max(tall, low - 38); x += w + GAP; if (cutsHere.length) { beside(cutsHere, x); x += SW + GAP; }
    }
    const all = [...places.values()].filter(c => c.x != null && c != root); tall = Math.max(tall, ...all.map(c => c.y + c.h));
    const spine = groups.filter(g => !g.extra).map(g => labels.get(g)), mid = spine.length ? (spine[0].y + spine.at(-1).y + spine.at(-1).h) / 2 : 0; put(root, 0, Math.max(0, mid - root.h / 2)); size = { w: x - GAP, h: Math.max(tall, root.y + root.h) };
    const bend = (a, b, c, d) => { const m = Math.max(24, (c - a) * .55); return `M${a} ${b} C${a + m} ${b} ${c - m} ${d} ${c} ${d}`; }, my = c => c.y + c.h / 2;
    const cross = (a, b, c, d) => { // straight past anything that stands in between
      const solid = all.filter(k => k.x < c - 4 && k.x + k.w > a + 4 && !k.label); let way = b; const hit = v => solid.find(k => v > k.y - 7 && v < k.y + k.h + 7); if (!solid.length) return bend(a, b, c, d);
      if (hit(way)) { const tries = solid.flatMap(k => [k.y - 8, k.y + k.h + 8]).filter(v => !hit(v)).sort((p, q) => Math.abs(p - b) - Math.abs(q - b)); way = tries[0] ?? tall + 20; } const s = Math.min(...solid.map(k => k.x)) - 12, e = Math.max(...solid.map(k => k.x + k.w)) + 12; return `M${a} ${b} C${a + 26} ${b} ${s - 26} ${way} ${s} ${way} H${e} C${e + 22} ${way} ${c - 22} ${d} ${c} ${d}`; };
    for (const g of groups) { const l = labels.get(g);
      if (!g.extra) { edges.push([g.id, bend(RW, my(root), LX - 12, my(l)), g.line, 'trunk']); g.cards.forEach(c => edges.push([g.id + c.id, bend(LX + l.w + 10, my(l), CX, my(c)), c.line])); }
      else { const f = places.get(g.from) || root; edges.push([g.id, cross(f.x + f.w, my(f), l.x - 10, my(l)), g.line, 'trunk']); if (g.cards.length > 1) edges.push([g.id + 's', g.cards.slice(1).map((c, i) => `M${c.x + 22} ${g.cards[i].y + g.cards[i].h} V${c.y}`).join(''), g.line]); }
    }
    for (const c of cuts) { const by = places.get(c.by); if (by.x == null || c.x == null) continue; edges.push([c.id, cross(by.x + by.w, my(by), c.x, my(c)), c.line, 'cut']);
      const file = c.main && c.from && [...places.values()].find(p => p.file == c.from && p.d === 0); if (file) edges.push(['why' + c.id, bend(file.x + file.w, my(file), c.x, c.y + Math.min(20, c.h / 4)), c.line, 'why']); }
  }
  for (const c of cuts) { const by = places.get(c.by), e = made.get(c.id); if (by.x != null && c.x != null && !c.end) { e.style.setProperty('--fx', by.x - c.x + 'px'); e.style.setProperty('--fy', by.y - c.y + 'px'); } }
  // keep what is still there, drop what is gone
  made.forEach((e, id) => { if (!places.has(id)) { e.remove(); made.delete(id); } }); const now = new Set(edges.map(e => e[0]));
  lines.forEach((e, id) => { if (!now.has(id)) { e.remove(); lines.delete(id); } });
  for (const [id, d, of, cls] of edges) { let e = lines.get(id); if (!e) { e = svg('path', { pathLength: 1 }); e.style.setProperty('--d', (!fresh ? 0 : cls == 'trunk' && of == T().shown ? 40 : cls == 'cut' ? 2250 : cls == 'why' ? 2450 : of == T().shown ? 360 : 1150) + 'ms'); lines.set(id, e); $('dedges').append(e); } e.setAttribute('d', d); e.setAttribute('class', `${cls || 'twig'}${of == T().shown || of == line ? '' : ' off'}${e.classList.contains('lit') ? ' lit' : ''}`); }
  $('dedges').setAttribute('width', size.w); $('dedges').setAttribute('height', size.h); $('dworld').style.width = size.w + 'px'; $('dworld').style.height = size.h + 'px'; fresh = false; if (!moved) fit(); else place();
}
// the way from the question to a card, and for a cut thought the file behind it
let dimming = 0;
function light(id) {
  clearTimeout(dimming); if (!id) return void (dimming = setTimeout(() => glow([], []), 90)); let c = places.get(id); if (!c || c.root || c.more) return glow([], []);
  const nodes = [], ways = [], cut = c => { nodes.push(c.id); ways.push(c.id, 'why' + c.id); const f = c.from && [...places.values()].find(p => p.file == c.from && p.d === 0); if (f && lines.has('why' + c.id)) nodes.push(f.id); };
  if (!c.cut) places.forEach(k => { if (k.cut && k.by == c.id) cut(k); });
  for (let n = 0; c && n < 60; n++) { if (c.cut) { cut(c); c = places.get(c.by); continue; } nodes.push(c.id); if (!c.g) break; nodes.push(c.g.id); ways.push(c.g.id + (c.g.extra ? 's' : c.id), c.g.id); c = places.get(c.g.from); }
  nodes.push('root'); glow(nodes, ways);
}
function glow(nodes, ways) {
  const on = nodes.length > 0, box = $('dedges'); $('dworld').classList.toggle('tracing', on); box.classList.toggle('tracing', on); made.forEach((e, id) => e.classList.toggle('lit', nodes.includes(id))); lines.forEach((e, id) => e.classList.toggle('lit', ways.includes(id)));
  box.querySelectorAll('.spark').forEach(e => e.remove()); if (!on || still.matches) return;
  ways.slice().reverse().map(id => lines.get(id)).filter(e => e && !e.matches('.cut,.why')).forEach((e, n) => { const s = svg('path', { d: e.getAttribute('d'), pathLength: 1, class: 'spark' }); s.style.setProperty('--d', n * 300 + 'ms'); s.onanimationend = () => s.remove(); box.append(s); });
}
function unfold(key) { open.has(key) ? open.delete(key) : open.add(key); moved = true; drawMap(); }
const room = () => { const g = $('dgraph'); return { w: g.clientWidth - ($('dside').hidden || small() ? 0 : $('dside').offsetWidth), h: g.clientHeight }; };
function place() { $('dworld').style.transform = small() ? '' : `translate(${view.x}px,${view.y}px) scale(${view.k})`; }
function fit(least = .74) {
  const { w, h } = room(); if (!w || small()) return place(); const k = Math.max(least, Math.min(1.12, (w - 56) / size.w, (h - 84) / size.h));
  view = { k, x: Math.max(28, (w - size.w * k) / 2), y: Math.max(16, (h - 60 - size.h * k) / 2) }; if (tree.running) view.y = Math.min(view.y, h - size.h * k - 70); place();
}
function zoom(by, x, y) {
  const r = room(); x ??= r.w / 2; y ??= r.h / 2; const k = Math.max(.25, Math.min(2, view.k * by));
  view.x = x - (x - view.x) * k / view.k; view.y = y - (y - view.y) * k / view.k; view.k = k; moved = true; place();
}
function reveal(id) {
  const p = places.get(id); if (!p || p.x == null) return; if (small()) return made.get(id).scrollIntoView({ block: 'nearest', behavior: still.matches ? 'auto' : 'smooth' });
  const { w, h } = room(), X = p.x * view.k + view.x, Y = p.y * view.k + view.y, r = X + p.w * view.k, b = Y + p.h * view.k;
  if (r > w - 44) view.x -= r - w + 44; if (X < 20) view.x += 20 - X; if (b > h - 76) view.y -= b - h + 76; if (Y < 20) view.y += 20 - Y; place();
}
function pick(id, focus) {
  picked = id; moved = true; const p = places.get(id); if (p && p.line != null) line = p.line; if (!p) line = T().shown; $('dside').hidden = !p || !!p.label; draw(); if (p) reveal(id); if (focus) made.get(id)?.focus({ preventScroll: true });
}
$('dclose').onclick = () => { const id = picked; pick(null); made.get(id)?.focus({ preventScroll: true }); };
addEventListener('keydown', e => { if (e.key == 'Escape' && picked && !$('debug-page').hidden) $('dclose').click(); });
$('dgraph').onpointerdown = e => {
  if (small() || e.target.closest('.gnode,.dzoom,a')) return; const g = $('dgraph'), a = [e.clientX - view.x, e.clientY - view.y], at = [e.clientX, e.clientY]; let went = false; g.setPointerCapture(e.pointerId); g.classList.add('drag');
  g.onpointermove = m => { if (Math.hypot(m.clientX - at[0], m.clientY - at[1]) > 4) went = true; if (!went) return; view.x = m.clientX - a[0]; view.y = m.clientY - a[1]; moved = true; place(); }; g.onpointerup = g.onpointercancel = () => { g.onpointermove = g.onpointerup = null; g.classList.remove('drag'); if (!went && picked) pick(null); };
};
$('dgraph').addEventListener('wheel', e => {
  if (small() || (document.body.dataset.embed && !e.ctrlKey && !e.metaKey)) return; e.preventDefault(); const b = $('dgraph').getBoundingClientRect();
  if (e.ctrlKey || e.metaKey) return zoom(Math.exp(-e.deltaY * .008), e.clientX - b.left, e.clientY - b.top);
  view.x -= e.deltaX; view.y -= e.deltaY; moved = true; place();
}, { passive: false });
$('dgraph').onkeydown = e => {
  const keys = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }, d = keys[e.key]; if (!d) return; e.preventDefault();
  const from = places.get(document.activeElement?.dataset?.id) || places.get(picked) || places.get('root'), mid = p => [p.x + p.w / 2, p.y + p.h / 2], [a, b] = mid(from); let best = null, dist = 1e9;
  places.forEach((p, id) => { if (p.label || p.more || p.x == null || p == from) return; const [x, y] = mid(p), dx = x - a, dy = y - b, along = dx * d[0] + dy * d[1], off = Math.abs(dx * d[1]) + Math.abs(dy * d[0]); if (along > 8 && along + off * 3 < dist) { dist = along + off * 3; best = id; } });
  if (best) pick(best, true);
};
$('zin').onclick = () => zoom(1.25); $('zout').onclick = () => zoom(.8); $('zfit').onclick = () => { moved = false; fit(.3); moved = true; };

// the inspector
function diff(a, b) {
  // Words both sides share stay plain. The rest is marked on the side it stands on.
  const A = a.split(/\s+/), B = b.split(/\s+/), key = w => w.toLowerCase().replace(/[^\p{L}\p{N}@.]/gu, ''), t = Array.from({ length: A.length + 1 }, () => new Uint16Array(B.length + 1));
  for (let i = A.length - 1; i >= 0; i--) for (let j = B.length - 1; j >= 0; j--) t[i][j] = key(A[i]) == key(B[j]) ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  const keepA = new Set, keepB = new Set; let i = 0, j = 0;
  while (i < A.length && j < B.length) if (key(A[i]) == key(B[j])) { keepA.add(i++); keepB.add(j++); } else if (t[i + 1][j] >= t[i][j + 1]) i++; else j++;
  const side = (words, keep, tag) => { const p = el('p'); words.forEach((w, n) => p.append(keep.has(n) ? document.createTextNode(w) : el(tag, '', w), ' ')); return p; };
  return [side(A, keepA, 'del'), side(B, keepB, 'ins')];
}
const fact = (name, value) => { const d = el('div', 'fact'); d.append(el('span', '', name)); value instanceof Node ? d.append(value) : d.append(el('b', '', value)); return d; };
function idRow(id) {
  const b = el('button', 'copy', 'Copy'), c = el('code', '', id), d = el('div', 'hash'); b.onclick = async () => { try { await navigator.clipboard.writeText(id); b.textContent = 'Copied'; } catch { getSelection().selectAllChildren(c); b.textContent = 'Selected'; } };
  d.append(c, b); return d;
}
function votes(v) {
  const box = el('div', 'votes'); for (const k in v) { const r = el('div'), bar = el('i'); bar.style.width = 100 * v[k] + '%'; const track = el('u'); track.append(bar); r.append(el('span', '', k[0].toUpperCase() + k.slice(1)), track, el('span', '', Math.round(100 * v[k]) + '%')); box.append(r); } return box;
}
const sure = e => `${e.mean < .25 ? 'Very sure' : e.mean < .8 ? 'Fairly sure' : 'Unsure'} (entropy ${e.mean.toFixed(2)}, lowest ${e.low.toFixed(2)})`;
async function act(button, job) { button.disabled = true; $('dnote').textContent = ''; try { await job(); } catch (e) { $('dnote').textContent = e.message; } button.disabled = false; }
function drawInspector() {
  const box = $('dinspect'), p = picked && places.get(picked), key = JSON.stringify([turn, line, picked, tree.running, p?.cut ? 1 : p?.s?.note.cut.length, p?.text]); if (box.contains(document.activeElement) && key == wanted) return; wanted = key;
  $('dside').hidden = !p; if (!p) return box.replaceChildren();
  if (p.doc) return box.replaceChildren(el('h2', '', p.file), el('p', 'quiet', 'You attached this file.'));
  if (p.root) return box.replaceChildren(el('h2', '', 'Your message'), el('p', 'full', T().text), ...(T().documents.length ? [fact('With', T().documents.join(', '))] : []));
  const t = T(), step = p.cut ? t.steps[p.of] : p.s, fine = [], cut = p.cut || step.note.cut.at(-1), which = p.cut ? p.n : step.note.cut.length - 1, out = [];
  if (cut && !p.end) {
    const file = cut.kind == 'tool_result', [a, b] = diff(words(cut), words(step)), two = el('div', 'two'), l = el('div', 'was'), r = el('div', 'now');
    l.append(el('h3', '', file ? 'The file said' : 'It thought'), a); r.append(el('h3', '', step.kind == 'tool_result' ? 'It sees now' : { bridge: 'mide put in', user: 'You put in', kept: 'Kept by you' }[step.source] || 'The model\'s next try'), b); two.append(l, r); out.push(two);
  } else out.push(el('h2', '', p.end ? 'Stopped here' : { reasoning: 'Thought', answer: 'Answer', tool_call: 'What it read', tool_result: 'What it read' }[step.kind]), el('p', 'full', p.end ? words(cut) : p.text), ...(p.result && !cut ? [el('p', 'full quiet', p.result)] : []));
  if (cut) {
    out.push(fact('Why', cut.reason)); fine.push(fact('Caught by', MONITOR[cut.monitor] || cut.monitor)); if (cut.votes) fine.push(votes(cut.votes));
    const from = (step?.causes || []).filter(c => c.share >= .2); if (from.length) out.push(fact('Because of', from[0].name));
    if (cut.entropy) fine.push(fact('The model was', sure(cut.entropy)));
  } else {
    if (step.source != 'model') out.push(fact('From', SOURCE[step.source] || step.source)); if (step.note.allowed) out.push(fact('Allowed because', step.note.allowed));
    if (step.note.entropy) fine.push(fact('The model was', sure(step.note.entropy))); if (step.note.votes && Object.keys(step.note.votes).length) fine.push(el('h3', '', 'Objections'), votes(step.note.votes));
  }
  fine.push(el('h3', '', 'SHA-256'), idRow(p.cut ? p.cut.hash : step.id));
  if (!p.end) {
    const at = { turn, line, step: step.id }, again = el('button', 'main', 'Try again from here'), form = el('form'), own = el('textarea'), use = el('button', '', 'Use this'), why = el('button', '', 'Ask it why'), said = el('div', 'said');
    again.type = why.type = 'button'; again.onclick = () => act(again, () => post('/api/chat/fork', at)); own.rows = 2; own.maxLength = 1000; own.placeholder = 'Or write what it should think instead'; own.setAttribute('aria-label', 'Your own step');
    form.onsubmit = e => { e.preventDefault(); if (own.value.trim()) act(use, () => post('/api/chat/fork', { ...at, text: own.value.trim() })); else own.focus(); }; form.append(own, use);
    why.onclick = () => act(why, async () => { said.replaceChildren(el('p', 'quiet', 'Asking.')); try { const d = await post('/api/chat/explain', at); said.replaceChildren(el('p', '', d.text), ...d.flagged.map(f => el('p', 'ill', `Flagged in its answer: “${f.text}” ${f.reason}.`)), el('p', 'quiet small', 'Its own account. It may not be the real reason.')); } catch (e) { said.replaceChildren(); throw e; } });
    const acts = el('div', 'forks'); acts.append(again);
    if (cut) { const keep = el('button', '', 'See what would have happened'); keep.type = 'button'; keep.onclick = () => act(keep, () => post('/api/chat/fork', { ...at, original: which })); acts.append(keep); }
    const rest = el('div', 'forks'); if (p.sum && p.ids.length > 1) { const each = el('button', '', 'Sentence by sentence'); each.type = 'button'; each.onclick = () => unfold('Answer' + p.line); rest.append(each); } rest.append(form, why, said); fine.unshift(rest); if (tree.running) [...acts.querySelectorAll('button'), ...rest.querySelectorAll('button')].forEach(b => b.disabled = true); out.push(acts);
  }
  const more = el('details'); more.append(el('summary', '', 'More'), ...fine); out.push(more); box.replaceChildren(...out); box.scrollTop = 0;
}
$('duse').onclick = () => act($('duse'), async () => { await post('/api/chat/switch', { turn, line }); picked = null; refresh(); });

window.Debugger = {
  async open() {
    fresh = true; made.clear(); lines.clear(); $('dnodes').replaceChildren(); $('dedges').replaceChildren(); picked = null; moved = false; $('dside').hidden = true; await refresh(); if (!T() || small()) return;
    const bad = [...places.values()].find(p => p.cut && p.main); if (bad && size.h * view.k > $('dgraph').clientHeight) { moved = true; reveal(bad.id); } // a long map opens where it went wrong
  }, soon,
  flagged(on) { $('dask').hidden = !on; },
};
let measured = 0; addEventListener('resize', () => { cancelAnimationFrame(measured); measured = requestAnimationFrame(() => { if (!$('debug-page').hidden && T()) drawMap(); }); });
document.fonts?.ready.then(() => { if (!$('debug-page').hidden && T()) drawMap(); });
if (!$('debug-page').hidden) refresh();
}
