// Old prints, redrawn live as moving contour lines. Each scene does to the figure what mide does to a thought.
function Engrave(canvas, plates) {
  const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false }); if (!gl) throw Error('no webgl2');
  const vs = `#version 300 es
  in vec2 a;void main(){gl_Position=vec4(a,0.,1.);}`;
  const fs = `#version 300 es
  precision highp float;out vec4 o;uniform sampler2D A,B;uniform vec2 res,at,eye;uniform float t,p,on,px,asA,asB,size,wide,beat;uniform int mode;
  float h(vec2 q){q=fract(q*vec2(123.34,456.21));q+=dot(q,q+45.32);return fract(q.x*q.y);}
  float n(vec2 q){vec2 i=floor(q),f=fract(q);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
  float fbm(vec2 q){return n(q)*.55+n(q*2.1+7.)*.28+n(q*4.3+3.)*.17;}
  float S(float a,float b,float x){return smoothstep(a,b,x);}
  // the plate, fading into the dark at its edges so that no frame is ever seen
  float ink(sampler2D T,vec2 u,float g,float lod){vec2 e=min(u,1.-u);float m=S(0.,.16,e.x+(n(u*7.)-.5)*.07)*S(0.,.13,e.y+(n(u*7.+9.)-.5)*.07)*S(.62,.36,length((u-.5)*vec2(1.,.92))+(n(u*4.+2.)-.5)*.10);return pow(textureLod(T,clamp(u,.002,.998),lod).r,g)*m;}
  vec2 on_(vec2 f,vec2 c,float s,float as){vec2 q=(f-at*res)/(res.y*s);return c+vec2(q.x/as,-q.y);}
  void main(){
    vec2 f=gl_FragCoord.xy,q=(f-at*res)/res.y;float L=0.,F=0.,dim=1.,hot=0.,bend=1.;
    vec2 sway=vec2(sin(t*.23),cos(t*.19))*.006+eye*.012;q+=sway;f+=sway*res.y;
    float w=fbm(q*2.6+vec2(0.,t*.035)),breath=1.+.012*sin(t*.55);
    if(mode==0){ // a face tears open. A calmer one grows out of the hole
      vec2 a=on_(f,vec2(.42,.50),size*breath,asA),b=on_(f,vec2(.53,.44),size*1.2*breath,asB);
      float d=length(q*vec2(1.12,1.)-vec2(-.01,.02))+(fbm(q*5.+t*.05)-.5)*.20,hole=S(.10,.36,p)*.25,grow=S(.46,.92,p)*1.35,R=max(hole,grow),rim=exp(-abs(d-R)*22.)*step(.004,R);
      a+=normalize(q+1e-4)*vec2(-1.,1.)*rim*.055*(.6+.4*sin(t*2.+d*60.));a.y-=rim*.05*S(.1,.4,p);
      float x=ink(A,a,1.25,0.),y=ink(B,b,2.3,0.)*S(.40,.62,p)*1.15,in_=S(R+.012,R-.03,d);L=mix(x,y,in_);F=mix(ink(A,a,1.2,4.),ink(B,b,2.,4.),in_);L+=rim*.10*step(.02,p)*(1.-S(.85,1.,p));
    }else if(mode==1){ // the eye drifts up, sees you, and comes closer
      float z=mix(.95,5.2,pow(S(.10,1.,p),2.2));vec2 c=mix(vec2(.5,.47),vec2(.505,.268),S(.0,.6,p));vec2 a=on_(f,c+vec2(0.,.010*sin(t*.5)),size*z,asA);
      vec2 iris=a-vec2(.505,.215);a+=eye*vec2(-.010,.008)*exp(-dot(iris*vec2(asA,1.),iris*vec2(asA,1.))*160.);
      L=ink(A,a,1.9,0.);F=ink(A,a,1.7,4.);dim=.92;
    }else if(mode==2){ // follow the thread from the hand to whoever is pulling it
      vec2 c=p<.4?mix(vec2(.23,.80),vec2(.30,.60),S(.05,.4,p)):mix(vec2(.30,.60),vec2(.53,.30),S(.4,.78,p));vec2 a=on_(f,mix(c,vec2(.46,.48),.45+.45*S(.7,1.,p)),size*mix(1.75,1.12,S(.55,1.,p)),asA);
      float r=length((a-c)*vec2(asA,1.)),R=mix(.10,.62,S(.70,1.,p));dim=.06+1.25*S(R+.10,R*.25,r+(w-.5)*.05);L=ink(A,a,.95,0.);F=ink(A,a,1.,4.);
      vec2 g=a-c;hot=exp(-dot(g*vec2(asA,1.),g*vec2(asA,1.))*3200.)*(1.-S(.75,.95,p))*.8;
    }else if(mode==3){ // the bogeyman is lifted out of the etching. The family stays
      vec2 a=on_(f,vec2(.52,.55),size*1.08*breath,asA);float k=S(.30,.80,p),m=fbm(a*vec2(9.,7.)+3.);vec2 v=a+vec2((m-.5)*.34*k,k*k*.30*(.4+m));
      float bare=ink(B,a,.95,0.),him=ink(A,v,.95,0.)-ink(B,v,.95,0.);float stay=1.-S(m*.8,m*.8+.22,k);L=clamp(bare+him*stay,0.,1.);
      F=ink(B,a,1.,4.)+(ink(A,v,1.,4.)-ink(B,v,1.,4.))*stay;L*=mix(1.,1.25,k);
    }else if(mode==4){ // every attack shakes him. In the end nothing does
      float calm=1.-S(.45,.92,p),b=fract(t*.62),hit=exp(-b*4.5)*calm;vec2 a=on_(f,vec2(.52,.60),size*1.25*(1.+hit*.035),asA);vec2 m=a-vec2(.51,.58);float r=length(m*vec2(asA,1.));
      a+=normalize(m+1e-4)*sin(r*46.-b*24.)*.013*hit;a.x+=(n(vec2(a.y*26.,floor(t*22.)))-.5)*.030*hit+sin(a.y*20.+t*1.4)*.0035*calm;
      float mm=ink(A,a,1.,0.);L=mm*mix(.80,.42,S(.18,.62,r))*mix(1.,.75,1.-calm);F=ink(A,a,1.,5.)*.6;
    }else if(mode==5){ // three judges, one lamp
      vec2 a=on_(f,vec2(.55,.54),size*.86*breath,asA);vec2 k=vec2(asA,1.);float s1=S(.05,.18,p)*(1.-S(.66,.8,p)*.80),s2=S(.27,.40,p),s3=S(.49,.62,p);
      float l=s1*S(.27,.02,length((a-vec2(.315,.51))*k))+s2*S(.27,.02,length((a-vec2(.545,.44))*k))+s3*S(.27,.02,length((a-vec2(.785,.51))*k));dim=.09+1.35*min(l,1.);L=ink(A,a,1.15,0.);F=ink(A,a,1.1,4.);
    }else{ // a face in the dark that notices you
      vec2 c=mode==6?vec2(.56,.46):mode==7?vec2(.42,.34):vec2(.53,.44);vec2 a=on_(f,c,size*breath,asA);
      if(mode==6){vec2 g=a-vec2(.685,.475);a+=eye*vec2(-.010,.008)*exp(-dot(g,g)*420.);}
      L=ink(A,a,mode==8?2.3:1.12,0.);F=ink(A,a,1.1,4.);dim=mode==7?.95:1.;if(mode==8)bend=S(.30,.86,p);
    }
    // the lines: they bend around the form, and grow thick where there is light
    float gap=(res.x<900.*px?4.6:5.6)*px,s=(f.y+f.x*.30)/gap+F*7.5+(w-.5)*13.+sin(q.x*5.+t*.12)*1.6,e=abs(fract(s)-.5)*2.,aa;
    if(mode==8){ // one line, then many, then a face
      vec2 z=gl_FragCoord.xy/res,m=(z-(eye*.5+.5))*vec2(res.x/res.y,1.);float mid=.51,from=length((z-vec2(.5,.16))*vec2(res.x/res.y,1.)),wave=exp(-pow((from-beat*.62)*5.,2.))*exp(-beat*.65);
      s=(gl_FragCoord.y-mid*res.y)/gap+.5+bend*(F*8.+(w-.5)*9.+sin(q.x*5.+t*.12)*1.2)+wave*3.4*S(.2,.5,p)+1.6*exp(-dot(m,m)*26.)*S(.25,.5,p);e=abs(fract(s)-.5)*2.;hot=wave;
    }
    aa=fwidth(s)*1.35;L=clamp(L*dim,0.,1.);if(mode<6||mode==7){vec2 z=gl_FragCoord.xy/res;float quiet=res.x>res.y?S(.24,.50,z.x+z.y*.10):S(.36,.52,z.y);L*=mix(.10,1.,quiet);}if(mode==8)L*=mix(.06,1.,S(.24,.50,gl_FragCoord.y/res.y));
    float W=clamp(L*1.02,0.,.97),line=S(W+aa,W-aa,e)*step(.015,L),v=L*.40+line*(.16+.62*L)+hot;v+=(h(f+fract(t))-.5)*.05*S(.0,.2,L);if(mode==8){
      vec2 z=gl_FragCoord.xy/res;float row=abs(z.y-.51),first=S(1.1*gap/res.y,.2*gap/res.y,row),R=pow(S(.17,.62,p),1.8)*.62,seen=S(R+.004,R-.03,row),drawn=S(0.,.03,.62*S(0.,.17,p)-abs(z.x-.5));
      float thin=S(.13+aa,.13-aa,e)*(.16+.30*(1.-bend))*S(.62,.30,abs(z.x-.5))*(1.-bend*.72)*mix(.35,1.,S(.10,.40,z.y));v=v-hot+max(seen*thin,0.)+hot*line*1.25;v*=max(seen,.0);v=max(v,first*drawn*(1.-S(.35,.6,p))*S(.5,.2,abs(z.x-.5)));
    }
    v=clamp(v,0.,1.)*on;
    float veil=clamp(max(S(.0,.10,L+F*.8),.0),0.,1.)*on;
    // away from the text, the plate keeps its own darkness. Over the pattern it only covers where it has something to show
    o=vec4(vec3(.925,.918,.890)*v,max(v,wide*on*veil));
  }`;
  const make = (k, s) => { const x = gl.createShader(k); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x)); return x; };
  const P = gl.createProgram(); gl.attachShader(P, make(gl.VERTEX_SHADER, vs)); gl.attachShader(P, make(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(P); if (!gl.getProgramParameter(P, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(P)); gl.useProgram(P);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.bindAttribLocation(P, 0, 'a'); gl.vertexAttribPointer(gl.getAttribLocation(P, 'a'), 2, gl.FLOAT, false, 0, 0);
  const U = {}; for (const n of ['A', 'B', 'res', 'at', 'eye', 't', 'p', 'on', 'px', 'asA', 'asB', 'size', 'wide', 'beat', 'mode']) U[n] = gl.getUniformLocation(P, n); gl.uniform1i(U.A, 0); gl.uniform1i(U.B, 1);
  const kept = {};
  const plate = name => {
    if (kept[name]) return kept[name]; const k = kept[name] = { ready: false, as: 1 }, i = new Image;
    const up = () => { if (!i.width) return; const T = k.tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, T); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, i); gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); k.as = i.width / i.height; k.ready = true; };
    // decoded away from the page's own thread, so that no scroll has to wait for it
    i.src = plates[name]; i.decode().then(up, up); return k;
  };
  let want = { mode: 6, a: 'mystery', p: 0, on: 0, x: .7, y: .5, size: 1, wide: 0 }, now = null, p = 0, on = 0, last = 0, time = 0, ex = 0, ey = 0, beat = 99, mx = 0, my = 0, clear = true, fine = matchMedia('(pointer: coarse)').matches ? .8 : 1, slow = 0, line = []; const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  addEventListener('pointermove', e => { mx = e.clientX / innerWidth * 2 - 1; my = 1 - e.clientY / innerHeight * 2; }, { passive: true });
  function frame(ms) {
    requestAnimationFrame(frame); const dt = Math.min(.05, (ms - last) / 1000); if (dt < .015) return; const took = ms - last; last = ms; if (!still) time += dt; beat += dt;
    if (!clear && took < 400) { slow = slow * .95 + took * .05; if (slow > 34 && fine > .5) { fine = Math.max(.5, fine * .8); slow = 16; } } // a slow computer gets fewer pixels, not fewer frames
    if (!now || (now.mode != want.mode && on < .02)) { now = { ...want }; p = want.p; } else if (now.mode == want.mode) now = { ...want };
    const goal = now.mode == want.mode ? want.on : 0, A = plate(now.a), B = now.b ? plate(now.b) : A, ready = A.ready && B.ready;
    on += ((ready ? goal : 0) - on) * Math.min(1, dt * 5); p += (now.p - p) * Math.min(1, dt * 5); ex += (mx - ex) * dt * 2.5; ey += (my - ey) * dt * 2.5;
    if (on < .004 || !ready) { if (!clear) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); clear = true; } return; } clear = false;
    const d = Math.min(devicePixelRatio || 1, 1.5) * fine, w = Math.round(canvas.clientWidth * d), h = Math.round(canvas.clientHeight * d); if (canvas.width != w || canvas.height != h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, A.tex); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, B.tex);
    gl.uniform2f(U.res, w, h); gl.uniform2f(U.at, now.x, 1 - now.y); gl.uniform2f(U.eye, still ? 0 : ex, still ? 0 : ey); gl.uniform1f(U.t, time); gl.uniform1f(U.p, p); gl.uniform1f(U.on, on); gl.uniform1f(U.px, d); gl.uniform1f(U.asA, A.as); gl.uniform1f(U.asB, B.as); gl.uniform1f(U.size, now.size); gl.uniform1f(U.wide, now.wide); gl.uniform1f(U.beat, Math.min(beat, 99)); gl.uniform1i(U.mode, now.mode);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  requestAnimationFrame(frame);
  return { beat() { if (!still) beat = 0; }, go(o) { want = { wide: 0, ...o }; }, load(names) { names.forEach(plate); },
    // bring the pictures in one by one while nothing is happening, so none has to be fetched mid-scroll
    ahead(names, calm) { line = [...names]; const next = () => { if (!line.length) return; if (calm()) plate(line.shift()); setTimeout(next, 700); }; setTimeout(next, 900); } };
}
