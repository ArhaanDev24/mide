// The mide mark in three dimensions: smoke kept inside a glass sphere, inside a ring. Plain WebGL, no library.
function Orb(canvas) {
  const gl = canvas.getContext('webgl', { premultipliedAlpha: true, alpha: true, antialias: false }); if (!gl) return null;
  const vs = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}', fs = `
precision highp float; uniform vec2 res; uniform vec4 orb; uniform float t, stir, shown; uniform vec2 tilt, lamp; uniform vec3 poke, wave;
float h(vec3 p){p=fract(p*.3183099+vec3(.1,.2,.3));p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){return n(p)*.53+n(p*2.03+4.1)*.29+n(p*4.1+9.7)*.18;}
mat2 r(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float ring(vec3 p){p.yz*=r(tilt.y);p.xz*=r(tilt.x);return length(vec2(length(p.xy)-1.,p.z))-.0145;}
void main(){
  vec2 u=(gl_FragCoord.xy-orb.xy)/orb.z; float d2=dot(u,u); vec4 o=vec4(0.);
  if(d2>1.7||shown<.004){gl_FragColor=o;return;}
  float halo=smoothstep(1.3,.86,sqrt(d2))*(.5+.5*dot(normalize(u+1e-4),vec2(.62,-.78)));
  o=vec4(vec3(.02,.07,.34)*halo*(.22+.16*stir),halo*.06);
  const float R=.925; float zf=d2<R*R?sqrt(R*R-d2):0.;
  // the ring, in front of or behind the glass
  float px=1.6/orb.z,z=1.15,near=9.,hit=0.,zz=0.; vec3 p=vec3(0.),pp; for(int i=0;i<34;i++){pp=vec3(u,z);float d=ring(pp);if(d<near){near=d;p=pp;zz=z;}if(d<.0008)break;z-=max(d,.0008);if(z<-1.15)break;}hit=1.-smoothstep(0.,px,near);z=zz;
  vec3 metal=vec3(0.); if(hit>.01){vec2 e=vec2(.002,0.);vec3 m=normalize(vec3(ring(p+e.xyy)-ring(p-e.xyy),ring(p+e.yxy)-ring(p-e.yxy),ring(p+e.yyx)-ring(p-e.yyx)));float l=max(dot(m,normalize(vec3(-.5,.75,.6))),0.);metal=vec3(.74,.73,.71)*(.20+.62*l)+pow(max(reflect(-normalize(vec3(-.5,.75,.6)),m).z,0.),26.)*.22+vec3(.04,.11,.40)*max(dot(m,vec3(.4,-.85,.1)),0.)*(.5+stir);}
  if(z<0.)o=mix(o,vec4(metal,1.),hit);
  if(zf>0.){
    vec3 c=vec3(0.);float a=0.,st=2.*zf/26.;vec3 dir=normalize(vec3(.60,-.74,.22));
    float j=h(vec3(gl_FragCoord.xy,1.))*st;
    for(int i=0;i<26;i++){vec3 q=vec3(u,zf-j-st*float(i));float len=length(q),side=dot(q,dir);
      vec2 dd=q.xy-poke.xy;float near2=exp(-dot(dd,dd)*4.5)*poke.z;float wd=length(q.xy-wave.xy),ring2=exp(-pow((wd-wave.z*1.5)*7.,2.))*exp(-wave.z*1.9)*step(.0001,wave.z);vec3 s=q;s.xy+=vec2(-dd.y,dd.x)*near2*1.5+normalize(q.xy-wave.xy+1e-4)*ring2*.42;s.xz*=r(t*.05+tilt.x*.6);vec3 w=s*1.75+vec3(0.,-t*.07,t*.03);float f=fbm(w+1.5*vec3(n(w+3.),n(w+7.),0.));
      float reach=smoothstep(-.30+.1*sin(t*.35)-stir*.42,.62-stir*.26,side+(f-.5)*.75+near2*.85+ring2*.55),wall=smoothstep(.62,.92,len);
      float den=smoothstep(.40,.74,f+wall*.10)*reach*(1.-smoothstep(.905,.925,len));
      if(den>.003){float lit=.35+.75*wall*max(side,0.)+.35*smoothstep(-.4,.8,q.z);vec3 k=mix(vec3(.012,.030,.19),vec3(.070,.185,.66),den)*lit*1.35+vec3(.14,.27,.62)*pow(wall,6.)*max(side,0.)*.22+vec3(.06,.13,.34)*den*(near2*.9+ring2*1.3);float da=1.-exp(-den*st*6.5);c+=k*da*(1.-a);a+=da*(1.-a);if(a>.97)break;}}
    vec3 nn=vec3(u,zf)/R;float fr=pow(1.-zf/R,3.2);
    vec3 g=vec3(.36,.45,.70)*fr*.24+vec3(1.)*pow(max(dot(nn,normalize(vec3(-.48+lamp.x,.60-lamp.y,.64))),0.),70.)*.13+vec3(.7,.8,1.)*pow(max(dot(nn,normalize(vec3(-.40+lamp.x,.52-lamp.y,.75))),0.),7.)*.035+vec3(.2,.45,1.)*pow(max(dot(nn,normalize(vec3(.66,-.62,.40))),0.),22.)*.07;
    float body=max(a,.72),edge=smoothstep(R,R-px*1.5,sqrt(d2));o=mix(o,vec4(o.rgb*(1.-body)+c+g,min(1.,body+(1.-body)*o.a+fr*.3)),edge);
  }
  if(z>=0.)o=mix(o,vec4(metal,1.),hit);
  gl_FragColor=o*shown;
}`;
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s)); return s; };
  const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(pr); gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = {}; for (const k of ['res', 'orb', 't', 'stir', 'shown', 'tilt', 'lamp', 'poke', 'wave']) U[k] = gl.getUniformLocation(pr, k);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches; let q = Math.min(devicePixelRatio || 1, 1.5), time = 8, last = 0, slow = 0, stir = 0;
  const now = { x: 0, y: 0, r: 1, a: 0, spin: 0 }, want = { ...now }, eye = { x: 0, y: 0, tx: 0, ty: 0 }; let first = true;
  // What the visitor does: move near it, press it, drag it, scroll past it.
  const poke = { x: 0, y: 0, z: 0, tx: 0, ty: 0, tz: 0 }, wave = { x: 0, y: 0, z: 0 }; let turn = 0, speed = 0, held = false, px = 0, lastY = scrollY, rush = 0;
  const spot = e => ({ x: (e.clientX - now.x) / now.r, y: -(e.clientY - now.y) / now.r });
  addEventListener('pointermove', e => {
    eye.tx = e.clientX / innerWidth - .5; eye.ty = e.clientY / innerHeight - .5; const s = spot(e), d = Math.hypot(s.x, s.y), k = d > .8 ? .8 / d : 1;
    poke.tx = s.x * k; poke.ty = s.y * k; poke.tz = now.a * Math.max(0, Math.min(1, 1.75 - d)); if (held) { speed += (e.clientX - px) * .0011; px = e.clientX; }
    document.documentElement.style.cursor = held ? 'grabbing' : d < 1 && now.a > .5 && !e.target.closest('a,button,p,h1,h2,pre,img') ? 'grab' : '';
  }, { passive: true });
  addEventListener('pointerdown', e => { const s = spot(e); if (now.a < .3 || Math.hypot(s.x, s.y) > 1.05 || e.target.closest('a,button')) return; wave.x = s.x; wave.y = s.y; wave.z = .001; held = e.pointerType == 'mouse'; px = e.clientX; });
  addEventListener('mousedown', e => { if (held) e.preventDefault(); }); // dragging it must not select the page's text
  addEventListener('pointerup', () => { held = false; }); document.addEventListener('pointerleave', () => { poke.tz = 0; }); addEventListener('pointercancel', () => { poke.tz = 0; });
  addEventListener('scroll', () => { rush = Math.max(-1, Math.min(1, rush + (scrollY - lastY) / 900)); lastY = scrollY; }, { passive: true });
  function draw() {
    const W = Math.round(innerWidth * q), H = Math.round(innerHeight * q); if (canvas.width != W || canvas.height != H) { canvas.width = W; canvas.height = H; }
    // Only the square around the sphere is drawn, which keeps this light.
    const cx = now.x * q, cy = H - now.y * q, R = now.r * q, b = R * 1.31; gl.disable(gl.SCISSOR_TEST); gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); if (now.a < .004) return;
    gl.enable(gl.SCISSOR_TEST); gl.scissor(Math.max(0, cx - b), Math.max(0, cy - b), 2 * b, 2 * b);
    gl.uniform2f(U.res, W, H); gl.uniform4f(U.orb, cx, cy, R, 0); gl.uniform1f(U.t, time); gl.uniform1f(U.stir, stir); gl.uniform1f(U.shown, now.a);
    gl.uniform3f(U.poke, poke.x, poke.y, poke.z); gl.uniform3f(U.wave, wave.x, wave.y, wave.z); gl.uniform2f(U.lamp, eye.x * .55, eye.y * .55);
    gl.uniform2f(U.tilt, turn + eye.x * .62 + Math.sin(time * .23) * .12 + now.spin, rush * .35 + eye.y * .55 + Math.cos(time * .19) * .10); gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function frame(t) {
    requestAnimationFrame(frame); const gap = t - last; if (gap < 15) return; last = t; const dt = Math.min(.06, gap / 1000), k = Math.min(1, dt * 2.6);
    slow = slow * .93 + gap * .07; if (slow > 34 && q > .55) { q *= .86; slow = 20; } // drop detail before dropping frames
    time += dt * (.55 + stir * .3 + poke.z * .35 + Math.abs(rush) * .8); for (const i in now) now[i] += (want[i] - now[i]) * (first ? 1 : k); first = false;
    eye.x += (eye.tx - eye.x) * dt * 1.3; eye.y += (eye.ty - eye.y) * dt * 1.3; stir += (api.stir - stir) * dt * (api.stir > stir ? .8 : 1.0);
    const g = Math.min(1, dt * 3.4); poke.x += (poke.tx - poke.x) * g; poke.y += (poke.ty - poke.y) * g; poke.z += (poke.tz - poke.z) * dt * 2.2;
    turn += speed * dt * 9; speed *= Math.exp(-dt * 1.5); if (!held) turn -= Math.sin(turn) * dt * .5; rush *= Math.exp(-dt * 2.2); if (wave.z > 0) { wave.z += dt; if (wave.z > 3) wave.z = 0; } draw();
  }
  const api = { stir: 0, pulse() { wave.x = .3; wave.y = -.4; wave.z = .001; }, go(o) { Object.assign(want, o); if (still) { Object.assign(now, want); draw(); } } };
  if (!still) requestAnimationFrame(frame); return api;
}
