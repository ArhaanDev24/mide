// The mide pattern: overlapping shapes filled with fine contour lines, drifting slowly in the dark.
function Pattern(canvas, { fps = 33, careful = false } = {}) {  // careful: never draw on the processor, which a model may need
  try { return PatternGL(canvas, fps, careful); } catch (e) { console.warn(e); const c = canvas.cloneNode(); canvas.replaceWith(c); return PatternFlat(c); }
}
// x, y, radius (shares of the screen), grey, line spacing, line angle, seed, depth, opacity
const SHAPES = {
  wide: [[.16, .02, .34, 58, 9, .1, 1, .6, .9], [.50, -.04, .28, 44, 8, 1.4, 3, .5, .93], [1.02, .20, .40, 92, 10, .5, 2, 1, .9], [.00, .40, .26, 128, 8, .2, 4, 1.2, .8], [.56, .98, .30, 150, 8, 1.7, 8, 1.3, .8], [.30, 1.06, .34, 70, 9, .9, 6, .9, .92], [1.0, .98, .30, 24, 10, .3, 7, .5, .95],
    [.735, .50, .43, 9, 10, 2.1, 5, .7, .985], [.23, .55, .50, 10, 11, .35, 9, .35, .985]],
  tall: [[.1, .02, .4, 58, 9, .1, 1, .6, .9], [.95, .06, .4, 100, 9, 1.4, 3, .5, .93], [0, .45, .4, 130, 8, .2, 4, 1.2, .85], [1, .5, .4, 80, 10, .5, 2, 1, .9], [.55, .27, .52, 9, 10, 2.1, 5, .7, .985], [.42, .78, .92, 10, 11, .35, 9, .35, .985]],
};

// Drawn by the graphics chip, so it costs the page nothing while someone scrolls.
function PatternGL(canvas, fps, careful) {
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'low-power' }); if (!gl) throw Error('no webgl2');
  if (careful) { const i = gl.getExtension('WEBGL_debug_renderer_info'); if (/swiftshader|llvmpipe|software|basic render/i.test(i ? gl.getParameter(i.UNMASKED_RENDERER_WEBGL) : '')) throw Error('no graphics chip'); }
  const fs = `#version 300 es
  precision highp float;out vec4 o;uniform vec2 res,eye;uniform float t,dark,px;uniform int count;uniform vec4 A[9],B[9];
  float h(vec2 q){q=fract(q*vec2(123.34,456.21));q+=dot(q,q+45.32);return fract(q.x*q.y);}
  float sh(float g){return mix(g,min(g,34.)*.55,dark);}
  float line(vec2 p,float gap,float an,float s){float c=cos(an),d=sin(an);p=vec2(c*p.x+d*p.y,-d*p.x+c*p.y);float v=p.y-sin(p.x*.013+p.y*.011+s+t*.12)*18.-sin(p.x*.033-p.y*.02+s*2.)*5.;v/=gap;float e=abs(fract(v)-.5),w=fwidth(v);return 1.-smoothstep(.5/gap-w*.35,.5/gap+w*.75,e);}
  void main(){
    vec2 f=vec2(gl_FragCoord.x,res.y-gl_FragCoord.y)/px,R=res/px;float m=max(min(R.x,R.y)*1.05,sqrt(R.x*R.y)*.82);
    float back=sh(208.);vec3 c=vec3(back,back-2.*(1.-dark),back-10.*(1.-dark))/255.;c=mix(c,mix(vec3(.07,.07,.063),vec3(.86,.85,.82),step(.5,dark)),line(f-R*.5,9.,.35,0.)*mix(.34,.06,dark));
    for(int i=0;i<count;i++){vec4 a=A[i],b=B[i];float s=b.z,far=b.w,r=a.z*m;vec2 at=vec2(a.x*R.x+sin(t*.09+s)*22.-eye.x*46.*far,a.y*R.y+cos(t*.07+s*2.)*22.-eye.y*38.*far),d=f-at;float n=atan(d.y,d.x),k=1.+.22*sin(2.*n+s+t*.10)+.15*sin(3.*n-s*1.7+t*.08)+.05*sin(5.*n+s*3.);
      float in_=1.-smoothstep(-.8,.8,length(d)-r*k);if(in_<=0.)continue;float g=sh(a.w);vec3 q=vec3(g,g,g-2.)/255.;
      q=g>110.?mix(q,vec3(.06,.06,.055),line(d,b.x,b.y,s)*.5):mix(q,vec3(.886,.878,.839),line(d,b.x,b.y,s)*(g<14.?.085:.12+g/330.));c=mix(c,q,in_*(a.w>120.?.82:.95));}
    c+=(h(floor(f*px))-.5)*.055;o=vec4(c,1.);
  }`;
  const make = (k, s) => { const x = gl.createShader(k); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x)); return x; };
  const P = gl.createProgram(); gl.attachShader(P, make(gl.VERTEX_SHADER, '#version 300 es\nin vec2 a;void main(){gl_Position=vec4(a,0.,1.);}')); gl.attachShader(P, make(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(P); if (!gl.getProgramParameter(P, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(P)); gl.useProgram(P);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const l = gl.getAttribLocation(P, 'a'); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0);
  const U = n => gl.getUniformLocation(P, n), u = Object.fromEntries(['res', 'eye', 't', 'dark', 'px', 'count', 'A', 'B'].map(n => [n, U(n)]));
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches; let w = 0, h = 0, d = 1, time = 4, last = 0, dark = 0, want = 0, on = true, ex = 0, ey = 0, tx = 0, ty = 0;
  addEventListener('pointermove', e => { if (e.pointerType == 'mouse') { tx = e.clientX / innerWidth - .5; ty = e.clientY / innerHeight - .5; } }, { passive: true });
  function draw() { gl.uniform2f(u.res, w, h); gl.uniform2f(u.eye, ex, ey); gl.uniform1f(u.t, time); gl.uniform1f(u.dark, dark); gl.uniform1f(u.px, d); gl.drawArrays(gl.TRIANGLES, 0, 3); }
  function size() { d = Math.min(devicePixelRatio || 1, 1.5); const a = Math.round(canvas.clientWidth * d), b = Math.round(canvas.clientHeight * d); if (!a || (a == w && b == h)) return; w = canvas.width = a; h = canvas.height = b; gl.viewport(0, 0, w, h);
    const S = SHAPES[a / d < 860 ? 'tall' : 'wide']; gl.uniform1i(u.count, S.length); gl.uniform4fv(u.A, S.flatMap(s => s.slice(0, 4))); gl.uniform4fv(u.B, S.flatMap(s => s.slice(4, 8))); draw(); }
  function frame(ms) { requestAnimationFrame(frame); if (!on || ms - last < 1000 / fps || canvas.dataset.rest) return; const dt = Math.min(.1, (ms - last) / 1000); last = ms; time += dt; dark += (want - dark) * Math.min(1, dt * 1.6); ex += (tx - ex) * dt * 1.6; ey += (ty - ey) * dt * 1.6; draw(); }
  new ResizeObserver(size).observe(canvas); size(); if (!still) requestAnimationFrame(frame);
  return { night(k) { want = k; if (still) { dark = k; draw(); } }, show(k) { on = k; } };
}

// Without 3D: the same picture, drawn once and left still.
function PatternFlat(canvas) {
  const c = canvas.getContext('2d'), TAU = Math.PI * 2, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const { wide, tall } = SHAPES;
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
  const box = new ResizeObserver(size); box.observe(canvas); size();   return { night(k) { if (dark != k) { dark = k; draw(); } }, show() {}, flat: true };
}
