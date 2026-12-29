// Plays a session recorded by term.py in a real terminal emulator, frame by frame. node brand/howto/term.js DIR XTERM_DIR
const { chromium } = require('playwright'), fs = require('fs'), path = require('path'); const dir = process.argv[2], xt = process.argv[3], FPS = 15;
(async () => {
  const d = JSON.parse(fs.readFileSync(path.join(dir, 'term.json'))), out = path.join(dir, 'tf'); fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out);
  // long waits are cut to 1.6 seconds, here and in the marks, and the caption says so
  const cuts = []; let shift = 0; const at = t => { let s = 0; for (const [b, k] of cuts) if (t >= b) s += k; return t - s; };
  for (let i = 1; i < d.log.length; i++) { const gap = d.log[i][0] - d.log[i - 1][0]; if (gap > 1.6 && !/\$ $/.test(d.log[i - 1][1]) && !/(Choose: |2\? )$/.test(d.log[i - 1][1])) cuts.push([d.log[i][0], gap - 1.6]); }
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1280, height: 760 } });
  await p.setContent('<body style="margin:0;background:#0b0b0a;padding:26px 34px"><div id="t"></div></body>'); await p.addStyleTag({ path: path.join(xt, 'node_modules/@xterm/xterm/css/xterm.css') }); await p.addScriptTag({ path: path.join(xt, 'node_modules/@xterm/xterm/lib/xterm.js') });
  await p.evaluate(([c, r]) => { window.T = new Terminal({ cols: c, rows: r, fontSize: 18.5, lineHeight: 1.12, fontFamily: '"DejaVu Sans Mono","Liberation Mono",monospace', cursorBlink: false, theme: { background: '#0b0b0a', foreground: '#ecebe6', cursor: '#ecebe6' } }); T.open(document.getElementById('t')); }, [d.cols, d.rows]);
  const end = at(d.marks.at(-1)[0]); let i = 0, last = null, n = 0;
  for (let f = 0; f / FPS <= end; f++) { let s = ''; while (i < d.log.length && at(d.log[i][0]) <= f / FPS) s += d.log[i++][1]; if (s || !last) { await p.evaluate(s => new Promise(r => T.write(s, r)), s); await p.waitForTimeout(30); last = await p.screenshot({ type: 'jpeg', quality: 92 }); } fs.writeFileSync(path.join(out, String(n++).padStart(5, '0') + '.jpg'), last); }
  fs.writeFileSync(path.join(dir, 'term-marks.json'), JSON.stringify(d.marks.map(([t, k]) => [at(t), k]))); console.log(n, 'frames', cuts.length, 'waits cut'); await b.close();
})();
