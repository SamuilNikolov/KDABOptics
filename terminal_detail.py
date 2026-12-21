"""Illustrative architecture on measured roof sections of the airport.
All parts stay in local ENU. The original detailed gate pier and tower remain.
"""
from scenery_scan import np,cv2,points,save_json,out
from landmarks import Model,basis,swatches
from functools import lru_cache

def surfaces():
    rng=np.random.default_rng(202612)
    atlas=np.zeros((1024,2048,3),np.uint8)
    y,x=np.indices((256,256))
    for k,c in enumerate(swatches):
        block=np.broadcast_to(c,(256,256,3)).astype(float).copy()
        block+=rng.normal(size=(256,256,1))*2.4
        block+=cv2.resize(rng.normal(size=(24,24)),(256,256),interpolation=cv2.INTER_CUBIC)[:,:,None]*3.
        if k in (0,1,4,16,17,18,30):
            block[:,::16]*=.78
            block[:,1::16]*=1.05
            block[::64,:]*=.91
        if k in (11,12,29):
            block*=np.where(y<143,1.45-.0026*y,.68+.001*y)[:,:,None]
            block[:,::52]=[114,129,131]
            block[:,1::52]=[16,26,32]
            block[125:128]*=.54
        if k in (9,10,19):block[::32,:]*=.74
        a,b=divmod(k,8)
        atlas[256*a:256*a+256,256*b:256*b+256]=np.clip(block,0,255)[:,:,::-1]
    return atlas

