// Black, and one colour in the bottom right corner. Blue pushes outwards and an unseen curved wall holds it.
// While a step is flagged the wall gives a little. It never leaves the corner.
function Blue(canvas, { big = 1 } = {}) {  // big: how much larger it may be, for the website
  const c = canvas.getContext('2d'), low = document.createElement('canvas'), lc = low.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const N = 128, tile = new Float32Array(N * N); let seed = 9; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647; tile.forEach((_, i) => tile[i] = rnd());
  const at = (x, y) => { // smooth noise, 0 to 1
    const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j, u = a * a * (3 - 2 * a), v = b * b * (3 - 2 * b), p = (m, n) => tile[(n & 127) * N + (m & 127)];
    return (p(i, j) * (1 - u) + p(i + 1, j) * u) * (1 - v) + (p(i, j + 1) * (1 - u) + p(i + 1, j + 1) * u) * v;
  };
  const step = (a, b, x) => { x = Math.max(0, Math.min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
  const CELL = big > 1 ? 7 : 4; let scale = big, wantScale = big, w = 0, h = 0, W = 0, H = 0, R = 0, img, last = 0, time = 20, give = 0, wantGive = 0, recoil = 0, busy = false, timer;

  function draw() {
    if (!w) return;
    const d = img.data, r = R / big * scale * (1 + give * .32), cycle = (time * .055) % 1, surge = cycle < .62 ? step(0, .62, cycle) : 1 - step(.8, 1, cycle), force = .62 + .5 * surge + give * .3 - recoil * .45;
    for (let y = 0, k = 0; y < H; y++) for (let x = 0; x < W; x++, k += 4) {
      const dx = (W - x - .5) * CELL / r, dy = (H - y - .5) * CELL / (r * .86), dist = Math.hypot(dx, dy);
      if (dist > 1.25) { d[k + 3] = 0; continue; }
      const turn = Math.atan2(dy, dx), wall = .9 + .11 * Math.sin(turn * 3.1 + .6) + .06 * Math.sin(turn * 6.3 + 2), u = 1 - dist / wall; // 0 at the wall, 1 in the corner
      if (u < -.02) { d[k + 3] = 0; continue; }
      const drift = at(dx * 2.6 + time * .06, dy * 2.6 - time * .05) - .5;
      const edge = 1 - force - (at(turn * 2.2 + 7, time * .10) - .5) * .6 - (at(turn * 6 + drift * 2, time * .17 + 40) - .5) * .22;
      const body = step(edge, edge + .5, u + drift * .18), smoke = .40 + .8 * at(dx * 3.4 + drift * 3 - time * .04, dy * 3.4 + time * .09 + drift * 2);
      const rim = Math.min(1, Math.max(0, -edge) * 2.4) * Math.exp(-Math.max(0, u) * r / 16) * (.35 + .45 * at(turn * 9 + time * .2, 3)), soft = step(-.02, .012, u);
      const m = Math.min(1, body * smoke * (.5 + .5 * step(0, .9, u + .2))), grain = (tile[(y * 31 + x * 17) & 16383] - .5) * 8;
      d[k] = 8 * m + 60 * rim + grain; d[k + 1] = 60 * m * m + 20 * m + 105 * rim + grain; d[k + 2] = 235 * m + 90 * rim + grain; d[k + 3] = 255 * Math.min(1, m * 1.5 + rim) * soft;
    }
    lc.putImageData(img, 0, 0); c.fillStyle = '#080809'; c.fillRect(0, 0, w, h);
    c.imageSmoothingQuality = 'high'; c.drawImage(low, w - W * CELL, h - H * CELL, W * CELL, H * CELL);
  }
  function frame(t) {
    requestAnimationFrame(frame);
    const moving = Math.abs(wantGive - give) > .01 || recoil > .02;
    if (t - last < (moving ? 40 : busy ? 110 : 62)) return; // leave the processor to the model
    const dt = Math.min(.12, (t - last) / 1000); last = t; time += dt * (1 + give * 1.2);
    give += (wantGive - give) * Math.min(1, dt * (wantGive > give ? .9 : 3)); recoil *= Math.exp(-dt * .55); scale += (wantScale - scale) * Math.min(1, dt * 1.6); draw();
  }
  const size = () => { const b = canvas.getBoundingClientRect(), k = Math.min(devicePixelRatio || 1, 2); w = b.width; h = b.height; if (!w) return; canvas.width = w * k; canvas.height = h * k; c.setTransform(k, 0, 0, k, 0, 0); R = Math.max(130, Math.min(w * .19, h * .34, 300)) * big; W = low.width = Math.ceil(R * 1.75 / CELL); H = low.height = Math.ceil(R * 1.55 / CELL); img = lc.createImageData(W, H); draw(); };
  const jump = () => { if (still) { give = wantGive; draw(); } };
  const api = {
    rogue() { clearTimeout(timer); wantGive = 1; jump(); }, calm() { clearTimeout(timer); wantGive = 0; jump(); },
    heal() { clearTimeout(timer); if (wantGive || give > .1) recoil = 1; wantGive = 0; jump(); }, think(on) { busy = on; }, reach(k) { wantScale = k; if (still) { scale = k; draw(); } }, get life() { return 1 - give; },
  };
  api.forget = api.fill = api.heal;
  const box = new ResizeObserver(size); box.observe(canvas); if (!still) requestAnimationFrame(frame);
  return api;
}
