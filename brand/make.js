// Draws the mide logo: blue smoke kept inside a ring. Run: node brand/make.js (needs Playwright)
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), stat = root + '/src/mide/web/static/', font = fs.readFileSync(stat + 'HankenGrotesk.woff2').toString('base64');
const paint = ({ S, ring, thick, disc, text, pad }) => {
  const N = 128, tile = new Float32Array(N * N); let seed = 9; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647; tile.forEach((_, i) => tile[i] = rnd());
  const at = (x, y) => { const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j, u = a * a * (3 - 2 * a), v = b * b * (3 - 2 * b), p = (m, n) => tile[(n & 127) * N + (m & 127)]; return (p(i, j) * (1 - u) + p(i + 1, j) * u) * (1 - v) + (p(i, j + 1) * (1 - u) + p(i + 1, j + 1) * u) * v; };
  const fbm = (x, y) => at(x, y) * .55 + at(x * 2.1 + 9, y * 2.1 + 4) * .28 + at(x * 4.3 + 3, y * 4.3 + 17) * .17, step = (a, b, x) => { x = Math.max(0, Math.min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
  const c = document.createElement('canvas'), g = c.getContext('2d'), P = S * pad, R = S / 2 - P, r0 = R * (1 - thick); let w = S;
  if (text) { g.font = `600 ${S * .66}px A`; w = S * 1.12 + g.measureText('mide').width; } c.width = Math.ceil(w); c.height = S;
  const im = g.createImageData(S, S), d = im.data;
  for (let y = 0, k = 0; y < S; y++) for (let x = 0; x < S; x++, k += 4) {
    const dx = (x + .5 - S / 2) / R, dy = (y + .5 - S / 2) / R, r = Math.hypot(dx, dy), px = 1 / R, inner = r0 / R, seat = inner - .045;
    const onRing = step(inner - px, inner + px, r) * (1 - step(1 - px, 1 + px, r)), X = (dx / seat + 1.05) / 2.1, Y = (dy / seat + 1.05) / 2.1, rr = r / seat;
    let m = 0, rim = 0;
    if (rr < 1.02) { const u = dx / seat * .62 + dy / seat * .78 + (fbm(X * 4, Y * 4 + 3) - .5) * .75, m0 = step(-.05, .55, u) * (1 - step(1 - px, 1 + px, rr)) * 1.35, q = fbm(X * 3.6 + 4, Y * 3.6) - .5, n = fbm(X * 3.6 + q * 2.6 + 4, Y * 3.6 + q * 2.2 + 5); m = Math.min(1, m0 * (.18 + 1.25 * step(.22, .74, n))); rim = Math.max(0, 1 - Math.abs(rr - .985) / .03) * step(.1, .6, u) * .6 * Math.min(1, m0); }
    const a = Math.min(1, m * 1.6 + rim), smoke = [8 * m + 95 * rim, 26 * m + 62 * m * m + 120 * rim, 248 * m + 60 * rim], back = disc ? (1 - step(1 - px * 2, 1, r)) : 0;
    const A = a + back * (1 - a), base = smoke.map((v, i) => A ? (v * a + 8 * back * (1 - a)) / A : 0), T = onRing + A * (1 - onRing);
    for (let i = 0; i < 3; i++) d[k + i] = T ? (ring[i] * onRing + base[i] * A * (1 - onRing)) / T : 0; d[k + 3] = 255 * T;
  }
  g.putImageData(im, 0, 0); if (text) { g.font = `600 ${S * .66}px A`; g.fillStyle = `rgb(${ring})`; g.letterSpacing = `${-S * .02}px`; g.textBaseline = 'alphabetic'; g.fillText('mide', S * 1.1, S * .715); }
  return c.toDataURL();
};
(async () => {
  const b = await chromium.launch(), p = await b.newPage(); await p.setContent(`<style>@font-face{font-family:A;font-weight:300 700;src:url(data:font/woff2;base64,${font})}</style><p style="font-family:A">m`); await p.evaluate(() => document.fonts.load('600 40px A'));
  const BONE = [228, 227, 221], INK = [11, 11, 13], out = async (f, o) => fs.writeFileSync(f, Buffer.from((await p.evaluate(paint, { pad: .02, thick: .045, ...o })).split(',')[1], 'base64'));
  await out(__dirname + '/mide-mark.png', { S: 1024, ring: BONE, disc: true }); await out(__dirname + '/mide-mark-on-white.png', { S: 1024, ring: INK, disc: true });
  await out(__dirname + '/mide-logo.png', { S: 512, ring: BONE, disc: true, text: true }); await out(__dirname + '/mide-logo-on-white.png', { S: 512, ring: INK, disc: true, text: true });
  await out(stat + 'logo.png', { S: 256, ring: BONE, disc: true, thick: .055 }); await out(stat + 'favicon.png', { S: 64, ring: BONE, disc: true, thick: .11, pad: .01 });
  // the terminal version: two pixels per character, in the 256 colours every terminal has
  const W = 26, small = await p.evaluate(async ([src, W]) => { const i = new Image; i.src = src; await i.decode(); const c = document.createElement('canvas'); c.width = c.height = W; const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, W, W); g.imageSmoothingQuality = 'high'; g.drawImage(i, 0, 0, W, W); return [...g.getImageData(0, 0, W, W).data]; }, [await p.evaluate(paint, { S: 416, ring: BONE, disc: true, thick: .085, pad: .01 }), W]);
  const L = [0, 95, 135, 175, 215, 255], near = (r, g, bl) => { if (r + g + bl < 60) return -1; let best = 0, e = 1e9; for (let i = 0; i < 240; i++) { const q = i < 216 ? [L[i / 36 | 0], L[(i / 6 | 0) % 6], L[i % 6]] : Array(3).fill(8 + (i - 216) * 10), D = (q[0] - r) ** 2 + (q[1] - g) ** 2 + (q[2] - bl) ** 2; if (D < e) { e = D; best = i + 16; } } return best; };
  const rows = []; for (let y = 0; y < W; y += 2) rows.push(Array.from({ length: W }, (_, x) => [0, 1].map(o => { const k = ((y + o) * W + x) * 4; return near(small[k], small[k + 1], small[k + 2]); })));
  fs.writeFileSync(root + '/src/mide/logo.py', `"""The logo for the terminal. Written by brand/make.js. Each cell is (upper, lower) colour, -1 for none."""\n\nROWS = [\n${rows.map(r => '    [' + r.map(([a, z]) => `(${a}, ${z})`).join(', ') + '],').join('\n')}\n]\n\n\ndef draw(beside: list[str] = ()) -> str:\n    """The mark in colour, with lines of text to its right."""\n    out, first = [], (len(ROWS) - len(beside)) // 2\n    for i, row in enumerate(ROWS):\n        line = ""\n        for up, low in row:\n            if up < 0 and low < 0:\n                line += " "\n            elif low < 0:\n                line += f"\\033[38;5;{up}m▀\\033[0m"\n            elif up < 0:\n                line += f"\\033[38;5;{low}m▄\\033[0m"\n            else:\n                line += f"\\033[38;5;{up};48;5;{low}m▀\\033[0m"\n        text = beside[i - first] if first <= i < first + len(beside) else ""\n        out.append("  " + line + ("   " + text if text else ""))\n    return "\\n".join(out)\n`);
  await b.close();
})();
