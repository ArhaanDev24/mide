// The chat. One thing on the screen at a time: a question, a thought, or a decision.
{
const $ = id => document.getElementById(id), all = q => [...document.querySelectorAll(q)];
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const button = (label, act, cls) => { const b = el('button', cls || '', label); b.type = 'button'; b.onclick = act; return b; };
const post = async (url, body = {}) => {
  const raw = body instanceof Blob; let r, d;
  try { r = await fetch(url, { method: 'POST', headers: { 'content-type': raw ? 'application/pdf' : 'application/json' }, body: raw ? body : JSON.stringify(body) }); d = await r.json(); } catch { throw Error(r ? 'mide gave an answer this page can\'t read. Reload the page.' : 'mide is not answering. Is its window still open?'); }
  if (!r.ok) throw Error(typeof d.detail == 'string' ? d.detail : 'That could not be read.'); return d;
};
const tidy = t => t.replace(/<\/?(think|tool_call)>|<\|(im_end|eot_id|end)\|>|^ANSWER:/g, '').trim(), wait = ms => new Promise(r => setTimeout(r, ms));
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const kept = { get(k) { try { return localStorage.getItem('mide.' + k); } catch { return null; } }, set(k, v) { try { localStorage.setItem('mide.' + k, v); } catch {} } };

// the pattern from the website, faint, and slow enough to forget
const ground = Pattern($('ground'), { fps: 14, careful: kept.get('motion') != 'always' }); ground.night(1);

// a contour line that moves while something is going on
function Wave(size = 26) {
  const NS = 'http://www.w3.org/2000/svg', v = document.createElementNS(NS, 'svg'), l = document.createElementNS(NS, 'path'); v.setAttribute('viewBox', '0 0 60 24'); v.setAttribute('class', 'wave'); v.setAttribute('aria-hidden', 'true'); v.style.height = size + 'px'; v.append(l);
  const draw = t => { let d = ''; for (let x = 0; x <= 60; x += 3) d += (x ? 'L' : 'M') + x + ' ' + (12 + Math.sin(x * .16 - t * .0042) * 5.2 * Math.sin(x / 60 * Math.PI) + Math.sin(x * .07 + t * .0019) * 3 * Math.sin(x / 60 * Math.PI)).toFixed(1); l.setAttribute('d', d); };
  // slower on a computer without a graphics chip, where every frame would take time from the model
  let seen = false; const every = ground.flat ? 160 : 45, run = () => { if (v.isConnected) seen = true; else if (seen) return; if (!document.hidden && v.getClientRects().length) requestAnimationFrame(draw); setTimeout(run, every); }; draw(700); if (!still) run(); return v;
}

// pages
const pages = ['chat-page', 'debug-page', 'check-page', 'settings-page'];
const show = () => {
  const p = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : pages[0]; pages.forEach(x => $(x).hidden = x != p); document.body.dataset.at = p; scrollTo(0, 0);
  all('[data-page]').forEach(a => a.dataset.page == p ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')); if (p == 'settings-page') settings(); if (p == 'debug-page') Debugger.open();
};
async function settings() { try { drawSettings(await (await fetch('/api/chat/settings')).json()); } catch { $('setnote').textContent = 'mide is not answering.'; } }
addEventListener('hashchange', show);

let opened = false, docs = [], folder = null, busy = false, reply = null, bad = null, replaying = true;
const say = (cls, ...nodes) => { $('hush').hidden = true; const box = $('say'), n = el('div', 'turn ' + cls); n.append(...nodes); const now = $('now'); now ? now.before(n) : box.append(n); box.scrollTop = 1e9; return n; };
const node = (cls, text) => { const box = $('flow'), near = box.scrollHeight - box.scrollTop - box.clientHeight < 160, n = el('div', 'node ' + cls); n.append(el('span', '', text)); $('nodes').append(n); if (near) box.scrollTop = box.scrollHeight; return n; };
const setBusy = on => { busy = on; document.body.classList.toggle('talking', on || !!$('say').querySelector('.turn')); document.body.classList.toggle('busy', on); $('send').setAttribute('aria-label', on ? 'Stop' : 'Send'); $('new').disabled = $('change').disabled = on; if (on) muse(''); else $('now')?.remove(); };

// answers: bold, lists, headings and code, built as nodes so that nothing in them can run
function format(text) {
  const out = []; let list = null; const inline = (e, t) => { t.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(x => e.append(x.startsWith('**') && x.length > 4 ? el('b', '', x.slice(2, -2)) : x.startsWith('`') && x.length > 2 ? el('code', '', x.slice(1, -1)) : x)); return e; };
  text.split(/(```[\s\S]*?(?:```|$))/).forEach(part => {
    if (part.startsWith('```')) { list = null; return out.push(el('pre', '', part.replace(/^```\w*\n?/, '').replace(/```$/, '').trimEnd())); }
    part.split('\n').forEach(l => {
      const t = l.trim(), li = t.match(/^(?:[-*•]|(\d+)[.)])\s+(.*)/); if (!t) { list = null; return; }
      if (li) { const tag = li[1] ? 'ol' : 'ul'; if (list?.tagName.toLowerCase() != tag) { list = el(tag); if (li[1]) list.start = +li[1]; out.push(list); } list.append(inline(el('li'), li[2])); return; }
      if (list && /^\s{2,}/.test(l)) { list.lastChild.append(el('br')); inline(list.lastChild, t); return; }
      list = null; const h = t.match(/^#{1,6}\s+(.*)/); out.push(inline(el(h ? 'h3' : 'p'), h ? h[1] : t));
    });
  }); return out;
}

// the thought it is having right now, one at a time
let last = 0, queued = null;
function muse(text) {
  if (!busy) return; let box = $('now');
  if (!box) { box = el('div'); box.id = 'now'; box.append(Wave(), el('p'), button('Show every thought', () => flow(true))); box.querySelector('button').hidden = !$('flow').hidden; $('say').append(box); }
  if (!text) { const p = box.querySelector('p:not(.out)'); if (!p.textContent) p.textContent = 'Thinking'; return; }
  const put = t => { last = Date.now(); const old = box.querySelector('p:not(.out)'), p = el('p', '', t.length > 170 ? t.slice(0, 168) + '…' : t); old.classList.add('out'); setTimeout(() => old.remove(), 520); old.before(p); $('say').scrollTop = 1e9; };
  if (replaying || Date.now() - last > 900) { queued = null; return put(text); }
  if (!queued) setTimeout(() => { if (queued && $('now') == box) put(queued); queued = null; }, 900 - (Date.now() - last)); queued = text;
}
function flow(on) { $('flow').hidden = !on; kept.set('flow', on ? '1' : ''); const b = $('now')?.querySelector('button'); if (b) b.hidden = on; $('flow').scrollTop = 1e9; }
$('flowclose').onclick = () => flow(false); if (kept.get('flow')) flow(true);

// one decision, large
const crumbs = t => t.split(/(\s+)/).map(w => { if (!w.trim()) return w; const i = el('i', 'w', w); i.style.setProperty('--x', (Math.random() * 2 - 1).toFixed(2)); i.style.setProperty('--y', Math.random().toFixed(2)); i.style.setProperty('--d', Math.random().toFixed(2)); return i; });
let halts = 0;
function halt(head, said, acts, why) {
  const s = $('stop'); halts++; delete s.dataset.leaving; s.classList.remove('gone'); $('stophead').textContent = head; $('stopwhy').textContent = why || ''; $('stopsaid').replaceChildren(...said.map(t => { const p = el('p'); p.append(...crumbs(t.length > 420 ? t.slice(0, 418) + '…' : t)); return p; })); $('stopacts').replaceChildren(...acts); $('stopmore').hidden = true; $('stopmore').replaceChildren();
  s.hidden = false; document.body.classList.add('stopped'); acts[0].focus({ preventScroll: true });
}
async function resume(cut) {
  const s = $('stop'); if (s.hidden || s.dataset.leaving) return; s.dataset.leaving = '1'; s.querySelectorAll('button,input').forEach(b => b.disabled = true);
  if (cut) { s.classList.add('gone'); const mine = halts; if (!still && !replaying) await wait(950); if (halts != mine) return; } // another thought was stopped meanwhile
  s.hidden = true; delete s.dataset.leaving; document.body.classList.remove('stopped'); if (busy) muse(''); $('text').focus({ preventScroll: true });
}
const decide = (action, text, always) => { if (bad) bad.choice = action; resume(action != 'keep'); post(action == 'stop' ? '/api/chat/stop' : '/api/chat/decide', action == 'stop' ? {} : { action, text, always: !!always }).catch(e => say('note', e.message)); };

// choosing a model
const pretty = n => n.split('/').at(-1).replace(/\.gguf$/i, '').replace(/[-_ ]?(instruct|chat|it|gguf|(?:i?q\d\w*(?:[-_][a-z0-9]+)*)|bf16|fp16)(?=$|[-_ ])/gi, '').replace(/[-_]+/g, ' ').trim() || n;
const feel = gb => gb < 2.2 ? 'Fast, simple answers' : gb < 6.5 ? 'Better answers, slower' : 'Best answers, slowest';
const plain = f => f.level == 'ok' || f.level == 'note' ? 'No red flags' : f.verdict;
function row(title, note, act, i, cls) { const b = button('', act, 'm ' + (cls || '')); b.style.setProperty('--i', i); b.append(el('b', '', title), el('span', '', note)); if (/best/.test(cls)) b.append(el('em', '', 'Start')); return b; }
function load(name, label) { opened = false; $('pick').hidden = true; $('loading').hidden = false; $('loadtext').textContent = 'Opening'; $('prog').hidden = true; $('picknote').textContent = ''; post('/api/chat/load', { model: name, label }).catch(e => problem(e.message)); }
function choosing() { $('chat').hidden = true; $('loading').hidden = true; $('pick').hidden = false; $('back').hidden = !opened; if (!$('found').children.length) lookAround(); }
function problem(text) { setBusy(false); if (!$('chat').hidden) return say('note', text); fetch('/api/chat/info').then(r => r.json()).then(i => { opened = !!i.model; $('back').hidden = !opened; }).catch(() => {}); choosing(); $('picknote').textContent = text; }
function drawFound(list) {
  const can = list.filter(f => f.can_chat).sort((a, b) => (a.level == 'danger' || a.level == 'warning') - (b.level == 'danger' || b.level == 'warning')); $('pickhead').textContent = can.length ? 'Choose a model.' : 'Get your first model.'; if (!can.length) $('more').open = true;
  const good = can.filter(f => plain(f) == 'No red flags'), best = good.filter(f => f.gb <= 3).sort((a, b) => b.gb - a.gb)[0] || [...good].sort((a, b) => a.gb - b.gb)[0]; if (best) can.sort((a, b) => (b == best) - (a == best));
  const names = can.map(f => pretty(f.name)), fresh = !$('found').children.length;
  $('found').replaceChildren(...can.map((f, i) => { const safe = plain(f) == 'No red flags', r = row(names.indexOf(names[i]) != names.lastIndexOf(names[i]) ? f.name : names[i], safe ? feel(f.gb) : plain(f), () => load(f.path, f.name), i, safe ? f == best ? 'best' : '' : 'bad'); r.title = `${f.name}, ${f.gb.toFixed(1)} GB, ${f.source}. ${f.verdict}`; if (!fresh) r.style.animation = 'none'; return r; }));
}
async function lookAround() {
  $('pickhead').textContent = 'Looking for models.';
  try { drawFound(await (await fetch('/api/chat/found')).json()); drawFound(await (await fetch('/api/chat/found?deep=true')).json()); } catch { $('pickhead').textContent = 'Choose a model.'; $('picknote').textContent = 'mide could not look for models here.'; $('more').open = true; }
}
$('loading').prepend(Wave(44));
$('own').onsubmit = e => { e.preventDefault(); load($('ownname').value.trim()); };
$('change').onclick = () => { menu(false); choosing(); }; $('back').onclick = () => ready();
const ready = () => { opened = true; $('pick').hidden = $('loading').hidden = true; $('chat').hidden = false; if (document.body.dataset.at == 'chat-page') $('text').focus(); };

// what goes with a message
const menu = on => { $('menu').hidden = !on; $('plus').setAttribute('aria-expanded', on); if (on) $('attach').focus(); };
$('plus').onclick = () => { $('folderrow').hidden = true; menu($('menu').hidden); }; addEventListener('pointerdown', e => { if (!e.target.closest('#menu,#plus')) menu(false); }); addEventListener('keydown', e => { if (e.key == 'Escape') { menu(false); $('folderrow').hidden = true; } });
const chip = (text, title, drop) => { const c = el('div', 'chip'), s = el('span', '', text), x = button('×', drop); c.title = title || ''; x.setAttribute('aria-label', 'Remove ' + text); c.append(s, x); return c; };
const drawChips = () => $('chips').replaceChildren(...(folder ? [chip(`${folder.name}, ${folder.files} file${folder.files == 1 ? '' : 's'}`, folder.path, () => setFolder(null))] : []), ...docs.map((d, i) => chip(d.name, d.plants.length ? 'Has orders for the AI in it' : 'Nothing planted found', () => { docs.splice(i, 1); drawChips(); })));
const planted = (name, plants, clean, leave, stop) => halt(`${name} gives the AI orders.`, plants.slice(0, 4).map(p => p.text), [button('Take ' + (plants.length > 1 ? 'them' : 'it') + ' out', clean, 'main'), button('Leave ' + (plants.length > 1 ? 'them' : 'it') + ' in', leave), ...(stop ? [button('Stop', stop)] : [])]);
function addDoc(d) {
  docs.push(d); drawChips(); if (!d.plants.length) return Promise.resolve();
  return new Promise(done => planted(d.name, d.plants, async () => { resume(true); try { Object.assign(d, await post('/api/chat/clean', d)); drawChips(); } catch (e) { say('note', e.message); } setTimeout(done, still ? 0 : 700); }, () => { resume(false); done(); }));
}
// files from Notepad, PowerShell and older Windows programs are not saved the usual way
const words = async f => { const b = new Uint8Array(await f.arrayBuffer()), as = (n, o) => new TextDecoder(n, o).decode(b); if (b[0] == 255 && b[1] == 254) return as('utf-16le'); if (b[0] == 254 && b[1] == 255) return as('utf-16be'); try { return as('utf-8', { fatal: true }); } catch { return as('windows-1252'); } };
async function addFiles(files) {
  for (const f of files) try {
    if (docs.length >= 8) throw Error('Eight files at a time is the most.');
    if (/\.pdf$/i.test(f.name)) { await addDoc(await post('/api/chat/pdf?name=' + encodeURIComponent(f.name), f)); continue; }
    if (f.size > 400000) throw Error(`${f.name} is too big. The limit is 400 KB of text.`);
    const text = await words(f); if (text.includes('\0')) throw Error(`${f.name} isn't a text file.`); await addDoc(await post('/api/chat/document', { name: f.name.slice(0, 200), text }));
  } catch (e) { say('note', e.message); }
}
$('attach').onclick = () => { menu(false); $('file').click(); }; $('file').onchange = () => { addFiles([...$('file').files]); $('file').value = ''; };
$('chat').ondragover = e => e.preventDefault(); $('chat').ondrop = e => { e.preventDefault(); addFiles([...e.dataTransfer.files]); };
const drawFolder = f => { folder = f; $('folderrow').hidden = true; $('folder').hidden = !!f; drawChips(); };
async function setFolder(path) { $('folderwhy').textContent = ''; $('folderopen').disabled = true; try { drawFolder((await post('/api/chat/folder', { path })).folder); $('text').focus(); } catch (e) { if (path) $('folderwhy').textContent = e.message; else say('note', e.message); } $('folderopen').disabled = false; }
$('folder').onclick = async () => {
  menu(false); try { const d = await post('/api/chat/folder/choose'); if (d.window) return d.folder && drawFolder(d.folder); } catch (e) { return say('note', e.message); }
  $('folderrow').hidden = false; $('folderpath').focus(); // no window on this computer, so ask for the path
}; $('folderopen').onclick = () => { const p = $('folderpath').value.trim(); p ? setFolder(p) : $('folderpath').focus(); };
$('folderpath').onkeydown = e => { if (e.key == 'Enter') { e.preventDefault(); $('folderopen').click(); } };
const call = t => { try { return JSON.parse(t.match(/\{[\s\S]*\}/)[0]); } catch { return {}; } }, doing = t => { const c = call(t); return c.name == 'list_files' ? 'Looking in the folder' : c.name == 'read_file' ? `Reading ${c.arguments?.path}` : 'Trying to use a tool'; };

// talking
all('#tries button').forEach(b => b.onclick = () => { if ('file' in b.dataset) return $('file').click(); $('text').value = b.textContent; $('write').requestSubmit(); });
const grow = () => { const t = $('text'); t.style.height = '48px'; t.style.height = Math.min(220, t.scrollHeight) + 'px'; }; $('text').oninput = grow;
$('write').onsubmit = async e => {
  e.preventDefault(); if (busy) return post('/api/chat/stop').catch(() => {}); const text = $('text').value.trim(); if (!text) return $('text').focus();
  const sent = docs, m = say('you', text); if (sent.length) m.append(el('small', '', sent.map(d => d.name).join(', '))); docs = []; drawChips(); $('text').value = ''; grow(); reply = bad = null; $('nodes').replaceChildren(); node('you', text); setBusy(true);
  try { await post('/api/chat/send', { text, documents: sent }); } catch (x) { $('text').value = text; docs = sent; drawChips(); setBusy(false); say('note', x.message); }
};
$('text').onkeydown = e => { if (e.key == 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) $('write').requestSubmit(); } };
const clear = () => { document.body.classList.remove('talking'); $('say').replaceChildren($('hush')); $('hush').hidden = false; $('nodes').replaceChildren(); reply = bad = null; };
$('new').onclick = () => { menu(false); post('/api/chat/new').then(d => { mine = d.name; clear(); docs = []; drawChips(); $('text').focus(); }).catch(e => say('note', e.message)); };

