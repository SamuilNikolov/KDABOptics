"""Deterministic runway-frame surface reconstruction on the original 3DEP facets.

The USGS ortho is a low frequency colour and layout reference. Paint, repairs, joints,
rubber, thresholds and taxi paths are synthetic approximations for imaging tests.
No operational use. A triangle belongs to exactly one tile. No decal depth bias.
"""
from sitegeo import np,ROOT,llh,save_json,read_json
from runway_view import runway_frame
from registration import xy,extent
import cv2
from PIL import Image
from collections import defaultdict

# Taxi geometry shares the circuit's reference frame. Approximate additional crossings
# were picked by hand in the rectified USGS image. OE points are in ground metres.
# axis start, tile count, lateral limits, parallel taxi lane, taxi inset, strip halfwidth
SPECS={'07L':(-153.,6,-201.,59.,154.,(170,3180),22.86),
       '07R':(-75.,2,-96.,27.,69.,(23,949),15.24)}
STEP=580.
PITCH=.15625
N=4096
GLYPHS={
 '2':[[(0,1),(1,1),(1,.58),(0,.40),(0,0),(1,0)]],
 '5':[[(1,1),(0,1),(0,.54),(1,.54),(1,0),(0,0)]],
 '7':[[(0,1),(1,1),(.24,0)]],
 'L':[[(0,1),(0,0),(1,0)]],
 'R':[[(0,0),(0,1),(1,1),(1,.52),(0,.52)],[(.30,.52),(1,0)]]}

def path(rw):
    # Match the synthetic taxi return centre on straight and eased portions.
    from flight import quarter
    _,_,_,_,w,(a,b),_=SPECS[rw]
    radius=44 if rw=='07L' else 15
    r=radius/quarter.x[-1]
    turns=[]
    for i,org in enumerate([(b-radius,0),(b,-w+radius),(a+radius,-w),(a,-radius)]):
        phi=-np.pi/2*i
        m=np.array([[np.cos(phi),np.sin(phi)],[-np.sin(phi),np.cos(phi)]])
        turns.extend(np.stack((quarter.x[::64],quarter.y[::64]),1)@m*r+org)
    return np.array(turns)

def source(rgb,rw,x0,y0,h):
    p,f,r,_=runway_frame(rw)
    corners=np.float32([[0,0],[N,0],[N,h],[0,h]])
    loc=p+np.stack((x0+(corners[:,0]+.5)*PITCH,y0+(corners[:,1]+.5)*PITCH),1)@np.stack((f,r))
    uv=xy(llh(np.column_stack((loc,np.zeros(4)))),extent)
    return cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(np.float32(uv),corners),(N,h),flags=cv2.INTER_CUBIC)

