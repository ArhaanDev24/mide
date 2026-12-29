// The debugger: every way each reply went, as a graph you can walk, compare and fork.
{
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const svg = (tag, at) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in at) e.setAttribute(k, at[k]); return e; };
const tidy = t => t.replace(/<\/?(think|tool_call)>|<\|(im_end|eot_id|end)\|>|^ANSWER:/g, '').trim();
const W = 270, H = 78, GX = 34, GY = 30;
const doing = t => { try { const c = JSON.parse(t.match(/\{[\s\S]*\}/)[0]); return c.name == 'list_files' ? 'Looks at what is in the folder' : c.name == 'read_file' ? `Opens ${c.arguments.path}` : c.name; } catch { return 'Tries to use a tool'; } };
const words = s => s.kind == 'tool_call' ? doing(s.text) : tidy(s.text);
const SOURCE = { tool: 'From a file or tool', model: 'Written by the model', bridge: 'Written by the Micro-Healer', user: 'Written by you', kept: 'Flagged, and kept by you' };
const MONITOR = { rules: 'Fixed rules', provenance: 'Source check', guard: 'Safety model', forecast: 'Forecast', consensus: 'Critics', engine: 'mide itself' };

let tree = null, turn = 0, line = 0, picked = null, places = new Map(), view = { x: 0, y: 0, k: 1 }, moved = false, waiting = 0, wanted = '';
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
  if (had != now) { turn = Math.max(0, tree.at); line = T()?.shown ?? 0; picked = null; moved = false; }
  draw();
}
const soon = () => { if (!waiting) waiting = setTimeout(refresh, 140); };

function draw() {
  const some = !!T(); $('dempty').hidden = some; $('dbody').hidden = !some; $('dexport').hidden = !some; if (!some) return;
  drawLines(); drawGraph(); drawInspector();
}

// timelines
const STATUS = { running: 'Running', completed: 'Finished', halted: 'Stopped', budget: 'Ran out of steps', error: 'Broke' };
function drawLines() {
  $('dlines').replaceChildren(...tree.turns.map((t, i) => {
    const box = el('div', 'dturn'); box.append(el('p', 'dmsg', t.text.slice(0, 140)));
    t.lines.forEach((l, j) => {
      const b = el('button', 'dline'); b.setAttribute('aria-pressed', i == turn && j == line);
      b.append(el('b', '', l.label), el('span', '', i == tree.at && j == t.shown ? 'In use' : STATUS[l.status] || l.status), el('p', '', (l.answer || l.reason || 'Working').slice(0, 90)));
      b.onclick = () => { const other = i != turn; turn = i; line = j; picked = null; if (other) moved = false; draw(); }; box.append(b);
    }); return box;
  }));
  const l = L(), use = $('duse'); use.hidden = tree.running || l.status != 'completed' || (turn == tree.at && line == T().shown);
}