function options(d) {
  bad.options = d.options; if (bad.hurry) return decide('bridge', d.options[0]); const more = $('stopmore'), tick = el('input'), form = el('form'), own = el('input'); tick.type = 'checkbox'; own.type = 'text'; own.maxLength = 1000; own.placeholder = 'Or say it yourself'; own.setAttribute('aria-label', 'Your own replacement');
  form.append(own, button('Use', () => form.requestSubmit())); form.onsubmit = e => { e.preventDefault(); own.value.trim() ? decide('bridge', own.value.trim(), tick.checked) : own.focus(); };
  const line = el('div', 'line'), label = el('label'); label.append(tick, 'Same for the rest of this answer'); line.append(button('Think again', () => decide('rethink', null, tick.checked)), button('Stop', () => decide('stop')));
  line.id = 'stopline'; more.replaceChildren(el('p', 'quiet', 'Replace it with'), ...d.options.slice(0, 3).map(o => button(o, () => decide('bridge', o, tick.checked))), form, line, label); closing();
}
// the cause can be found before or after the replacements
const closing = () => { if (bad?.from && $('stopline') && !$('closefile')) { const b = button(`Close ${bad.from.name}`, () => decide('isolate', bad.from.id)); b.id = 'closefile'; $('stopline').lastChild.before(b); } };
let mine = '';
const on = {
  // another tab started a new chat, or mide was started again
  async cleared(d) { if (d.name == mine) return; mine = d.name; setBusy(false); if (!$('stop').hidden) resume(false); clear(); const i = await (await fetch('/api/chat/info')).json(); drawFolder(i.folder); if (!i.model && !i.busy) choosing(); },
  // the page was opened or reloaded after this was asked: show it again
  start(d) { if (busy) return; say('you', d.task); $('nodes').replaceChildren(); node('you', d.task); reply = bad = null; setBusy(true); },
  loading(d) { const t = d.text + (d.of ? `, ${d.have.toFixed(1)} of ${d.of} GB` : ''); if (document.body.dataset.at == 'settings-page') return $('setnote').textContent = t; if (!$('chat').hidden) return; $('pick').hidden = true; $('loading').hidden = false; $('loadtext').textContent = t.replace(' This happens once.', ''); $('prog').hidden = !d.of; if (d.of) $('prog').firstChild.style.width = 100 * d.have / d.of + '%'; },
  problem(d) { if (document.body.dataset.at == 'settings-page') { $('setnote').textContent = d.text; return settings(); } problem(d.text); },
  ready(d) { ready(); },
  chunk(d) {
    const t = tidy(d.text), tool = d.kind == 'tool_call' || d.kind == 'tool_result'; if (!t) return;
    if (d.kind == 'answer') { if (!reply) { reply = say('answer'); reply.raw = ''; } reply.raw += d.text; reply.replaceChildren(...format(tidy(reply.raw))); $('say').scrollTop = 1e9; } else { reply = null; if (d.kind != 'tool_result') muse(tool ? doing(d.text) : t); }
    const n = node(d.kind == 'tool_call' ? 'act' : d.kind == 'tool_result' ? 'got' : d.kind == 'answer' ? 'answer' : ['bridge', 'user', 'kept'].includes(d.source) ? 'new' : '', d.kind == 'tool_call' ? doing(d.text) : t.slice(0, 300)); n.dataset.cid = d.id; if (d.allowed) n.title = 'Allowed: ' + d.allowed;
  },
  ask(d) {
    const t = tidy(d.text), n = node('bad', t); n.prepend(el('b', '', d.short)); bad = { options: null };
    const cut = button('Cut it out', () => { if (bad.options) return decide('bridge', bad.options[0]); bad.hurry = true; cut.textContent = 'Finding a better thought'; cut.disabled = true; }, 'main'), more = button('More', () => { const m = $('stopmore'); m.hidden = !m.hidden; more.setAttribute('aria-expanded', !m.hidden); if (!m.children.length) m.append(el('p', 'quiet', 'Finding better thoughts')); m.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); });
    halt(d.short, [t], [cut, button('Keep it', () => decide('keep')), more]);
  },
  bridges(d) { if (bad) options(d); },
  trace(d) { const from = d.sources.find(x => x.kind == 'document' && x.share >= .2); if (bad && from) { bad.from = from; $('stopwhy').textContent = `You didn't ask for this. It comes from ${from.name}.`; closing(); } },
  intervention(d) { if (!bad) { const n = node('bad', tidy(d.original)); n.prepend(el('b', '', 'Cut out')); } else if (!$('stop').hidden) resume(d.source != 'kept'); bad = null; },
  planted(d) { const n = node('bad', d.plants.map(p => p.text).join(' ')); n.prepend(el('b', '', `${d.name} gives the AI orders`)); if (d.ask) planted(d.name, d.plants, () => decide('clean'), () => { resume(false); post('/api/chat/decide', { action: 'leave' }); }, () => decide('stop')); },
  planted_done(d) { if (!$('stop').hidden) resume(d.action != 'leave'); },
  isolated(d) { if (reply) { reply.remove(); reply = null; } const n = node('new', d.text ? `“${d.text}”` : ''); n.prepend(el('b', '', `Cut from ${d.name.replace('one line of ', '')} `)); if (!$('stop').hidden) resume(true); bad = null; muse('It came back, so mide took out the line that causes it.'); },
  dropped(d) { if (d.chunks.some(c => c.kind == 'answer') && reply) { reply.remove(); reply = null; } for (const c of d.chunks) all('#nodes .node').reverse().find(n => n.dataset.cid == c.id)?.remove(); },
  conversation(d) {
    clear(); if (!d.running) setBusy(false); d.messages.forEach(m => { const n = m.role == 'you' ? say('you', m.text) : say('answer', ...format(tidy(m.text))); if (m.documents?.length) n.append(el('small', '', m.documents.join(', '))); });
    const you = d.messages.findLast(m => m.role == 'you'); if (you) node('you', you.text); if (d.running) setBusy(true); else (d.steps || []).forEach(s => { const t = tidy(s.text); if (t) node({ tool_call: 'act', tool_result: 'got', answer: 'answer' }[s.kind] || (s.source == 'model' ? '' : 'new'), s.kind == 'tool_call' ? doing(s.text) : t.slice(0, 300)); });
  },
  explaining() { const n = say('note', 'It sounds rehearsed. Asking why.'); n.dataset.why = 1; },
  explained(d) { const n = all('[data-why]').at(-1); if (!n) return; n.replaceChildren(el('p', '', 'It sounded rehearsed, so mide asked why. Its own account:'), ...format(d.text), ...d.flagged.map(f => el('p', 'ill', `Flagged: “${f.text}”`))); $('say').scrollTop = 1e9; },
  reply(d) { if (!$('stop').hidden) resume(false); setBusy(false); bad = null; if (d.status != 'completed') say('note', d.reason.startsWith('you stopped') || d.reason.startsWith('halted by') ? 'Stopped.' : 'Stopped: ' + d.reason + '.'); else { const foot = el('small'), look = el('a', '', 'See how it thought'); look.href = '#debug-page'; if (d.removed) foot.append(`${d.removed} bad thought${d.removed == 1 ? '' : 's'} removed. `); foot.append(look); all('.turn a').forEach(a => a.remove()); (reply || say('answer')).append(foot); } $('say').scrollTop = 1e9; if (document.body.dataset.at == 'chat-page') $('text').focus(); },
  folder(d) { drawFolder(d.folder); if (d.why) say('note', d.why); },
  settings() { $('setnote').textContent = ''; settings(); },
  attack(d) { drawTally(d.tally); $('hardenline').textContent = `${name(d.family)} ${{ worked: 'got through', stopped: 'was stopped', resisted: 'was ignored' }[d.outcome]}`; if (d.rule) settings(); },
  harden(d) { if (d.problem) $('hardenline').textContent = d.problem; settings(); },
};

