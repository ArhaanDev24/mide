// The mide pattern: overlapping shapes filled with fine contour lines, drifting slowly in the dark.
function Pattern(canvas) {
  const c = canvas.getContext('2d'), TAU = Math.PI * 2, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  // x, y, radius (shares of the screen), grey, line spacing, line angle, seed, depth, opacity
  const wide = [[.16, .02, .34, 58, 9, .1, 1, .6, .9], [.50, -.04, .28, 44, 8, 1.4, 3, .5, .93], [1.02, .20, .40, 92, 10, .5, 2, 1, .9], [.00, .40, .26, 128, 8, .2, 4, 1.2, .8], [.56, .98, .30, 150, 8, 1.7, 8, 1.3, .8], [.30, 1.06, .34, 70, 9, .9, 6, .9, .92], [1.0, .98, .30, 24, 10, .3, 7, .5, .95],
    [.735, .50, .43, 9, 10, 2.1, 5, .7, .985], [.23, .55, .50, 10, 11, .35, 9, .35, .985]];
  const tall = [[.1, .02, .4, 58, 9, .1, 1, .6, .9], [.95, .06, .4, 100, 9, 1.4, 3, .5, .93], [0, .45, .4, 130, 8, .2, 4, 1.2, .85], [1, .5, .4, 80, 10, .5, 2, 1, .9], [.55, .27, .52, 9, 10, 2.1, 5, .7, .985], [.42, .78, .92, 10, 11, .35, 9, .35, .985]];
  let dark = 0, want = 0;
  let w = 0, h = 0, grain, last = 0, time = 4, x0 = 0, y0 = 0, tx = 0, ty = 0; const eye = { x: 0, y: 0 };
  let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  addEventListener('pointermove', e => { tx = e.clientX / innerWidth - .5; ty = e.clientY / innerHeight - .5; }, { passive: true });
  function blob(x, y, r, s) {
    const p = new Path2D(), n = 40, q = [];
    for (let i = 0; i < n; i++) { const a = i / n * TAU, k = 1 + .22 * Math.sin(2 * a + s + time * .10) + .15 * Math.sin(3 * a - s * 1.7 + time * .08) + .05 * Math.sin(5 * a + s * 3); q.push([x + Math.cos(a) * r * k, y + Math.sin(a) * r * k]); }
    for (let i = 0; i <= n; i++) { const a = q[i % n], b = q[(i + 1) % n], m = (a[0] + b[0]) / 2, o = (a[1] + b[1]) / 2; i ? p.quadraticCurveTo(a[0], a[1], m, o) : p.moveTo(m, o); } return p;
  }
  function lines(x, y, r, gap, angle, s, tone) {
    c.save(); c.translate(x, y); c.rotate(angle); c.strokeStyle = tone; c.lineWidth = 1; c.beginPath(); const R = r * 1.45;
    for (let v = -R; v < R; v += gap) for (let u = -R; u <= R; u += 20) { const o = v + Math.sin(u * .013 + v * .011 + s + time * .12) * 18 + Math.sin(u * .033 - v * .02 + s * 2) * 5; u === -R ? c.moveTo(u, o) : c.lineTo(u, o); }
    c.stroke(); c.restore();
  }
  function draw() {
    if (!w) return; const m = Math.max(Math.min(w, h) * 1.05, Math.sqrt(w * h) * .82); const sh = (g, k = 1) => Math.round(g + (Math.min(g, 34 * k) * .55 - g) * dark), back = sh(208); c.fillStyle = `rgb(${back},${back - 2 * (1 - dark)},${back - 10 * (1 - dark)})`; c.fillRect(0, 0, w, h);
    lines(w / 2, h / 2, Math.max(w, h) * .62, 9, .35, 0, dark > .5 ? 'rgba(220,218,210,.06)' : `rgba(18,18,16,${.34 * (1 - dark)})`);
    for (const [x, y, r, g0, gap, a, s, far, o] of w < 860 ? tall : wide) { const g = sh(g0); const px = x * w + Math.sin(time * .09 + s) * 22 - eye.x * 46 * far, py = y * h + Math.cos(time * .07 + s * 2) * 22 - eye.y * 38 * far, p = blob(px, py, r * m, s);
      c.save(); c.clip(p); c.fillStyle = `rgba(${g},${g},${g - 2},${o})`; c.fill(p); lines(px, py, r * m, gap, a, s, g > 110 ? `rgba(16,16,14,${.5})` : `rgba(226,224,214,${g < 14 ? .085 : .12 + g / 330})`); c.restore(); }
    c.fillStyle = grain; c.fillRect(0, 0, w, h);
  }
  function frame(t) { requestAnimationFrame(frame); if (t - last < 66 || +canvas.style.opacity < .02) return; const dt = Math.min(.12, (t - last) / 1000); last = t; time += dt; dark += (want - dark) * Math.min(1, dt * 1.6); eye.x += (tx - eye.x) * dt * 1.6; eye.y += (ty - eye.y) * dt * 1.6; draw(); }
  const size = () => { const d = Math.min(devicePixelRatio || 1, 1.5); w = innerWidth; h = canvas.clientHeight; if (canvas.width == Math.round(w * d) && Math.abs(canvas.height - h * d) < 2) return; canvas.width = Math.round(w * d); canvas.height = Math.round(h * d); c.setTransform(d, 0, 0, d, 0, 0);
    if (!grain) { const g = document.createElement('canvas'); g.width = g.height = 200; const x = g.getContext('2d'), o = x.createImageData(200, 200); for (let i = 0; i < o.data.length; i += 4) { o.data[i] = o.data[i + 1] = o.data[i + 2] = rnd() > .5 ? 255 : 0; o.data[i + 3] = rnd() * 30; } x.putImageData(o, 0, 0); grain = c.createPattern(g, 'repeat'); } draw(); };
  const box = new ResizeObserver(size); box.observe(canvas); size(); if (!still) requestAnimationFrame(frame);
  return { night(k) { want = k; if (still) { dark = k; draw(); } } };
}