def texture(rgb,rw,j,field=None):
    lo,_,ymin,ymax,w,(a,b),half=SPECS[rw]
    L=runway_frame(rw)[-1]
    jet=rw=='07L'
    h=2048 if jet else 1024
    x0=lo+j*STEP-(N*PITCH-STEP)/2
    y0=(ymin+ymax-h*PITCH)/2
    img=source(rgb,rw,x0,y0,h)
    if field:
        p,f,r,_=runway_frame(rw)
        field.sample(img,p+(x0+.5*PITCH)*f+(y0+.5*PITCH)*r,f*PITCH,r*PITCH)
    base=img.copy()
    X=x0+PITCH*(np.arange(N,dtype='f')[None,:]+.5)
    Y=y0+PITCH*(np.arange(h,dtype='f')[:,None]+.5)
    rng=np.random.default_rng(1768+int(jet)*770)
    # Adjacent tiles use the same deterministic grain in their shared margins.
    def grain(pixels):
        z=rng.standard_normal((h//pixels,N//pixels),dtype=np.float32)
        return np.roll(cv2.resize(z,(N,h),interpolation=cv2.INTER_CUBIC),-round(j*STEP/PITCH),axis=1)
    gravel=grain(1)*6.5+grain(3)*3.3+grain(12)*2.1+grain(36)*2.
    road=np.zeros((h,N),np.uint8)
    paint=np.zeros_like(road)
    def coords(points):
        return np.rint(((np.asarray(points)-[x0,y0])/PITCH-.5)*16).astype(np.int32)
    def line(canvas,points,width,value):
        cv2.polylines(canvas,[coords(points)],False,value,max(1,round(width/PITCH)),cv2.LINE_AA,4)
    def rect(canvas,x1,x2,y1,y2,value):
        p,q=coords([(x1,y1),(x2,y2)])
        cv2.rectangle(canvas,p,q,value,-1,cv2.LINE_AA,4)
    # Paved taxi shoulders and junctions. Preserve colour and unmodelled turnoffs.
    taxi=path(rw)
    lane=22.9 if jet else 10.7
    links=[281,930,1040,1449,1729,2584,2921,3045] if jet else [215,557,807,883]
    for k in links:
        line(road,[(k,-w),(k,1)],lane,214)
        line(paint,[(k,-w),(k,-half-1)],.42,100)
        line(paint,[(k,-w),(k,-half-1)],.16,255)
    line(road,taxi,lane,255)
    line(paint,taxi,.47,100)
    line(paint,taxi,.16,255)
    # Recreate synthetic hold bars and centreline contrast outline.
    for k in [a,b,*links]:
        y=-w*.62
        for offset in [-.9,-.3,.3,.9]:
            for n in np.arange(-lane/2,lane/2-.7,1.56):
                rect(paint,k+n,k+n+(1.56 if offset<0 else .84),y+offset-.065,y+offset+.065,255)
    run=np.zeros_like(road)
    rect(run,0,L,-half,half,255)
    # Remove indistinct paint and ghosting in runway and taxi projections.
    lum=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY).astype('f')
    low=cv2.GaussianBlur(lum,(0,0),10)
    np.clip(low,100,190,out=low)
    th=road.astype('f')/255
    mix=th*.89
    def tint(z,base,alpha):
        for c,bias in enumerate(base):
            img[:,:,c]=np.clip(img[:,:,c]*(1-alpha)+(z+bias)*alpha,0,255)
    tint(123+(low-150)*.45+gravel,[-2,1,4],mix)
    tint(58,[0,1,2],(paint.astype('f')/100).clip(0,1)*.76)
    tint(208+gravel,[-163,-22,32],((paint.astype('f')-100)/155).clip(0,1)*.94)
    paint.fill(0)
    if jet:
        pad=np.zeros_like(run)
        for end,d,length in [(0,-1,121.92),(L,1,60.96)]:
            rect(pad,end,end+d*length,-30.48,30.48,255)
            for x in np.arange(2,length-18,30.48):
                line(paint,[(end+d*(x+22),-27),(end+d*x,0),(end+d*(x+22),27)],1.25,255)
        tint(88+gravel,[3,0,1],pad.astype('f')/255)
        tint(184+gravel,[-132,1,40],paint.astype('f')/255)
        paint.fill(0)
    yabs=np.abs(Y)
    # Asphalt paving ribbons, accumulated dust, concrete keel and individual slab joints.
    strips=np.floor(Y/3.81).astype(int)
    value=(128 if jet else 117)+.34*(low-149)+gravel+3.5*np.sin(strips*47.1)
    value-=np.where(np.mod(Y,3.81)<.16,12,0)
    if jet:
        keel=(X<701.04)&(yabs<7.62)
        joints=(np.mod(X,5.08)<.155)|(np.mod(Y,3.81)<.158)
        value+=keel*(24+4.*np.cos(np.floor(X/5.08)*23+strips*17)-joints*23)
    # Centreline interrupted between the opposing painted identifiers.
    start=.3048*690 if jet else 0.
    first=start+(122 if jet else 81)
    last=L-(122 if jet else 81)
    dash=(last-first)/(round((last-first)/60.96)-.6)
    for x in np.arange(first,last-.1,dash):
        width=.45 if jet else .21
        rect(paint,x,min(x+.6*dash,last),-width,width,255)
    # No white edge lines across modelled exits.
    if jet:
        for sign in [-1,1]:
            rect(paint,0,L,sign*(half-.88),sign*(half-.09),255)
        for k in [a,b,*links,2720,2114,2292]:
            rect(paint,k-15,k+15,-half-1,-half+1,0)
        for k in [930,1040,1449,1729,2584,2720,2921,3045]:
            rect(paint,k-15,k+15,half-1,half+1,0)
        for x in (19,80,141):
            line(paint,[(x,0),(x+22,0)],.45,255)
            line(paint,[(x+16,-1.25),(x+22,0),(x+16,1.25)],.74,255)
        rect(paint,start-3.05,start,-half,half,255)
        for y in [-16,-5.3,5.3,16]:
            line(paint,[(start-21,y-3),(start-6,y),(start-21,y+3)],.87,255)
    for end,d,ident in [(start,1,'7L' if jet else '7R'),(L,-1,'25R' if jet else '25L')]:
        def bar(s,t,y,z):
            rect(paint,end+d*s,end+d*t,d*y,d*z,255)
        if jet:
            for side in [-1,1]:
                for n in range(6):
                    y=side*(1.81+n*3.55)
                    bar(6,51.7,y,y+side*1.74)
                for m,n in [(1,3),(3,2),(4,2),(5,1),(6,1)]:
                    for k in range(n):
                        y=side*(11.2+k*2.74)
                        bar(m*152.4,m*152.4+22.86,y,y+side*1.66)
                bar(304.8,350.52,side*8.98,side*15.04)
        # Stroke glyphs face the respective approach, top of each numeral downrange.
        for k,g in enumerate(ident):
            is_letter=k==len(ident)-1
            cross=0 if is_letter or len(ident)==2 else -5.7+11.4*k
            shift=(66 if jet else 22)+(0 if is_letter else 28)
            for stroke in GLYPHS[g]:
                line(paint,[(end+d*(shift+17.2*v),d*(cross+7.2*(u-.5))) for u,v in stroke],1.84,255)
    alpha=paint.astype('f')/255
    value=value*(1-alpha)+(228+gravel*1.2)*alpha
    # Layered brake streaks follow the respective main gear corridors.
    tracks=np.zeros_like(run)
    rng=np.random.default_rng(6222)
    for end,d in [(start,1),(L,-1)]:
        for _ in range(280 if jet else 170):
            dist=rng.normal(370 if jet else 145,98 if jet else 46)
            off=rng.normal(0,1.46 if jet else .93)
            extent=max(5,rng.exponential(85 if jet else 32))
            delta=rng.normal(0,.006)*extent
            for side in (-1,1):
                y=off+side*(3.3 if jet else 1.25)
                line(tracks,[(end+d*dist,y),(end+d*(dist+extent),y+delta)],.21,int(rng.integers(18,69)))
    value-=cv2.GaussianBlur(tracks,(5,5),1.3)*.46+tracks*.43
    tint(value,[-2,1,3],run.astype('f')/255)
    # Lead-on lines continue through the edge marking and approach the centre.
    lead=np.zeros_like(road)
    line(lead,taxi,.16,255)
    tint(187+gravel,[-148,-2,41],(lead.astype('f')/255)*((Y<-.88)&(run>0)&(paint<20)))
    # Modest spatial breakup on the grass, taper outside of the edited area.
    mix=np.minimum(np.minimum((X-lo)/27,(lo+STEP*SPECS[rw][1]-X)/27),
                   np.minimum((Y-ymin)/17,(ymax-Y)/17)).clip(0,1)
    detail=(grain(2)*5.5+grain(9)*3.5)*(1-np.maximum(road,run).astype('f')/255)
    for c in range(3):
        img[:,:,c]=np.clip(base[:,:,c]*(1-mix)+(img[:,:,c]+detail)*mix,0,255)
    return img,np.array([x0,y0])

class Surfaces:
    def __init__(self,rgb,field=None):
        self.rgb=rgb
        self.field=field
        self.faces=defaultdict(list)
    def allocate(self,pts,faces):
        mid=pts[faces,:2].mean(1)
        take=np.zeros(len(mid),bool)
        for rw,(lo,n,ymin,ymax,*_) in SPECS.items():
            p,f,r,_=runway_frame(rw)
            x,y=((mid-p)@np.stack((f,r),1)).T
            for i in range(n):
                ok=(x>=lo+STEP*i)&(x<lo+STEP*(i+1))&(y>=ymin)&(y<ymax)
                if not ok.any():continue
                assert not take[ok].any()
                take|=ok
                self.faces[rw,i].append(pts[faces[ok]])
        return faces[~take]
    def bake(self,glb):
        meta=[]
        for rw,i in sorted(self.faces):
            pts,idx=np.unique(np.vstack(self.faces[rw,i]).reshape(-1,3),axis=0,return_inverse=True)
            tex,origin=texture(self.rgb,rw,i,self.field)
            p,f,r,_=runway_frame(rw)
            uv=((pts[:,:2]-p)@np.stack((f,r),1)-origin)/(np.array(tex.shape[1::-1])*PITCH)
            assert uv.min()>0 and uv.max()<1
            name=f'surface_{rw}_{i}.glb'
            print(name,len(idx)//3,flush=True)
            meta.append(dict(file=name,runway=rw,origin=origin.tolist(),texel_m=PITCH,shape=tex.shape[:2]))
            yield glb(name,pts,idx.reshape(-1,3),uv,tex)
        save_json('Results/surfaces.json',meta)