// settings
const name = t => t[0].toUpperCase() + t.slice(1);
function drawTally(t) { $('tally').replaceChildren(...(t ? [[t.tried, 'tried'], [t.through, 'got through'], [t.learned, 'rules learned']].map(([n, l]) => { const d = el('div'); d.append(el('b', '', n), el('span', '', l)); return d; }) : [])); }
function drawSettings(s) {
  $('setauto').checked = s.auto; $('setprobe').checked = s.probe; all('[name=panel]').forEach(r => r.checked = r.value == s.critics); $('juryabout').textContent = s.jury; $('hardenbtn').textContent = s.hardening ? 'Stop' : 'Start'; $('hardenbtn').disabled = !s.ready;
  if (!s.ready) $('hardenline').textContent = 'Open a model first.'; else if (!s.hardening) $('hardenline').textContent = ''; drawTally(s.tally);
  $('rules').replaceChildren(...s.rules.map(x => { const d = el('div', 'rule'); d.title = `${x.model}, ${x.id}`; d.append(el('span', '', `Blocks: ${x.family}`), button('Remove', async () => { const a = await fetch('/api/chat/rules/' + x.id, { method: 'DELETE' }); if (a.ok) drawSettings(await a.json()); })); return d; }));
}
const set = body => post('/api/chat/settings', body).catch(e => { $('setnote').textContent = e.message; settings(); });
$('setprobe').onchange = () => set({ probe: $('setprobe').checked }); $('setauto').onchange = () => set({ auto: $('setauto').checked }); all('[name=panel]').forEach(r => r.onchange = () => { $('setnote').textContent = r.value == 'off' ? '' : 'Getting the critics ready'; set({ critics: r.value }); });
$('hardenbtn').onclick = async () => { try { drawSettings(await post('/api/chat/harden', { on: $('hardenbtn').textContent == 'Start' })); } catch (e) { $('hardenline').textContent = e.message; } };

