"""How the prints in site/art were prepared. Needs the museum scans beside it, and numpy and Pillow."""
import numpy as np
from PIL import Image,ImageFilter
out="site/art/";rng=np.random.default_rng(3)
# Goya without the bogeyman: fill his place with the etching's own grain, sky above and ground below
b=np.asarray(Image.open("bogey.png")).astype(float);H,W=b.shape;gone=b.copy()
sky=b[int(.03*H):int(.24*H),int(.05*W):int(.95*W)];gr=b[int(.84*H):int(.985*H),int(.30*W):int(.50*W)]
def tex(src,h,w,s=46):
    o=np.zeros((h,w));n=np.zeros((h,w));win=np.outer(np.hanning(s+2)[1:-1],np.hanning(s+2)[1:-1])+1e-4
    for y in range(-s//2,h,s//2):
        for x in range(-s//2,w,s//2):
            a,c=rng.integers(0,src.shape[0]-s),rng.integers(0,src.shape[1]-s);y0,x0=max(y,0),max(x,0);y1,x1=min(y+s,h),min(x+s,w)
            if y1<=y0 or x1<=x0: continue
            sl=(slice(y0-y,y1-y),slice(x0-x,x1-x));o[y0:y1,x0:x1]+=(src[a:a+s,c:c+s]*win)[sl];n[y0:y1,x0:x1]+=win[sl]
    m=o/n;return (m-m.mean())*(src.std()/max(m.std(),1))+src.mean()
top,bot=tex(sky,H,W),tex(gr,H,W);yy,xx=np.mgrid[0:H,0:W];Y,X=yy/H,xx/W
hz=np.clip((Y-.70)/.14,0,1);fill=top*(1-.30*hz)
from PIL import ImageDraw
m=Image.new("L",(W,H),0);ImageDraw.Draw(m).polygon([(int(x*W),int(y*H)) for x,y in [(.50,.36),(.58,.25),(.72,.235),(.84,.30),(.93,.52),(1,.74),(1,1),(.60,1),(.585,.93),(.49,.90),(.50,.62),(.40,.61),(.395,.53),(.49,.50)]],fill=255)
m=np.asarray(m.filter(ImageFilter.GaussianBlur(11)))/255.;gone=b*(1-m)+fill*m
Image.fromarray(np.clip(gone,0,255).astype("uint8")).save("gone.png")
for n in ("souls","closed","eye","spin","bogey","gone","scream","judges","mystery","larvae"):
    i=Image.open(n+".png").convert("L");i.save(out+n+".jpg",quality=80,optimize=True,progressive=True)
o=Image.new("L",(1000,700));o.paste(Image.open("bogey.png").resize((499,700)),(0,0));o.paste(Image.open("gone.png").resize((499,700)),(501,0));o.save("g.png")