class Facility(Model):
    def face(self,p,k):
        ix=len(self.uv)
        super().face(p,k)
        a=np.array(p)
        if len(p)!=4 or k not in (0,1,4,16,17,18,30,11,12,29,9,10,19):return
        edge=np.linalg.norm(a[1]-a[0])
        height=np.linalg.norm(a[2]-a[1])
        if min(edge,height)<.35:return
        width=np.clip(edge/(10 if k in (11,12,29) else 17),.09,.97)
        uv=np.array([[.015,.98],[.015+width,.98],[.015+width,.02],[.015,.02]])
        self.uv[ix:]=list((uv+np.array([k%8,k//8]))/[8.,4.])
    def cladding(self,a,b,base,top,material=11,width=3.45,frame=1):
        d=np.asarray(b)-np.asarray(a)
        n=max(1,round(np.linalg.norm(d)/width))
        for i in range(n):
            x=np.asarray(a)+i*d/n
            y=x+d/n
            self.face([[*x,base],[*y,base],[*y,top],[*x,top]],material)
            self.pole([*x,base],[*x,top],.091,frame,4)
    def section(self,a,b,cap,tint,low=-3.5):
        # Extrude a roof profile without a full-width coincident bottom.
        for i,(v,w) in enumerate(zip(cap,cap[1:])):
            t=tint[i] if isinstance(tint,list) else tint
            self.face([[a,*v],[b,*v],[b,*w],[a,*w]],t)
            if abs(v[0]-w[0])<.001:continue
            for x in (a,b):
                self.face([[x,v[0],low],[x,w[0],low],[x,*w],[x,*v]],4)
        for y,z in [cap[0],cap[-1]]:
            self.face([[a,y,low],[b,y,low],[b,y,z],[a,y,z]],4)

def annex(m):
    # The northwest return cluster belongs to the separate control tower.
    c,p=points('annex')
    origin=np.array([236.,-104.])
    rot=22
    xy=(p[:,:2]-origin)@basis(rot)[:2,:2].T
    q=p[(p[:,3]==6)&(p[:,2]>2.65)&(p[:,2]<3.95)&(xy[:,0]>-7)]
    z=float(np.median(q[:,2]))
    assert 3.18<z<3.52 and len(q)>45
    m.box([5,-1,(z-3.55)/2],[22.3,28.6,z+3.55],4)
    m.box([-9.42,-.78,.00],[7.03,5.47,5.41],1)
    m.box([8.,12.5,-.1],[11.72,4.31,6.2],4)
    m.box([5.,-1.,z-.21],[22.78,29.04,.42],30)
    for x in (-6.2,16.2):
        m.box([x,-1,z+.13],[.22,29.04,.76],1)
        for y0,y1 in [(-14,-6),(4,11.5)]:
            m.cladding([x,y0],[x,y1],.49,1.86,29,1.8)
        for y in [-14.18,-4.11,7.52,12.24]:m.pole([x,y,-2.2],[x,y,z+.46],.102,10)
    for y in (-15.41,13.41):
        m.box([5,y,z+.13],[22.48,.22,.76],1)
        m.box([5,y,2.45],[22.48,.21,.41],5)
    m.cladding([-4.8,-15.39],[3.,-15.39],.25,1.85)
    m.box([8.,-15.44,.53],[4.3,.26,3.12],12)
    m.box([8.,-16.78,2.04],[5.9,3.3,.23],10)
    for x in [5.36,10.64]:m.pole([x,-18.2,-2.4],[x,-18.2,2.],.1,1)
    for i,(x,y) in enumerate([(4.,-2.),(7.,-6.),(7.,2.),(-3.,-3.)]):
        m.box([x,y,z+.46],[2.15,3.2,.98],1)
        m.box([x,y,z+1.22],[2.04,3.03,.74],4)
        m.pole([x,y,z+1.57],[x,y,z+1.69],.84,3,16)
        m.pole([x,y,z+1.65],[x,y,z+1.74],.20,18,10)
        for j in range(-2,3):m.box([x+.21*j,y,z+1.72],[.036,1.27,.037],10)
        m.pole([x,y+1.36,z+.57],[x,y+2.17,z+.57],.16,9)
        m.pole([x,y+2.17,z+.57],[x,y+2.17,z-.04],.16,9)
    for x in [1.3,1.78,2.2]:
        m.pole([x,-8,z+.14],[x,7,z+.14],.094,10)
    for y in [-9.,8.]:
        for j in range(5):m.box([10+j*.54,y,z+.139],[.43,1.69,.26],28)
    m.part('annex',origin,rot,dict(points=len(q),level=z))

def concourse(m):
    origin=np.array([-290.,390.]);rot=-10.2
    c,p=points('terminal')
    p=p[p[:,3]==6]
    x,y=((p[:,:2]-origin)@basis(rot)[:2,:2].T).T
    z=p[:,2]
    crown=z[(abs(x)<12)&(y>137)&(y<146)]
    peak=float(np.percentile(crown,85))
    assert 16.<peak<19.
    # Lower mass below the original detailed pier, including the arrivals level.
    m.box([0,41,1.35],[29.8,108,11.36],4)
    for s in [-1,1]:
        m.cladding([s*14.99,-12.9],[s*14.99,94.9],1.58,4.08,29,3.6)
        m.box([s*15,41,4.47],[.31,108,.52],1)
        for a in np.arange(-12.,94.,6.):
            m.box([s*15,a,.79],[.34,.54,7.66],16)
    m.cladding([-14.9,-13.1],[14.9,-13.1],2.31,6.87,11,2.6)
    m.box([0,-13.19,4.19],[30,.56,.49],1)
    for side in (-1,1):
        k=len(m.verts)
        # Sampled sloping wing with a raised clerestory on each side of the hall.
        section=[(-33,4.),(-30,4.4),(-1,8.94),(-1,10.73),(3.2,10.95),(4,7.14),
                 (22,4.38),(25,4.38),(37,6.32),(44,6.2)]
        stop=82.6 if side<0 else 74.4
        m.section(.18,stop,section,[10,30,29,10,11,1,16,30,10])
        m.cladding([.42,-33.05],[stop-.4,-33.05],1.46,3.58,29)
        m.cladding([.42,44.05],[stop-.42,44.05],1.02,5.86,11)
        m.cladding([stop+.06,-28],[stop+.06,38],1.2,3.84,12)
        for a in np.linspace(1.8,stop-.5,16):
            for v,w in zip(section,section[1:]):m.pole([a,*v],[a,*w],.067,10,4)
            m.pole([a,43.98,-2.1],[a,43.98,6.16],.19,1,6)
            m.pole([a,46.25,-2.1],[a,46.25,4.28],.15,10,6)
        m.box([stop/2,45.8,4.43],[stop,4.25,.24],0)
        m.box([stop/2,47.8,4.54],[stop,.2,.49],12)
        m.box([stop/2,3.76,8.75],[stop,.25,.48],1)
        mat=basis(17.8 if side<0 else 14.7)
        mat[:,0]*=side
        m.transform([0,145.,0.],mat,k)
        m.box([side*25.,115.,1.14],[33.,25.,8.85],16)
        m.box([side*25.,115.,6.95],[32.7,24.7,2.86],4)
        m.box([side*25.,115.,8.48],[33.6,25.6,.32],30)
        m.cladding([side*13,102.30],[side*41.25,102.30],5.7,7.66,29,2.4)
        for u in range(4):
            m.box([side*(27+3*u),115.,9.1],[2.27,4.5,.93],1)
            m.box([side*(27+3*u),115.,9.61],[2.23,4.48,.151],9)
    # High central sky-lit volume. Narrow raised glazing along the ridge.
    atrium=[(92,10.85),(108,11.65),(137,peak-.55),(144,peak),(149,15.4),(154,10.9),(169,7.18)]
    m.section(-11.1,14.1,atrium,[0,28,30,11,10,30])
    for side in [-11.16,14.16]:
        m.cladding([side,99.],[side,146.],7.8,10.24,11,2.6)
    for dx in np.linspace(-11.,14.,12):
        for a,b in zip(atrium,atrium[1:]):m.pole([dx,*a],[dx,*b],.14,10,4)
    m.box([1.5,92.,9.11],[25.3,.31,1.93],11)
    # Pedestrian link follows the narrow class-6 strip to the north.
    k=len(m.verts)
    m.box([0,53.,4.31],[6.1,108.,.53],1)
    m.box([0,53.,5.44],[5.68,107.92,1.82],29)
    m.box([0,53.,6.46],[6.2,108.08,.37],30)
    for along in range(1,108,6):
        m.box([0,along,5.48],[5.98,.21,1.84],10)
        if along%18==1:m.box([0,along,.51],[1.29,2.3,7.38],1)
    m.transform([4.63,182.8,0.],basis(-1.58),k)
    m.part('terminal',origin,rot,dict(peak=peak,samples=len(crown)))

def build(glb):
    m=Facility()
    annex(m);concourse(m)
    p=np.asarray(m.verts)
    f=np.asarray(m.faces)
    a,b,c=p[f].transpose(1,0,2)
    assert np.linalg.norm(np.cross(b-a,c-a),axis=1).min()>1e-7
    save_json(out/'buildings.json',dict(groups=m.groups,triangles=len(f)))
    print('Facilities',len(p),len(f),[q['fit'] for q in m.groups])
    return glb('facilities.glb',p,f,np.asarray(m.uv),surfaces())
