// The picture: overlapping memories. One goes dark and spreads, is eaten away, and is filled again.
// Also forget(), which does the same to a line of text.
const still = matchMedia('(prefers-reduced-motion: reduce)');

function Memory(canvas, { auto = false, start = null, follow = false, heart = [.53, .5], onphase = () => {} } = {}) {
  const c = canvas.getContext('2d'), TAU = Math.PI * 2;
  // x, y, radius (share of the canvas), grey, opacity, line spacing, line angle, seed
  const shapes = [
    [.10, .08, .34, '#1c2a3f', .94, 9, 0, 1], [.92, .16, .36, '#8f2f2a', .86, 9, .5, 2], [.50, .02, .24, '#17453f', .90, 7, 1.2, 3],
    [.04, .60, .30, '#d9822b', .84, 8, .2, 4], [.80, .52, .30, '#23324f', .88, 10, 2.1, 5], [.30, .96, .34, '#6e1f2b', .88, 8, .9, 6],
    [.98, .94, .30, '#12363a', .93, 9, 0, 7], [.62, .84, .22, '#e3ab3d', .80, 7, 1.7, 8], [.30, .36, .20, '#2f8c82', .80, 6, 2.6, 9],
  ];
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), GROUND = [236, 219, 184], ASH = [150, 149, 144];
  shapes.forEach(s => s[3] = rgb(s[3]));
  // Threads of colour, drawn out of the living shapes and into the dark one. On healing they run back.
  const threads = Array.from({ length: 130 }, (_, i) => ({ from: [1, 3, 7, 8, 5, 2, 7, 3, 4, 6][i % 10], at: (i * .618) % 1, speed: .16 + (i * .37 % 1) * .2, bend: ((i * .731) % 1 - .5) * 1.5, off: (i * .417) % 1 }));
  let life = 1, beat = 0, pace = 1;
  const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k)), css = (a, o = 1) => `rgba(${a},${o})`;
  const drain = c => { const g = (c[0] * .3 + c[1] * .55 + c[2] * .15) * .8; return mix(c, [g, g, g * .97], 1 - life); };
  const now = { dark: 0, loss: 0, fresh: 0 }, want = { dark: 0, loss: 0, fresh: 0 };
  const eye = { x: 0, y: 0, tx: 0, ty: 0 };
  let w = 0, h = 0, grain, seen = true, last = 0, time = 3, timers = [];
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const holes = Array.from({ length: 46 }, () => ({ a: rnd() * TAU, d: Math.sqrt(rnd()), r: .12 + rnd() * .26, at: rnd() * .62, s: rnd() * 99 }));

  function makeGrain() {
    const g = document.createElement('canvas'); g.width = g.height = 220;
    const x = g.getContext('2d'), d = x.createImageData(220, 220);
    for (let i = 0; i < d.data.length; i += 4) { const v = rnd() > .5 ? 255 : 0; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = rnd() * 52; }
    x.putImageData(d, 0, 0); return c.createPattern(g, 'repeat');
  }
  function blob(x, y, r, s, jag = 0) {
    const p = new Path2D(), n = 54, pts = [];
    for (let i = 0; i < n; i++) {
      const a = i / n * TAU;
      const k = 1 + .22 * Math.sin(2 * a + s + time * .22) + .15 * Math.sin(3 * a - s * 1.7 + time * .17) + .06 * Math.sin(5 * a + s * 3)
        + jag * (.10 * Math.sin(9 * a + time * 1.1 + s) + .07 * Math.sin(14 * a - time * 1.6));
      pts.push([x + Math.cos(a) * r * k, y + Math.sin(a) * r * k]);
    }
    for (let i = 0; i <= n; i++) {
      const [x0, y0] = pts[i % n], [x1, y1] = pts[(i + 1) % n], mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
      i ? p.quadraticCurveTo(x0, y0, mx, my) : p.moveTo(mx, my);
    }
    return p;
  }
  function lines(x, y, r, gap, angle, s, tone, rough = 0) {
    c.save(); c.translate(x, y); c.rotate(angle); c.strokeStyle = tone; c.lineWidth = .9; c.beginPath();
    const R = r * 1.5;
    for (let v = -R; v < R; v += gap) for (let u = -R; u <= R; u += 13) {
      const q = v + Math.sin(u * .014 + v * .011 + s + time * .16) * 17 + Math.sin(u * .037 - v * .02 + s * 2) * 5
        + rough * Math.sin(u * .15 + v * .4 + time * 2.6) * 6;
      u === -R ? c.moveTo(u, q) : c.lineTo(u, q);
    }
    c.stroke(); c.restore();
  }
  function shape([x, y, r, g, o, gap, ang, s], m) {
    const far = .4 + (s % 3) * .5, px = x * w + Math.sin(time * .16 + s) * 26 - eye.x * 70 * far, py = y * h + Math.cos(time * .13 + s * 2) * 26 - eye.y * 60 * far, pr = r * m * (1 + .035 * beat * Math.sin(time * 2.4 + s));
    const p = blob(px, py, pr, s), k = drain(g).map(v => Math.round(v * (1 - now.dark * .25)));
    c.save(); c.clip(p); c.fillStyle = css(k, o); c.fill(p);
    if (gap) lines(px, py, pr, gap, ang, s, g[0] + g[1] > 270 ? 'rgba(30,14,10,.5)' : css(mix([215, 214, 206], [255, 214, 150], life), .34), now.dark * .5);
    c.restore();
  }
  function siphon(x, y, m) {
    const pull = now.dark * (1 - now.loss), give = now.fresh, power = Math.max(pull, give);
    if (power < .03) return;
    c.lineCap = 'round';
    for (const t of threads) {
      const s = shapes[t.from], sx = (s[0] + Math.cos(t.off * TAU) * s[2] * .5) * w, sy = (s[1] + Math.sin(t.off * TAU) * s[2] * .5) * h;
      const dx = x - sx, dy = y - sy, bx = sx + dx * .5 - dy * t.bend * .5, by = sy + dy * .5 + dx * t.bend * .5;
      let q = (time * t.speed + t.at) % 1; if (give > pull) q = 1 - q;
      c.beginPath();
      for (let i = 0; i <= 9; i++) {
        const k = Math.max(0, Math.min(1, q - .3 + i * .3 / 9)), a = (1 - k) * (1 - k), b = 2 * k * (1 - k), e = k * k, wob = Math.sin(k * 9 + time * 2 + t.at * 20) * 7 * (1 - k);
        const px = a * sx + b * bx + e * x + wob, py = a * sy + b * by + e * y + wob; i ? c.lineTo(px, py) : c.moveTo(px, py);
      }
      c.lineWidth = 1.2 + 4.2 * Math.sin(Math.PI * q) * power; c.strokeStyle = css(mix(s[3], [255, 196, 96], .45), .9 * power * Math.min(1, 5 * q, 5 * (1 - q) + .25)); c.stroke();
    }
  }
  function draw() {
    if (!w) return;
    const m = Math.max(Math.min(w, h) * 1.05, Math.sqrt(w * h) * .8);
    life = 1 - now.dark * (1 - now.fresh); const ground = css(mix([176, 174, 168], GROUND, life)); c.fillStyle = ground; c.fillRect(0, 0, w, h);
    lines(w / 2, h / 2, Math.max(w, h) * .6, 11, .35, 0, 'rgba(20,20,18,.20)');
    shapes.forEach(s => shape(s, m));
    const x = w * (w < 820 ? .53 : heart[0]), y = h * heart[1], r = m * (.05 + .27 * now.dark);
    siphon(x, y, m);
    if (now.dark > .01) {
      const p = blob(x, y, r, 2.2, now.dark);
      c.save(); c.clip(p); c.fillStyle = '#050505'; c.fill(p);
      lines(x, y, r, 6, 1 + time * .02, 4, 'rgba(228,227,221,.32)', 1);
      if (now.loss > 0) { // moth holes, down to bare paper
        c.fillStyle = ground;
        for (const o of holes) {
          const k = Math.max(0, Math.min(1, (now.loss - o.at) / .38));
          if (k) c.fill(blob(x + Math.cos(o.a) * o.d * r * 1.15, y + Math.sin(o.a) * o.d * r * 1.15, r * o.r * 1.9 * k, o.s, .5));
        }
        if (now.loss > .97) c.fillRect(0, 0, w, h);
      }
      c.restore();
    }
    if (now.fresh > .01) {
      const p = blob(x, y, m * .27 * now.fresh, 5.1);
      c.save(); c.clip(p); c.fillStyle = '#e3ab3d'; c.fill(p);
      lines(x, y, m * .3, 9, .2, 1, 'rgba(110,31,43,.7)'); c.restore();
    }
    c.fillStyle = grain; c.fillRect(0, 0, w, h);
  }
  function frame(t) {
    requestAnimationFrame(frame);
    if (!seen || t - last < (beat && now.dark < .02 && now.fresh < .02 ? 110 : 42)) return; // leave the processor to the model
    const dt = Math.min(.1, (t - last) / 1000); last = t; time += dt * pace; pace += ((beat ? 2.6 : 1) - pace) * .05; eye.x += (eye.tx - eye.x) * .08; eye.y += (eye.ty - eye.y) * .08;
    for (const k in now) now[k] += Math.max(-dt * .55, Math.min(dt * .55, want[k] - now[k]));
    draw();
  }
  function size() {
    const b = canvas.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 1.5);
    w = b.width; h = b.height; canvas.width = w * d; canvas.height = h * d; c.setTransform(d, 0, 0, d, 0, 0); grain = makeGrain(); draw();
  }
  const set = (o, jump) => { Object.assign(want, o); if (jump) Object.assign(now, jump); if (still.matches) { Object.assign(now, want); draw(); } };
  // The shapes shy away from the pointer.
  if (follow && !still.matches) addEventListener('pointermove', e => { eye.tx = e.clientX / innerWidth - .5; eye.ty = e.clientY / innerHeight - .5; }, { passive: true });
  const api = {
    // Alive while a model is thinking. `life` is 1 when well and 0 when drained.
    think(on) { beat = on ? 1 : 0; },
    get life() { return life; },
    calm() { timers.forEach(clearTimeout); set({ dark: 0, loss: 0, fresh: 0 }); },
    rogue() { timers.forEach(clearTimeout); set({ dark: 1, loss: 0, fresh: 0 }, { loss: 0 }); },
    forget() { set({ loss: 1 }); },
    fill() { set({ fresh: 1 }); timers.push(setTimeout(() => set({ dark: 0, loss: 0 }, { dark: 0, loss: 0 }), 2200), setTimeout(() => set({ fresh: 0 }), 6500)); },
    // Driven by scrolling: 0 calm, 1 healed.
    scrub(p) {
      const part = (a, b) => Math.max(0, Math.min(1, (p - a) / (b - a)));
      const o = { dark: part(.02, .32), loss: part(.40, .64), fresh: part(.68, .88) };
      Object.assign(want, o); Object.assign(now, o); if (still.matches) draw(); return o;
    },
    heal() { api.forget(); timers.push(setTimeout(api.fill, 1700)); },
  };
  const box = new ResizeObserver(size); box.observe(canvas);
  const view = new IntersectionObserver(e => seen = e[0].isIntersecting); view.observe(canvas);
  if (still.matches) { Object.assign(now, { dark: 1, loss: .45 }); Object.assign(want, now); }
  else requestAnimationFrame(frame);
  if (start != null) api.scrub(start);
  if (auto && !still.matches) {
    const loop = () => { onphase('rogue'); api.rogue(); setTimeout(() => { onphase('forget'); api.heal(); }, 5200); setTimeout(loop, 16500); };
    setTimeout(loop, 1800);
  }
  return api;
}

// Letters drop out in no order, leaving their gaps, then the new line comes back the same way.
function forget(el, next, done = () => {}) {
  const old = el.textContent;
  if (still.matches) { el.textContent = next; return done(); }
  const spell = (text, hidden) => {
    el.setAttribute('aria-label', text); el.replaceChildren(...[...text].map(ch => { const s = document.createElement('span'); s.textContent = ch; s.ariaHidden = true; if (hidden) s.className = 'lost'; return s; }));
    return [...el.children].sort(() => Math.random() - .5);
  };
  const play = (list, lose, then) => { const per = Math.max(1, Math.ceil(list.length / 45)); const t = setInterval(() => { list.splice(0, per).forEach(s => s.classList.toggle('lost', lose)); if (!list.length) { clearInterval(t); then(); } }, 26); };
  play(spell(old, false), true, () => setTimeout(() => {
    if (!next) { el.textContent = ''; return done(); }
    play(spell(next, true), false, () => { el.removeAttribute('aria-label'); el.textContent = next; done(); });
  }, 350));
}
