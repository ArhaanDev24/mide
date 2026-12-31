// The two moving pictures in the README, drawn frame by frame: node brand/readme/film.js OUT_DIR
// top/  the website's opening: a headline that loses its letters, beside the engraved man
// map/  a bad thought torn out of the real thinking map
const { chromium } = require('playwright'), fs = require('fs'), path = require('path'), root = path.join(__dirname, '../..'), out = process.argv[2], only = process.argv[3];
const data = (f, t) => `data:${t};base64,${fs.readFileSync(path.join(root, f)).toString('base64')}`, FPS = 14;
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
  // time stands still between frames, so a slow computer draws the same film
  const frozen = () => { let q = []; window.now = 0; performance.now = () => window.now; window.requestAnimationFrame = f => q.push(f); window.cancelAnimationFrame = () => {}; window.tick = dt => { window.now += dt; const r = q; q = []; r.forEach(f => f(window.now)); document.getAnimations().forEach(a => { a.pause(); a.at = (a.at || 0) + dt; try { a.currentTime = a.at; } catch {} }); }; };
  const film = async (p, name, frames) => { fs.mkdirSync(path.join(out, name), { recursive: true }); for (let i = 0; i < frames; i++) { await p.evaluate(dt => tick(dt), 1000 / FPS); await p.evaluate(i => window.frame?.(i), i); await p.screenshot({ path: path.join(out, name, String(i).padStart(4, '0') + '.png'), animations: 'allow' }); } console.log(name, frames); };
  if (only != 'map') {
    const p = await b.newPage({ viewport: { width: 1200, height: 540 } }); p.on('pageerror', e => console.log(e.message)); await p.addInitScript(frozen);
    fs.writeFileSync(path.join(out, 'top.html'), `<!doctype html><style>@font-face{font-family:H;src:url(${data('src/mide/web/static/HankenGrotesk.woff2', 'font/woff2')});font-weight:300 700}body{margin:0;background:#060607;overflow:hidden}canvas{position:absolute;inset:0;width:1200px;height:540px}h1{position:absolute;left:56px;top:50%;transform:translateY(-50%);margin:0;font:500 92px/.99 H;letter-spacing:-.045em;color:#ecebe6}h1 span{display:block;white-space:nowrap}i{display:inline-block;font-style:normal}b{position:absolute;left:58px;top:34px;display:flex;align-items:center;gap:11px;font:600 25px H;letter-spacing:-.03em;color:#ecebe6}</style><canvas id="g"></canvas><canvas id="e"></canvas><b><img src="${data('src/mide/web/static/logo.png', 'image/png')}" width="34" height="34">mide</b><h1><span>Some models</span><span>had their</span><span id="w"></span><span>cut out.</span></h1>`); await p.goto('file://' + path.join(out, 'top.html'));
    await p.addScriptTag({ path: path.join(root, 'src/mide/web/static/pattern.js') }); await p.addScriptTag({ path: path.join(root, 'site/engrave.js') });
    await p.evaluate(src => { for (const c of 'conscience') { const i = document.createElement('i'); i.textContent = c; w.append(i); } window.G = Pattern(g, { fps: 1000 }); G.night(1); window.E = Engrave(e, { mystery: src }, { fps: 1000 }); E.load(['mystery']); window.pose = () => E.go({ mode: 6, a: 'mystery', size: 1.12, x: .775, y: .5, on: 1, p: 0, wide: 1 });
      const fall = { 6: 14, 2: 20, 8: 25, 4: 31, 7: 35 }, back = { 7: 66, 4: 69, 8: 72, 2: 75, 6: 78 }, k = { 6: .2, 2: .8, 8: .5, 4: .1, 7: .9 }, S = x => (x = Math.max(0, Math.min(1, x)), x * x * (3 - 2 * x));
      window.frame = n => [...w.children].forEach((i, j) => { if (!(j in fall)) return; const out = S((n - fall[j]) / 30), q = out * (1 - S((n - back[j]) / 16)); i.style.transform = `translate(${q * (k[j] * 26 - 13)}px,${q * 230}px) rotate(${q * (k[j] * 70 - 35)}deg)`; i.style.opacity = 1 - q; }); }, data('site/art/mystery.jpg', 'image/jpeg'));
    await p.waitForTimeout(900); await p.evaluate(() => { pose(); for (let i = 0; i < 90; i++) { tick(50); pose(); } }); await film(p, 'top', 112);
  }
  if (only != 'top') {
    const p = await b.newPage({ viewport: { width: 1040, height: 660 } }); p.on('pageerror', e => console.log(e.message)); await p.addInitScript(frozen);
    fs.writeFileSync(path.join(out, 'map.html'), require('child_process').execFileSync('python3', ['-c', `import sys;sys.path.insert(0,${JSON.stringify(path.join(root, 'scripts'))});from map_preview import page;print(page(True).replace("Debugger.open()","0"))`]).toString());
    await p.goto('file://' + path.join(out, 'map.html')); await p.waitForTimeout(500); await p.evaluate(() => { document.querySelector('.dzoom').remove(); Debugger.open(); }); await p.waitForTimeout(300); await film(p, 'map', 92);
  }
  await b.close();
})().catch(e => { console.log('FAIL', e.message.slice(0, 400)); process.exit(1); });
