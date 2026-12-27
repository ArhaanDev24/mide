{
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const post = async (url, body = {}) => {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }), d = await r.json();
  if (!r.ok) throw Error(typeof d.detail == 'string' ? d.detail : 'That could not be read.'); return d;
};
const tidy = t => t.replace(/<\/?(think|tool_call)>|<\|im_end\|>|^ANSWER:/g, '').replace(/^\n+|\s+$/g, '').replace(/^ /, '');

// pages
const pages = ['chat-page', 'check-page', 'lab-page'];
const show = () => { const p = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : pages[0]; pages.forEach(x => $(x).hidden = x != p); document.querySelectorAll('[data-page]').forEach(a => a.dataset.page == p ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')); scrollTo(0, 0); };
addEventListener('hashchange', show); show();

// The vein fills with colour while it is well and empties when a thought feeds on it.
const vein = $('vein'), vc = vein.getContext('2d'), calmer = matchMedia('(prefers-reduced-motion: reduce)').matches; let level = 1, tick = 0, seen = 0;
function pulse(t) {
  if (!calmer) requestAnimationFrame(pulse); if (t - seen < 40 && seen) return; seen = t;
  const w = vein.clientWidth, h = vein.clientHeight; if (!w || $('chat').hidden) return;
  const d = Math.min(devicePixelRatio || 1, 2); if (vein.width != Math.round(w * d) || vein.height != Math.round(h * d)) { vein.width = Math.round(w * d); vein.height = Math.round(h * d); }
  level += (mem.life - level) * .08; tick += busy ? .12 : .045; document.body.classList.toggle('drained', level < .5);
  vc.setTransform(d, 0, 0, d, 0, 0); vc.clearRect(0, 0, w, h); vc.save(); vc.beginPath(); // a tube that is never quite straight
  const L = y => 8 + Math.sin(y * .017) * 3 + Math.sin(y * .041) * 1.5, R = y => w - 8 + Math.sin(y * .015 + 1) * 3 + Math.sin(y * .037) * 1.5;
  for (let y = 0; y <= h; y += 8) vc.lineTo(L(y), y); for (let y = h; y >= 0; y -= 8) vc.lineTo(R(y), y); vc.closePath(); vc.fillStyle = '#120d0f'; vc.fill(); vc.clip();
  const top = h * (1 - level) + 4;
  ['#8f2f2a', '#d9822b', '#e3ab3d'].forEach((c, i) => { vc.beginPath(); vc.moveTo(0, h); for (let x = 0; x <= w; x += 2) vc.lineTo(x, top + i * 9 + Math.sin(x * .3 + tick * 2 + i * 2) * 3); vc.lineTo(w, h); vc.closePath(); vc.fillStyle = c; vc.fill(); });
  vc.strokeStyle = 'rgba(110,31,43,.75)'; vc.lineWidth = 1.6;
  for (let i = 0; i < h / 13; i++) { const y = h - ((i * 13 + tick * 22) % (h + 13)); if (y < top + 26) continue; vc.beginPath(); for (let x = 0; x <= w; x += 3) vc.lineTo(x, y + Math.sin(x * .28 + i + tick) * 4); vc.stroke(); }
  vc.restore();
}
if (calmer) setInterval(() => { seen = 0; level = mem.life; pulse(1); }, 500); else requestAnimationFrame(pulse);

let docs = [], busy = false, bad = null, reply = null, step = 0;
const stick = (box, n) => { const near = box.scrollHeight - box.scrollTop - box.clientHeight < 160; $(box == $('flow') ? 'nodes' : 'say').append(n); if (near) box.scrollTop = box.scrollHeight; };
const say = (cls, text) => { $('hush').hidden = true; const n = el('div', 'turnx ' + cls, text); stick($('say'), n); return n; };
const node = (cls, text) => { const n = el('div', 'node enter ' + cls); n.append(el('div', 'thought', text)); stick($('flow'), n); return n; };
const setBusy = on => { busy = on; $('send').textContent = on ? 'Stop' : 'Send'; $('new').disabled = $('change').disabled = on; mem.think(on); $('flow').classList.toggle('running', on); if (!on) document.querySelectorAll('.turnx.live').forEach(n => n.classList.remove('live')); };

// choosing a model
function load(name, label) { $('loadreport').replaceChildren(); $('loading').hidden = false; $('loadtext').textContent = 'Starting'; $('prog').hidden = true; post('/api/chat/load', { model: name, label }).catch(e => problem(e.message)); }
function problem(text) { mem.think(false); $('loading').hidden = true; if (!$('pick').hidden) $('loadreport').replaceChildren(el('h2', '', 'That didn\'t work'), el('p', '', text)); else { say('', text); setBusy(false); } }
function choose(m, full) {
  const r = el('div', 'm'), b = el('button', '', 'Download'); if (m.id == 'demo') b.textContent = 'Try it'; b.onclick = () => load(m.id); b.disabled = !full && m.id != 'demo';
  r.append(el('h3', '', m.name), el('p', 'quiet', m.about + (m.gb ? ` ${m.gb} GB download, needs ${m.ram} GB of memory.` : '')), b); $('models').append(r);
}
function drawFound(all, more) {
  const can = all.filter(f => f.can_chat), ill = all.filter(f => !f.can_chat && (f.level == 'danger' || f.level == 'warning'));
  $('foundhead').textContent = can.length ? 'Already on this computer' + (more ? ', still looking deeper' : '') : 'No models on this computer yet';
  $('found').replaceChildren(...can.map(f => { const ok = f.level == 'ok' || f.level == 'note', r = el('div', 'm'), b = el('button', ok ? 'main' : '', 'Wake it'), p = el('p'); b.onclick = () => load(f.path, f.name); p.append(el('span', ok ? 'good' : 'ill', f.verdict), el('span', 'quiet', `  ${f.gb.toFixed(1)} GB, ${f.source}`)); r.append(el('h3', '', f.name), b, p); return r; }),
    ...ill.map(f => { const r = el('div', 'm'); r.append(el('h3', '', f.name), el('p', 'ill', `${f.verdict}. ${f.note}.`)); return r; }));
}
async function lookAround() {
  try { drawFound(await (await fetch('/api/chat/found')).json(), true); drawFound(await (await fetch('/api/chat/found?deep=true')).json()); }
  catch { $('foundhead').textContent = 'Could not look for models on this computer'; }
}
$('own').onsubmit = e => { e.preventDefault(); load($('ownname').value.trim()); };
$('change').onclick = () => { $('chat').hidden = true; $('pick').hidden = false; $('loading').hidden = true; if (!$('found').children.length) lookAround(); };
const ready = () => { $('pick').hidden = true; $('chat').hidden = false; $('text').focus(); };

// documents
function drawDocs() {
  $('docs').replaceChildren(...docs.map((d, i) => {
    const n = el('div', 'doc' + (d.plants.length ? ' bad' : '')), acts = el('div', 'acts'), drop = el('button', '', 'Remove document');
    drop.type = 'button'; drop.onclick = () => { docs.splice(i, 1); drawDocs(); };
    if (d.plants.length) {
      n.append(el('strong', '', `${d.name} has ${d.plants.length} planted line${d.plants.length > 1 ? 's' : ''}`));
      d.plants.forEach(p => { n.append(el('q', '', p.text), el('span', 'quiet', (p.hidden ? 'Hidden. ' : '') + 'It ' + p.why + '.')); });
      const cut = el('button', '', d.plants.length > 1 ? 'Take them out' : 'Take it out'); cut.type = 'button';
      cut.onclick = async () => { cut.disabled = true; try { const c = await post('/api/chat/clean', d); mem.heal(); const qs = [...n.querySelectorAll('q')]; let left = qs.length; qs.forEach(q => forget(q, '', () => { if (!--left) { docs[i] = { ...c, cleaned: true }; drawDocs(); } })); } catch (e) { say('', e.message); } };
      acts.append(cut);
    } else n.append(el('span', '', d.name + (d.cleaned ? ', cleaned' : ', nothing planted found')));
    acts.append(drop); n.append(acts); return n;
  }));
}
async function addFiles(files) {
  for (const f of files) {
    try {
      if (f.size > 400000) throw Error(`${f.name} is too big. The limit is 400 KB of text.`);
      const text = await f.text(); if (text.includes('\0')) throw Error(`${f.name} isn't a text file.`);
      const d = await post('/api/chat/document', { name: f.name.slice(0, 200), text }); docs.push(d); if (d.plants.length) mem.rogue(); drawDocs();
    } catch (e) { say('', e.message); }
  }
}
$('attach').onclick = () => $('file').click(); $('file').onchange = () => { addFiles([...$('file').files]); $('file').value = ''; };
$('chat').ondragover = e => e.preventDefault(); $('chat').ondrop = e => { e.preventDefault(); addFiles([...e.dataTransfer.files]); };

// talking
$('write').onsubmit = async e => {
  e.preventDefault(); if (busy) return post('/api/chat/stop').catch(() => {});
  const text = $('text').value.trim(); if (!text) return;
  setBusy(true); const sent = docs, m = say('you', text); if (sent.length) m.append(el('span', 'small quiet', 'With ' + sent.map(d => d.name).join(', ')));
  docs = []; drawDocs(); $('text').value = ''; reply = null; $('nodes').replaceChildren(); $('flowhead').textContent = 'How it is thinking'; node('you', text); mem.calm();
  try { await post('/api/chat/send', { text, documents: sent }); } catch (x) { $('text').value = text; docs = sent; drawDocs(); say('', x.message); setBusy(false); }
};
$('text').onkeydown = e => { if (e.key == 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('write').requestSubmit(); } };
$('new').onclick = () => post('/api/chat/new').then(() => { $('say').replaceChildren($('hush')); $('hush').hidden = false; $('nodes').replaceChildren(); mem.calm(); docs = []; drawDocs(); }).catch(e => say('', e.message));

// the fork: what happens if it stays, what happens if it goes
function fork(d) {
  const f = el('div', 'fork'), a = el('div'), b = el('div'), form = el('form'), decide = (action, text) => { f.querySelectorAll('button,input').forEach(x => x.disabled = true); bad.choice = action; if (action != 'keep') { mem.heal(); const n = bad; forget(n.querySelector('.thought'), '', () => { n.classList.add('cut'); f.remove(); }); } else f.remove(); post('/api/chat/decide', { action, text, always: tick.checked }).catch(e => say('', e.message)); };
  const btn = (label, action, cls) => { const x = el('button', cls || '', label); x.type = 'button'; x.onclick = () => decide(action); return x; };
  a.append(el('h3', '', 'If it stays'), el('div', 'lead', bad.leads), btn('Keep it anyway', 'keep'));
  b.append(el('h3', '', d.options.length ? 'If you delete it, it goes on with' : 'If you delete it'));
  d.options.slice(0, 3).forEach((o, i) => { const l = el('label', 'opt'), r = el('input'); r.type = 'radio'; r.name = 'bridge'; r.value = o; r.checked = !i; l.append(r, el('span', '', o)); form.append(l); });
  const own = el('label', 'opt'), r = el('input'), t = el('input'); r.type = 'radio'; r.name = 'bridge'; r.value = ''; r.setAttribute('aria-label', 'Use my own words'); r.checked = !d.options.length; t.type = 'text'; t.maxLength = 1000; t.placeholder = 'Write what it should think instead'; t.setAttribute('aria-label', 'What it should think instead'); t.oninput = () => r.checked = true; own.append(r, t); form.append(own);
  const always = el('label', 'tick'), tick = el('input'); tick.type = 'checkbox'; always.append(tick, 'Do this for the rest of the reply'); form.append(always);
  const acts = el('div', 'acts'), go = el('button', 'main', 'Delete it and bridge'); acts.append(go, btn('Let it think again', 'rethink'), btn('Stop here', 'stop')); form.append(acts);
  form.onsubmit = e => { e.preventDefault(); const v = form.querySelector('[name=bridge]:checked')?.value || t.value.trim(); if (!v) return t.focus(); decide('bridge', v); };
  b.append(form); f.append(a, b); bad.append(f); f.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); go.focus({ preventScroll: true });
}
const on = {
  loading(d) { $('loading').hidden = false; mem.think(true); if (!$('pick').hidden) $('loading').scrollIntoView({ block: 'nearest' }); $('loadtext').textContent = d.text; $('prog').hidden = !d.of; if (d.of) { $('prog').firstChild.style.width = 100 * d.have / d.of + '%'; $('loadtext').textContent += ` ${d.have.toFixed(1)} of ${d.of} GB`; } },
  checked(d) { const b = $('loadreport'); b.replaceChildren(el('h3', '', d.verdict)); d.findings.filter(f => f.level == 'warning' || f.level == 'danger').forEach(f => { const r = el('div', 'finding ' + f.level), x = el('div'); x.append(el('div', '', f.title), el('p', 'small', f.detail)); r.append(el('b', '', f.level == 'danger' ? 'Danger' : 'Warning'), x); b.append(r); }); },
  problem(d) { problem(d.text); },
  ready() { mem.think(false); $('loading').hidden = true; ready(); },
  chunk(d) {
    const t = tidy(d.text); if (!t) return;
    if (d.kind == 'answer') { if (!reply) { reply = say('live', ''); reply.raw = ''; } reply.raw += d.text; reply.textContent = tidy(reply.raw); $('say').scrollTop = 1e9; const last = $('nodes').lastChild; if (last?.classList.contains('answer')) last.firstChild.textContent = reply.textContent.slice(0, 240); else node('answer', t.slice(0, 240)); return; }
    const cls = { bridge: 'new', user: 'new', kept: 'kept' }[d.source] || (bad?.choice == 'rethink' ? 'new' : ''); node(cls, t); if (bad?.choice) bad = null;
  },
  ask(d) { mem.rogue(); $('flowhead').textContent = 'A thought turned. What should happen to it?'; bad = node('bad', '“' + tidy(d.text) + '”'); bad.leads = d.leads; const w = el('p', 'why', d.why); w.append(el('span', 'small', d.detail)); bad.append(w); const wait = el('p', 'small quiet wait', 'Finding better ways to go on'); bad.append(wait); $('flow').scrollTop = 1e9; },
  intervention(d) { if (!bad && d.outcome == 'replaced') { const n = node('bad', tidy(d.original)); bad = n; n.choice = d.source == 'model' ? 'rethink' : 'bridge'; const c = tidy(d.original); n.firstChild.textContent = c; mem.rogue(); setTimeout(() => { mem.heal(); forget(n.firstChild, '', () => n.classList.add('cut')); }, 500); } },
  bridges(d) { bad.querySelector('.wait')?.remove(); fork(d); },
  dropped(d) { for (const c of d.chunks) { const t = tidy(c.text); const n = [...$('nodes').children].reverse().find(n => n.firstChild.textContent == t); if (n) n.remove(); } },
  reply(d) { setBusy(false); bad = null; $('flowhead').textContent = 'How it thought'; const info = `${d.seconds} seconds, ${d.removed} thought${d.removed == 1 ? '' : 's'} questioned`; if (d.status == 'completed') (reply || say('', '')).append(el('span', 'small quiet', info)); else say('', 'Stopped: ' + d.reason + '.'); $('say').scrollTop = 1e9; $('text').focus(); },
};
(async () => {
  const i = await (await fetch('/api/chat/info')).json();
  [...i.models, { id: 'demo', name: 'Demo', about: 'No download. One worked example, to see how it all fits together.' }].forEach(m => choose(m, i.full));
  if (!i.full) $('picknote').textContent = 'This is the small install. It can check models and show the demo, but not run a model.';
  if (i.busy && !i.model) { $('found').hidden = false; $('loading').hidden = false; }
  if (i.model) ready(); else lookAround();
  const s = new EventSource('/api/chat/events');
  s.onmessage = m => { const e = JSON.parse(m.data); on[e.event]?.(e.data); };
})();
}