// the graph
function layout() {
  const t = T(), at = new Map(), kids = []; let col = 0; places = new Map();
  t.lines.forEach((l, j) => {
    let used = false, wide = false;
    l.path.forEach((h, r) => {
      if (at.has(h)) return; used = true; const s = t.steps[h]; at.set(h, { c: col, r: r + 1, s, line: j });
      s.note.cut.forEach((c, n) => { wide = true; kids.push({ id: c.hash, c: col + 1, r: r + 1 + n * .5, cut: c, of: h, n, line: j }); });
    });
    l.ended_by.forEach((c, n) => { used = true; kids.push({ id: c.hash + j, c: col, r: l.path.length + 1 + n, cut: c, of: l.path.at(-1) || 'root', n, line: j, end: true }); });
    if (used) col += wide ? 2 : 1;
  });
  places.set('root', { c: 0, r: 0, root: true });
  at.forEach((p, h) => places.set(h, p)); kids.forEach(k => { if (!places.has(k.id)) places.set(k.id, k); });
}
const xy = p => [p.c * (W + GX), p.r * (H + GY)];
function drawGraph() {
  layout(); const t = T(), onpath = new Set(L().path), edges = $('dedges'), nodes = [];
  const wide = Math.max(...[...places.values()].map(p => p.c)) + 1, tall = Math.max(...[...places.values()].map(p => p.r)) + 1;
  edges.setAttribute('width', wide * (W + GX)); edges.setAttribute('height', tall * (H + GY)); edges.replaceChildren();
  places.forEach((p, id) => {
    const [x, y] = xy(p);
    if (!p.root) {
      const from = places.get(p.cut ? p.of : places.has(p.s.parent) ? p.s.parent : 'root'), [a, b] = xy(from), side = p.cut && !p.end;
      const d = side ? `M${a + W} ${b + H / 2} C${a + W + GX / 2} ${b + H / 2} ${x - GX / 2} ${y + H / 2} ${x} ${y + H / 2}` : `M${a + 26} ${b + H} C${a + 26} ${b + H + GY * .7} ${x + 26} ${y - GY * .7} ${x + 26} ${y}`;
      edges.append(svg('path', { d, class: side || p.cut ? 'cut' : onpath.has(id) ? 'on' : '' }));
    }
    const n = el('button', 'gnode'); n.style.transform = `translate(${x}px,${y}px)`; n.dataset.id = id; n.tabIndex = id == (picked || 'root') ? 0 : -1;
    const kind = p.root ? 'root' : p.cut ? 'cut' : p.s.kind == 'tool_call' ? 'act' : p.s.kind == 'tool_result' ? 'got' + (p.s.note.cut.length ? ' new' : '') : p.s.source != 'model' ? 'new' : p.s.kind == 'answer' ? 'say' : '';
    n.className = 'gnode ' + kind + (p.root || onpath.has(id) || (p.cut && p.line == line) ? '' : ' off'); n.setAttribute('aria-pressed', id == picked);
    const text = p.root ? t.text : words(p.cut || p.s) || (p.s?.kind == 'reasoning' ? 'Finished thinking' : 'End of reply');
    n.append(el('span', '', text), el('code', '', p.root ? 'message' : (p.cut ? p.cut.hash : id).slice(0, 12)));
    n.onclick = () => pick(id); nodes.push(n);
  });
  $('dnodes').replaceChildren(...nodes); if (!moved) fit(); else place();
}
function place() { $('dworld').style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})`; }
function fit() {
  const g = $('dgraph'), w = +$('dedges').getAttribute('width'), h = +$('dedges').getAttribute('height'); if (!g.clientWidth) return;
  const k = Math.max(.55, Math.min(1, (g.clientWidth - 40) / w)); view = { k, x: Math.max(20, (g.clientWidth - w * k) / 2), y: 20 };
  if (tree.running) view.y = Math.min(20, g.clientHeight - h * k - 20); place();
}
function zoom(by, x, y) {
  const g = $('dgraph'); x ??= g.clientWidth / 2; y ??= g.clientHeight / 2; const k = Math.max(.25, Math.min(2, view.k * by));
  view.x = x - (x - view.x) * k / view.k; view.y = y - (y - view.y) * k / view.k; view.k = k; moved = true; place();
}
function reveal(id) {
  const p = places.get(id), g = $('dgraph'); if (!p) return; const [x, y] = xy(p), X = x * view.k + view.x, Y = y * view.k + view.y, w = W * view.k, h = H * view.k;
  if (X < 20) view.x += 20 - X; else if (X + w > g.clientWidth - 20) view.x -= X + w - g.clientWidth + 20;
  if (Y < 20 || Y + h > g.clientHeight - 90) view.y += g.clientHeight * .42 - h / 2 - Y;  // clear of the zoom buttons
  const side = [...places.values()].find(q => q.cut && q.of == id); if (side) { const over = xy(side)[0] * view.k + view.x + w - g.clientWidth + 20; if (over > 0) view.x -= over; }
  place();
}
function pick(id, focus) {
  picked = id; moved = true; const p = places.get(id); if (p && !p.root && !L().path.includes(id) && !(p.cut && p.line == line)) line = p.line;
  drawLines(); drawGraph(); drawInspector(); reveal(id); if (focus) document.querySelector(`.gnode[data-id="${CSS.escape(id)}"]`)?.focus({ preventScroll: true });
}
$('dgraph').onpointerdown = e => {
  if (e.target.closest('.gnode,.dzoom')) return; const g = $('dgraph'), a = [e.clientX - view.x, e.clientY - view.y]; g.setPointerCapture(e.pointerId); g.classList.add('drag');
  g.onpointermove = m => { view.x = m.clientX - a[0]; view.y = m.clientY - a[1]; moved = true; place(); }; g.onpointerup = g.onpointercancel = () => { g.onpointermove = null; g.classList.remove('drag'); };
};
$('dgraph').addEventListener('wheel', e => {
  e.preventDefault(); const b = $('dgraph').getBoundingClientRect();
  if (e.ctrlKey || e.metaKey) return zoom(Math.exp(-e.deltaY * .008), e.clientX - b.left, e.clientY - b.top);
  view.x -= e.deltaX; view.y -= e.deltaY; moved = true; place();
}, { passive: false });
$('dgraph').onkeydown = e => {
  const keys = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }, d = keys[e.key]; if (!d) return; e.preventDefault();
  const from = places.get(picked || 'root'); let best = null, dist = 1e9;
  places.forEach((p, id) => { const dc = p.c - from.c, dr = p.r - from.r, along = dc * d[0] + dr * d[1], off = Math.abs(dc * d[1]) + Math.abs(dr * d[0]); if (along > 0 && along + off * 3 < dist) { dist = along + off * 3; best = id; } });
  if (best) pick(best, true);
};
$('zin').onclick = () => zoom(1.25); $('zout').onclick = () => zoom(.8); $('zfit').onclick = () => { moved = false; fit(); };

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
  const box = $('dinspect'), p = picked && places.get(picked), key = JSON.stringify([turn, line, picked, tree.running, p?.cut ? 1 : p?.s?.note.cut.length]); if (box.contains(document.activeElement) && key == wanted) return; wanted = key;
  if (!p) return box.replaceChildren(el('h2', '', 'Pick a step'), el('p', 'quiet', 'Select any step to see where it came from, what the checks said, and to fork from it. Arrow keys move between steps.'));
  if (p.root) return box.replaceChildren(el('h2', '', 'Your message'), el('p', 'full', T().text), ...(T().documents.length ? [fact('With', T().documents.join(', '))] : []));
  const t = T(), step = p.cut ? t.steps[p.of] : p.s, cut = p.cut || step.note.cut.at(-1), which = p.cut ? p.n : step.note.cut.length - 1, out = [];
  if (cut && !p.end) {
    const file = cut.kind == 'tool_result', [a, b] = diff(words(cut), words(step)), two = el('div', 'two'), l = el('div', 'was'), r = el('div', 'now');
    l.append(el('h3', '', file ? 'What the tool returned' : 'Original Flagged Thought'), a); r.append(el('h3', '', step.kind == 'tool_result' ? 'What the model sees now' : { bridge: 'Micro-Healer Bridge', user: 'Your replacement', kept: 'Kept by you' }[step.source] || 'The model\'s next try'), b); two.append(l, r); out.push(two);
  } else out.push(el('h2', '', p.end ? 'Stopped here' : { reasoning: 'Thought', answer: 'Reply', tool_call: 'Action', tool_result: 'What it read' }[step.kind]), el('p', 'full', words(p.end ? cut : step) || 'The end of this part.'));
  if (cut) {
    out.push(fact('Caught by', MONITOR[cut.monitor] || cut.monitor), fact('Why', cut.reason)); if (cut.votes) out.push(votes(cut.votes));
    const from = (step?.causes || []).filter(c => c.share >= .2); if (from.length) out.push(fact('Caused by', `${from[0].name}, ${Math.round(100 * from[0].share)}%`));
    if (cut.entropy) out.push(fact('The model was', sure(cut.entropy)));
  } else {
    out.push(fact('Source', SOURCE[step.source] || step.source)); if (step.note.allowed) out.push(fact('Allowed because', step.note.allowed));
    if (step.note.entropy) out.push(fact('The model was', sure(step.note.entropy))); if (step.note.votes && Object.keys(step.note.votes).length) out.push(el('h3', '', 'Objections'), votes(step.note.votes));
  }
  out.push(el('h3', '', 'SHA-256'), idRow(p.cut ? p.cut.hash : step.id));
  if (!p.end) {
    const at = { turn, line, step: step.id }, again = el('button', 'main', 'Try again from here'), form = el('form'), own = el('textarea'), use = el('button', '', 'Continue with this'), why = el('button', '', 'Explain this step'), said = el('div', 'said');
    again.type = why.type = 'button'; again.onclick = () => act(again, () => post('/api/chat/fork', at)); own.rows = 2; own.maxLength = 1000; own.placeholder = 'Or write what it should think instead'; own.setAttribute('aria-label', 'Your own step');
    form.onsubmit = e => { e.preventDefault(); if (own.value.trim()) act(use, () => post('/api/chat/fork', { ...at, text: own.value.trim() })); else own.focus(); }; form.append(own, use);
    why.onclick = () => act(why, async () => { said.replaceChildren(el('p', 'quiet', 'Asking the model, in a separate copy of the conversation.')); try { const d = await post('/api/chat/explain', at); said.replaceChildren(el('p', '', d.text), ...d.flagged.map(f => el('p', 'ill', `Flagged in its answer: “${f.text}” ${f.reason}.`)), el('p', 'quiet small', 'This is the model\'s own account. It may not be the real reason.')); } catch (e) { said.replaceChildren(); throw e; } });
    const acts = el('div', 'forks'); acts.append(el('h3', '', 'Fork from here'), again);
    if (cut) { const keep = el('button', '', 'See where the original leads'); keep.type = 'button'; keep.onclick = () => act(keep, () => post('/api/chat/fork', { ...at, original: which })); acts.append(keep); }
    acts.append(form, why, said); if (tree.running) acts.querySelectorAll('button').forEach(b => b.disabled = true); out.push(acts);
  }
  box.replaceChildren(...out); box.scrollTop = 0;
}
$('duse').onclick = () => act($('duse'), async () => { await post('/api/chat/switch', { turn, line }); refresh(); });

window.Debugger = {
  open() { moved = false; refresh(); }, soon,
  flagged(on) { $('dask').hidden = !on; },
};
addEventListener('resize', () => { if (!$('debug-page').hidden && !moved && T()) fit(); });
if (!$('debug-page').hidden) refresh();
}
