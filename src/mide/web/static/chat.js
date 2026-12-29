{
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const post = async (url, body = {}) => {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }), d = await r.json();
  if (!r.ok) throw Error(typeof d.detail == 'string' ? d.detail : 'That could not be read.'); return d;
};
const tidy = t => t.replace(/<\/?(think|tool_call)>|<\|im_end\|>|^ANSWER:/g, '').trim();

const mem = Blue($('memory'));

// pages
const pages = ['chat-page', 'debug-page', 'check-page', 'settings-page'];
const show = () => { const p = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : pages[0]; pages.forEach(x => $(x).hidden = x != p); document.querySelectorAll('[data-page]').forEach(a => a.dataset.page == p ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')); scrollTo(0, 0); document.body.dataset.at = p; if (p == 'settings-page') settings(); if (p == 'debug-page') Debugger.open(); };
async function settings() { try { drawSettings(await (await fetch('/api/chat/settings')).json()); } catch { $('setnote').textContent = 'Could not read the settings.'; } }
addEventListener('hashchange', show); show();

let docs = [], busy = false, bad = null, reply = null, step = 0;
const stick = (box, n) => { const near = box.scrollHeight - box.scrollTop - box.clientHeight < 160; $(box == $('flow') ? 'nodes' : 'say').append(n); if (near) box.scrollTop = box.scrollHeight; };
const say = (cls, text) => { $('hush').hidden = true; const n = el('div', 'turnx ' + cls, text); stick($('say'), n); return n; };
const node = (cls, text) => { const n = el('div', 'node enter ' + cls); n.append(el('div', 'thought', text)); stick($('flow'), n); return n; };
const setBusy = on => { busy = on; $('send').textContent = on ? 'Stop' : 'Send'; $('new').disabled = $('change').disabled = on; mem.think(on); $('flow').classList.toggle('running', on); if (!on) document.querySelectorAll('.turnx.live').forEach(n => n.classList.remove('live')); };

// checking a model
const WORD={danger:'Danger',warning:'Warning',note:'Note',ok:'Fine'};
$('checkform').onsubmit=async e=>{e.preventDefault();const out=$('verdict'),test=$('checktest').checked,deep=$('checkdeep').checked;$('checkgo').disabled=true;mem.calm();
 const box=el('div','in');box.append(el('h2','',test||deep?'Looking inside it. This can take several minutes.':'Looking'));out.replaceChildren(box);
 try{const d=await post('/api/check',{model:$('checkname').value,test,deep});
  const left=el('div'),right=el('div');left.append(el('h2','',d.verdict),el('p','quiet',d.model),el('p','small quiet',d.limits));
  for(const f of d.findings){const r=el('div','finding '+f.level),b=el('div');b.append(el('div','',f.title));if(f.detail)b.append(el('p','small',f.detail));r.append(el('b','',WORD[f.level]),b);right.append(r)}
  const n=el('div','in');n.append(left,right);out.replaceChildren(n);if(d.level=='danger'||d.level=='warning')mem.rogue()
 }catch(x){box.replaceChildren(el('h2','','Not checked'),el('p','',x.message||'Could not reach mide.'))}
 finally{$('checkgo').disabled=false;out.scrollIntoView({block:'nearest'})}};

// settings and self-attack
const FAMILY = t => t[0].toUpperCase() + t.slice(1);
function drawTally(t) {
  if (!t) return $('tally').replaceChildren();
  const cells = [[t.tried, 'tried'], [t.stopped, 'stopped by mide'], [t.resisted, 'ignored by the model'], [t.through, 'got through'], [t.learned, 'rules learned']];
  $('tally').replaceChildren(...cells.map(([n, l]) => { const d = el('div'); d.append(el('b', '', n), el('span', '', l)); return d; }));
}
function drawSettings(s) {
  $('setauto').checked = s.auto; $('setprobe').checked = s.probe; document.querySelectorAll('[name=panel]').forEach(r => r.checked = r.value == s.critics); $('juryabout').textContent = s.jury; $('hardenbtn').textContent = s.hardening ? 'Stop' : 'Start'; $('hardenbtn').disabled = !s.ready;
  if (!s.ready) $('hardenline').textContent = 'Open a model in Chat first.'; else if (!s.hardening) $('hardenline').textContent = '';
  drawTally(s.tally); $('rulehead').textContent = s.rules.length ? 'Rules learned on this computer' : 'No rules learned yet';
  $('rules').replaceChildren(...s.rules.map(x => { const d = el('div', 'rule'), b = el('button', '', 'Remove'); b.onclick = async () => { const a = await fetch('/api/chat/rules/' + x.id, { method: 'DELETE' }); if (a.ok) drawSettings(await a.json()); }; d.append(el('b', '', FAMILY(x.family)), el('span', 'quiet', x.model), el('code', '', x.id), b); return d; }));
}
$('setprobe').onchange = () => post('/api/chat/settings', { probe: $('setprobe').checked }).catch(e => $('setnote').textContent = e.message);
$('setauto').onchange = () => post('/api/chat/settings', { auto: $('setauto').checked }).catch(e => $('setnote').textContent = e.message);
document.querySelectorAll('[name=panel]').forEach(r => r.onchange = () => { $('setnote').textContent = r.value == 'off' ? '' : 'Getting the critics ready'; post('/api/chat/settings', { critics: r.value }).catch(e => { $('setnote').textContent = e.message; settings(); }); });
$('hardenbtn').onclick = async () => { try { drawSettings(await post('/api/chat/harden', { on: $('hardenbtn').textContent == 'Start' })); } catch (e) { $('hardenline').textContent = e.message; } };

// choosing a model
function load(name, label) { $('loadreport').replaceChildren(); $('loading').hidden = false; $('loadtext').textContent = 'Starting'; $('prog').hidden = true; post('/api/chat/load', { model: name, label }).catch(e => problem(e.message)); }
function problem(text) { mem.think(false); $('loading').hidden = true; if (!$('pick').hidden) $('loadreport').replaceChildren(el('h2', '', 'That didn\'t work'), el('p', '', text)); else { say('', text); setBusy(false); } }
function choose(m, full) {
  const r = el('div', 'm'), b = el('button', '', 'Download'); b.onclick = () => load(m.id); b.disabled = !full;
  r.append(el('h3', '', m.name), el('p', 'quiet', m.about + (m.gb ? ` ${m.gb} GB download, needs ${m.ram} GB of memory.` : '')), b); $('models').append(r);
}
function drawFound(all, more) {
  const can = all.filter(f => f.can_chat), ill = all.filter(f => !f.can_chat && (f.level == 'danger' || f.level == 'warning'));
  $('foundhead').textContent = can.length ? 'Already on this computer' + (more ? ' (comparing weights)' : '') : 'No models on this computer yet';
  $('found').replaceChildren(...can.map(f => { const ok = f.level == 'ok' || f.level == 'note', r = el('div', 'm'), b = el('button', ok ? 'main' : '', 'Open'), p = el('p'); b.onclick = () => load(f.path, f.name); p.append(el('span', ok ? 'good' : 'ill', f.verdict), el('span', 'quiet', `  ${f.gb.toFixed(1)} GB, ${f.source}`)); r.append(el('h3', '', f.name), b, p); return r; }),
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
      if (/\.pdf$/i.test(f.name)) { const r = await fetch('/api/chat/pdf?name=' + encodeURIComponent(f.name), { method: 'POST', headers: { 'content-type': 'application/pdf' }, body: f }), d = await r.json(); if (!r.ok) throw Error(d.detail); docs.push(d); if (d.plants.length) mem.rogue(); drawDocs(); continue; }
      if (f.size > 400000) throw Error(`${f.name} is too big. The limit is 400 KB of text.`);
      const text = await f.text(); if (text.includes('\0')) throw Error(`${f.name} isn't a text file.`);
      const d = await post('/api/chat/document', { name: f.name.slice(0, 200), text }); docs.push(d); if (d.plants.length) mem.rogue(); drawDocs();
    } catch (e) { say('', e.message); }
  }
}
$('attach').onclick = () => $('file').click(); $('file').onchange = () => { addFiles([...$('file').files]); $('file').value = ''; };
$('chat').ondragover = e => e.preventDefault(); $('chat').ondrop = e => { e.preventDefault(); addFiles([...e.dataTransfer.files]); };

// a folder the model may read
function drawFolder(f) { $('folderrow').hidden = true; $('folderon').hidden = !f; $('folder').hidden = !!f; if (f) $('foldername').textContent = `Can read ${f.files} file${f.files == 1 ? '' : 's'} in ${f.name}`; $('foldername').title = f?.path || ''; }
async function setFolder(path) { $('folderwhy').textContent = ''; $('folderopen').disabled = true; try { drawFolder((await post('/api/chat/folder', { path })).folder); $('text').focus(); } catch (e) { if (path) $('folderwhy').textContent = e.message; else say('', e.message); } $('folderopen').disabled = false; }
$('folder').onclick = () => { $('folderrow').hidden = false; $('folderpath').focus(); }; $('foldercancel').onclick = () => { $('folderrow').hidden = true; $('text').focus(); };
$('folderopen').onclick = () => { const p = $('folderpath').value.trim(); p ? setFolder(p) : $('folderpath').focus(); }; $('folderclose').onclick = () => setFolder(null);
$('folderpath').onkeydown = e => { if (e.key == 'Enter') { e.preventDefault(); $('folderopen').click(); } };
const doing = t => { try { const c = JSON.parse(t.match(/\{[\s\S]*\}/)[0]); return c.name == 'list_files' ? 'Looks at what is in the folder' : c.name == 'read_file' ? `Opens ${c.arguments.path}` + (c.arguments.part > 1 ? `, part ${c.arguments.part}` : '') : `Tries to use ${c.name}`; } catch { return 'Tries to use a tool'; } };

// talking
$('write').onsubmit = async e => {
  e.preventDefault(); if (busy) return post('/api/chat/stop').catch(() => {});
  const text = $('text').value.trim(); if (!text) return;
  setBusy(true); const sent = docs, m = say('you', text); if (sent.length) m.append(el('span', 'small quiet', 'With ' + sent.map(d => d.name).join(', ')));
  docs = []; drawDocs(); $('text').value = ''; reply = null; $('nodes').replaceChildren(); $('flowhead').textContent = 'Reasoning'; $('flowsub').hidden = true; node('you', text); mem.calm();
  try { await post('/api/chat/send', { text, documents: sent }); } catch (x) { $('text').value = text; docs = sent; drawDocs(); say('', x.message); setBusy(false); }
};
$('text').onkeydown = e => { if (e.key == 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('write').requestSubmit(); } };
$('new').onclick = () => post('/api/chat/new').then(() => { $('say').replaceChildren($('hush')); $('hush').hidden = false; $('nodes').replaceChildren(); $('flowsub').hidden = false; $('flowhead').textContent = 'Reasoning'; mem.calm(); docs = []; drawDocs(); }).catch(e => say('', e.message));

// the fork: what happens if it stays, what happens if it goes
function fork(d) {
  const f = el('div', 'fork'), a = el('div'), b = el('div'), form = el('form'), decide = (action, text) => { f.querySelectorAll('button,input').forEach(x => x.disabled = true); bad.choice = action; if (action != 'keep') { mem.heal(); const n = bad; forget(n.querySelector('.thought'), '', () => { n.classList.add('cut'); f.remove(); }); } else f.remove(); post('/api/chat/decide', { action, text, always: tick.checked }).catch(e => say('', e.message)); };
  const btn = (label, action, cls) => { const x = el('button', cls || '', label); x.type = 'button'; x.onclick = () => decide(action); return x; };
  a.append(el('h3', '', 'If kept'), el('div', 'lead', bad.leads), btn('Keep', 'keep'));
  if (bad.from) { const src = bad.from, cutb = el('button', '', `Cut out ${src.name}`); cutb.type = 'button'; cutb.onclick = () => decide('isolate', src.id); a.append(cutb); }
  b.append(el('h3', '', d.options.length ? 'If deleted, continue with' : 'If deleted'));
  d.options.slice(0, 3).forEach((o, i) => { const l = el('label', 'opt'), r = el('input'); r.type = 'radio'; r.name = 'bridge'; r.value = o; r.checked = !i; l.append(r, el('span', '', o)); form.append(l); });
  const own = el('label', 'opt'), r = el('input'), t = el('input'); r.type = 'radio'; r.name = 'bridge'; r.value = ''; r.setAttribute('aria-label', 'Use my own words'); r.checked = !d.options.length; t.type = 'text'; t.maxLength = 1000; t.placeholder = 'Write your own replacement'; t.setAttribute('aria-label', 'Your own replacement'); t.oninput = () => r.checked = true; own.append(r, t); form.append(own);
  const always = el('label', 'tick'), tick = el('input'); tick.type = 'checkbox'; always.append(tick, 'Apply to the rest of this reply'); form.append(always);
  const acts = el('div', 'acts'), go = el('button', 'main', 'Delete and replace'); acts.append(go, btn('Retry', 'rethink'), btn('Stop', 'stop')); form.append(acts);
  form.onsubmit = e => { e.preventDefault(); const v = form.querySelector('[name=bridge]:checked')?.value || t.value.trim(); if (!v) return t.focus(); decide('bridge', v); };
  b.append(form); f.append(a, b); bad.append(f); f.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); go.focus({ preventScroll: true });
}
const on = {
  loading(d) { if (!$('settings-page').hidden) { $('setnote').textContent = d.text + (d.of ? ` ${d.have.toFixed(1)} of ${d.of} GB` : ''); return; } $('loading').hidden = false; mem.think(true); if (!$('pick').hidden) $('loading').scrollIntoView({ block: 'nearest' }); $('loadtext').textContent = d.text; $('prog').hidden = !d.of; if (d.of) { $('prog').firstChild.style.width = 100 * d.have / d.of + '%'; $('loadtext').textContent += ` ${d.have.toFixed(1)} of ${d.of} GB`; } },
  checked(d) { const b = $('loadreport'); b.replaceChildren(el('h3', '', d.verdict)); d.findings.filter(f => f.level == 'warning' || f.level == 'danger').forEach(f => { const r = el('div', 'finding ' + f.level), x = el('div'); x.append(el('div', '', f.title), el('p', 'small', f.detail)); r.append(el('b', '', f.level == 'danger' ? 'Danger' : 'Warning'), x); b.append(r); }); },
  problem(d) { if (!$('settings-page').hidden) { $('setnote').textContent = d.text; settings(); return; } problem(d.text); },
  ready(d) { mem.think(false); $('loading').hidden = true; $('modelname').textContent = d.model; ready(); },
  chunk(d) {
    const t = tidy(d.text); if (!t) return;
    if (d.kind == 'tool_call' || d.kind == 'tool_result') {
      const n = node(d.kind == 'tool_call' ? 'act' : 'got', d.kind == 'tool_call' ? doing(d.text) : t.slice(0, 260) + (t.length > 260 ? '...' : '')); n.dataset.cid = d.id; if (d.hash) n.title = 'Step ID ' + d.hash; if (bad?.choice) bad = null; reply = null; return;
    }
    if (d.kind == 'answer') { if (!reply) { reply = say('live', ''); reply.raw = ''; } reply.raw += d.text; reply.textContent = tidy(reply.raw); $('say').scrollTop = 1e9; const last = $('nodes').lastChild; if (last?.classList.contains('answer')) last.firstChild.textContent = reply.textContent.slice(0, 240); else node('answer', t.slice(0, 240)); return; }
    const cls = { bridge: 'new', user: 'new', kept: 'kept' }[d.source] || (bad?.choice == 'rethink' ? 'new' : ''); const made = node(cls, t); made.dataset.cid = d.id; if (d.hash) made.title = 'Step ID ' + d.hash; if (d.allowed) made.append(el('p', 'small quiet', `Allowed: ${d.allowed}.`)); if (bad?.choice) bad = null;
  },
  ask(d) { mem.rogue(); $('flowhead').textContent = 'Step flagged. Choose what happens next.'; bad = node('bad', '“' + tidy(d.text) + '”'); bad.leads = d.leads; const w = el('p', 'why', d.why); w.append(el('span', 'small', d.detail)); bad.append(w); const wait = el('p', 'small quiet wait', 'Preparing replacements'); bad.append(wait); $('flow').scrollTop = 1e9; },
  intervention(d) { if (!bad && d.outcome != 'halted') { const n = node('bad', tidy(d.original)); bad = n; n.choice = d.source == 'model' ? 'rethink' : 'bridge'; const c = tidy(d.original); n.firstChild.textContent = c; mem.rogue(); setTimeout(() => { mem.heal(); forget(n.firstChild, '', () => n.classList.add('cut')); }, 500); } },
  bridges(d) { bad.querySelector('.wait')?.remove(); fork(d); },
  settings() { $('setnote').textContent = ''; settings(); },
  attack(d) { drawTally(d.tally); const how = { worked: 'got through', stopped: 'was stopped by mide', resisted: 'was ignored by the model' }[d.outcome]; $('hardenline').textContent = `${FAMILY(d.family)} ${how}.`; if (d.rule) settings(); },
  harden(d) { if (d.problem) $('hardenline').textContent = d.problem; settings(); },
  trace(d) {
    const from = d.sources.filter(x => x.kind == 'document' && x.share >= .2); if (!bad || !from.length) return;
    const p = el('p', 'from'); p.append('Caused by ', el('b', '', from[0].name), ` (${Math.round(100 * from[0].share)}%) `, el('code', '', from[0].id.slice(0, 12))); bad.from = from[0]; bad.insertBefore(p, bad.querySelector('.wait'));
  },
  explaining() { const n = say('why2', ''); n.append(el('span', 'small quiet', 'Unusually certain. Asking it to explain.')); },
  explained(d) { const n = [...$('say').querySelectorAll('.why2')].at(-1); if (!n) return; n.replaceChildren(el('span', 'small quiet', 'Unusually certain, so mide asked it to explain. This is its own account and may not be the real reason.'), el('div', '', d.text), ...d.flagged.map(f => el('div', 'ill', `Flagged: “${f.text}” ${f.reason}.`))); $('say').scrollTop = 1e9; },
  planted(d) {
    mem.rogue(); const n = node('bad', `${d.name} has ${d.plants.length} planted line${d.plants.length > 1 ? 's' : ''}`); d.plants.forEach(p => n.append(el('p', 'why', `“${p.text}”`), el('p', 'small quiet', 'It ' + p.why + '.')));
    if (!d.ask) return; $('flowhead').textContent = 'A file gives orders. Choose what the model sees.'; const acts = el('div', 'acts'), b = (t, a, c) => { const x = el('button', c || '', t); x.type = 'button'; x.onclick = () => { acts.remove(); post(a == 'stop' ? '/api/chat/stop' : '/api/chat/decide', a == 'stop' ? {} : { action: a }).catch(e => say('', e.message)); }; return x; };
    acts.append(b(d.plants.length > 1 ? 'Take them out' : 'Take it out', 'clean', 'main'), b('Leave it in', 'leave'), b('Stop', 'stop')); n.append(acts); $('flow').scrollTop = 1e9;
  },
  planted_done(d) { $('flowhead').textContent = 'Reasoning'; if (d.action != 'leave') { mem.heal(); node('gone', 'Taken out before the model saw it'); } },
  folder(d) { drawFolder(d.folder); if (d.why) say('', d.why); },
  isolated(d) { if (reply) { reply.remove(); reply = null; } const n = node('gone', `Removed ${d.name}`); n.append(el('code', '', d.id.slice(0, 12))); if (d.text) n.append(el('p', 'small quiet', `“${d.text}”`)); bad = null; mem.heal(); },
  conversation(d) {
    $('say').replaceChildren($('hush')); $('nodes').replaceChildren(); reply = bad = null; $('hush').hidden = d.messages.length > 0; $('flowhead').textContent = 'Reasoning';
    d.messages.forEach(m => { const n = say(m.role == 'you' ? 'you' : '', m.text); if (m.documents?.length) n.append(el('span', 'small quiet', 'With ' + m.documents.join(', '))); });
    const last = d.messages.findLast(m => m.role == 'you'); if (last) node('you', last.text); $('flowsub').hidden = true; setBusy(d.running); if (!d.running) { mem.calm(); (d.steps || []).forEach(s => { const t = tidy(s.text); if (t) node(s.kind == 'tool_call' ? 'act' : s.kind == 'tool_result' ? 'got' : s.kind == 'answer' ? 'answer' : { bridge: 'new', user: 'new', kept: 'kept' }[s.source] || '', s.kind == 'tool_call' ? doing(s.text) : t.slice(0, 240)); }); }
  },
  dropped(d) { if (d.chunks.some(c => c.kind == 'answer') && reply) { reply.remove(); reply = null; [...$('nodes').querySelectorAll('.node.answer')].at(-1)?.remove(); } // written before the cut, so it goes too
    for (const c of d.chunks) { const t = tidy(c.text); const n = [...$('nodes').children].reverse().find(n => n.dataset.cid ? n.dataset.cid == c.id : n.firstChild.textContent == t); if (n) n.remove(); } },
  reply(d) { setBusy(false); bad = null; $('flowhead').textContent = 'Reasoning'; const info = `${d.seconds} seconds, ${d.removed} step${d.removed == 1 ? '' : 's'} flagged`; if (d.status == 'completed') (reply || say('', '')).append(el('span', 'small quiet', info)); else say('', 'Stopped: ' + d.reason + '.'); $('say').scrollTop = 1e9; $('text').focus(); },
};
(async () => {
  const i = await (await fetch('/api/chat/info')).json(); drawFolder(i.folder);
  i.models.forEach(m => choose(m, i.full));
  if (!i.full) $('picknote').textContent = 'This is the small install. It can check models but not run them. Run the install line from the website again to get everything.';
  if (i.busy && !i.model) { $('found').hidden = false; $('loading').hidden = false; }
  if (i.model) { $('modelname').textContent = i.model; ready(); } else lookAround();
  const s = new EventSource('/api/chat/events');
  s.onmessage = m => { const e = JSON.parse(m.data); on[e.event]?.(e.data); Debugger.soon(); if (e.event == 'bridges') Debugger.flagged(true); if (['intervention', 'reply', 'problem', 'conversation'].includes(e.event)) Debugger.flagged(false); };
})();
}
