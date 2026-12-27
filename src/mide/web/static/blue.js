// Black, and one colour. Blue creeps out of the corner to take the screen, and a wall nobody can see stops it.
// When a thought goes bad the wall gives way. When the thought is deleted, the blue is thrown back.
function Blue(canvas) {
  const c = canvas.getContext('2d'), low = document.createElement('canvas'), lc = low.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const N = 128, tile = new Float32Array(N * N); let seed = 9; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647; tile.forEach((_, i) => tile[i] = rnd());
  const at = (x, y) => { // smooth noise, 0 to 1
    const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j, u = a * a * (3 - 2 * a), v = b * b * (3 - 2 * b), p = (m, n) => tile[(n & 127) * N + (m & 127)];
    return (p(i, j) * (1 - u) + p(i + 1, j) * u) * (1 - v) + (p(i, j + 1) * (1 - u) + p(i + 1, j + 1) * u) * v;
  };
  const step = (a, b, x) => { x = Math.max(0, Math.min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
  let w = 0, h = 0, W = 0, H = 0, img, last = 0, time = 20, give = 0, wantGive = 0, recoil = 0, busy = false, timer;

  function draw() {
    if (!w) return;
    // The wall is a straight line across the bottom right corner. `give` pushes it towards the middle.
    const shake = give > .05 && give < .95 ? Math.sin(time * 23) * .004 * wantGive : 0, g = give * .62 + shake;
    const a = [w * 1.001, h * (.36 - g * .75)], b = [w * (.44 - g * .72), h * 1.001];
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), nx = -(b[1] - a[1]) / len, ny = (b[0] - a[0]) / len, side = (w - a[0]) * nx + (h - a[1]) * ny < 0 ? -1 : 1;
    const deep = Math.abs((w - a[0]) * nx + (h - a[1]) * ny), tx = (b[0] - a[0]) / len, ty = (b[1] - a[1]) / len, d = img.data;
    // Slow breath: gather, push, strain against it, slip back.
    const cycle = (time * .055) % 1, surge = cycle < .62 ? step(0, .62, cycle) : 1 - step(.8, 1, cycle), force = .60 + .52 * surge + give * .5 - recoil * .8;
    for (let y = 0, k = 0; y < H; y++) for (let x = 0; x < W; x++, k += 4) {
      const px = (x + .5) / W * w - a[0], py = (y + .5) / H * h - a[1], u = (px * nx + py * ny) * side / deep, s = (px * tx + py * ty) / 170;
      if (u < -.03) { d[k + 3] = 0; continue; }
      const q = u * deep / 170, drift = at(s * .9 + time * .05, q * .9 - time * .07) - .5;
      const reach = force + (at(s * .8 + 7, time * .10) - .5) * .75 + (at(s * 2.6 + drift * 2, time * .17 + 40) - .5) * .30, edge = 1 - reach;
      const body = step(edge, edge + .42, u + drift * .16), smoke = .42 + .75 * at(s * 1.7 + drift * 3 - time * .03, q * 1.7 + time * .11 + drift * 2);
      const press = Math.max(0, -edge) * 2.2, rim = Math.min(1, press) * Math.exp(-Math.max(0, u) * deep / 26) * (.55 + .6 * at(s * 5 + time * .3, 3));
      const v = body * smoke * (.55 + .45 * step(0, 1, u + .25)), m = Math.min(1, v), grain = (tile[(y * 31 + x * 17) & 16383] - .5) * 9;
      d[k] = 8 * m + 105 * rim + grain; d[k + 1] = 38 * m * m + 26 * m + 150 * rim + grain; d[k + 2] = 235 * m + 90 * rim + grain; d[k + 3] = 255 * Math.min(1, m * 1.5 + rim);
    }
    lc.putImageData(img, 0, 0);
    c.fillStyle = '#080809'; c.fillRect(0, 0, w, h);
    c.save(); c.beginPath(); c.moveTo(a[0] - tx * 900, a[1] - ty * 900); c.lineTo(b[0] + tx * 900, b[1] + ty * 900); c.lineTo(b[0] + tx * 900 + nx * side * 4000, b[1] + ty * 900 + ny * side * 4000); c.lineTo(a[0] - tx * 900 + nx * side * 4000, a[1] - ty * 900 + ny * side * 4000); c.closePath(); c.clip();
    c.imageSmoothingQuality = 'high'; c.drawImage(low, 0, 0, w, h); c.restore();
  }
  function frame(t) {
    requestAnimationFrame(frame);
    const moving = Math.abs(wantGive - give) > .01 || recoil > .02;
    if (t - last < (moving ? 40 : busy ? 110 : 62)) return; // leave the processor to the model
    const dt = Math.min(.12, (t - last) / 1000); last = t; time += dt * (1 + give * 1.6);
    give += (wantGive - give) * Math.min(1, dt * (wantGive > give ? .85 : 3.4)); recoil *= Math.exp(-dt * .55); draw();
  }
  const size = () => { const r = canvas.getBoundingClientRect(), k = Math.min(devicePixelRatio || 1, 2); w = r.width; h = r.height; if (!w) return; canvas.width = w * k; canvas.height = h * k; c.setTransform(k, 0, 0, k, 0, 0); W = low.width = Math.max(60, Math.round(w / 8)); H = low.height = Math.max(60, Math.round(h / 8)); img = lc.createImageData(W, H); draw(); };
  const jump = () => { if (still) { give = wantGive; draw(); } };
  const api = {
    rogue() { clearTimeout(timer); wantGive = 1; jump(); }, calm() { clearTimeout(timer); wantGive = 0; jump(); },
    heal() { clearTimeout(timer); if (wantGive || give > .1) recoil = 1; wantGive = 0; jump(); }, think(on) { busy = on; }, get life() { return 1 - give; },
  };
  api.forget = api.fill = api.heal;
  const box = new ResizeObserver(size); box.observe(canvas); if (!still) requestAnimationFrame(frame);
  return api;
}