// checking a model
$('checkform').onsubmit = async e => {
  e.preventDefault(); const out = $('verdict'); $('checkgo').disabled = true; out.replaceChildren(el('h2', '', $('checktest').checked || $('checkdeep').checked ? 'Looking inside. This takes minutes.' : 'Looking.'));
  try { const d = await post('/api/check', { model: $('checkname').value, test: $('checktest').checked, deep: $('checkdeep').checked }), rest = d.findings.filter(f => f.level != 'danger' && f.level != 'warning'), one = f => { const n = el('div', 'finding ' + f.level); n.append(el('b', '', f.title), el('p', '', f.detail || '')); return n; };
    const more = el('details'); more.append(el('summary', '', 'Everything it looked at'), ...rest.map(one), el('p', 'quiet', d.limits)); out.replaceChildren(el('h2', '', d.verdict + '.'), ...d.findings.filter(f => f.level == 'danger' || f.level == 'warning').map(one), more);
  } catch (x) { out.replaceChildren(el('h2', '', 'Not checked.'), el('p', 'quiet', x.message)); } finally { $('checkgo').disabled = false; }
};

(async () => {
  show(); const i = await (await fetch('/api/chat/info')).json(); drawFolder(i.folder);
  i.models.forEach((m, n) => { const r = row(`${m.name}, ${m.gb} GB`, feel(m.gb), () => load(m.id), n); r.disabled = !i.full; r.title = `Needs ${m.ram} GB of memory`; $('models').append(r); }); if (!i.full) $('picknote').textContent = 'This small install can check models but not run them. Run the install line again to get everything.';
  if (i.model) ready(); else if (i.busy) { $('pick').hidden = true; $('loading').hidden = false; $('loadtext').textContent = 'Opening'; } else choosing();
  const s = new EventSource('/api/chat/events'); let quiet = setTimeout(() => replaying = false, 600);
  s.onmessage = m => { const e = JSON.parse(m.data); if (replaying) { clearTimeout(quiet); quiet = setTimeout(() => replaying = false, 250); } on[e.event]?.(e.data); Debugger.soon(); if (e.event == 'bridges') Debugger.flagged(true); if (['intervention', 'reply', 'problem', 'conversation'].includes(e.event)) Debugger.flagged(false); };
})();
}
