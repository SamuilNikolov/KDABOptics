"""Lidar-constrained silhouettes in areas previously represented as trees.
Dimensions in local ENU metres. Facade panels, visible fixtures and finishes
are synthetic. No assumptions about the purpose or operation of equipment.
"""
from landmark_scan import load,within,folder,ROOT,np,save_json
from forecourt import Geometry,swatches
from ground import Ground

def unit(x):return x/np.linalg.norm(x)
def basis(deg):
    a=np.radians(deg)
    return np.array([[np.cos(a),np.sin(a),0],[-np.sin(a),np.cos(a),0],[0,0,1]])

class Model(Geometry):
    def __init__(self):
        super().__init__()
        self.groups=[]
    def part(self,name,xy,rot,meta=None):
        offset=self.groups[-1]['end'] if self.groups else 0
        self.transform([*xy,0.],basis(rot),offset)
        self.groups.append(dict(name=name,center=list(map(float,xy)),rotation=rot,first=offset,end=len(self.verts),fit=meta))
    def pole(self,a,b,r,k=9,n=6,r2=None):
        a,b=np.array(a,float),np.array(b,float)
        tangent=unit(b-a)
        e=unit(np.cross(tangent,[0.,1.,0.] if abs(tangent[1])<.84 else [1.,0.,0.]))
        f=np.cross(tangent,e)
        t=(np.arange(n)+.5)*2*np.pi/n
        arc=np.cos(t)[:,None]*e+np.sin(t)[:,None]*f
        lo,hi=a+r*arc,b+(r if r2 is None else r2)*arc
        self.belt(lo,hi,k)
        self.face(lo[::-1],k)
        self.face(hi,k)

def tower(m,p,g):
    # Returns occupy a narrow shaft, a wider gallery, a cab roof and a few
    # high points. Fit horizontal centre and elevation levels to these samples.
    q=within(p,(222,-114),(9,9))
    roof=q[(q[:,2]>26)&(q[:,2]<28.6)]
    walk=q[(q[:,2]>20)&(q[:,2]<23.5)]
    shaft=q[(q[:,2]>9)&(q[:,2]<17)]
    center=np.percentile(np.vstack([walk,roof])[:,:2],[1,99],axis=0).mean(0)
    def radius(cloud,percent):return float(np.percentile(np.linalg.norm(cloud[:,:2]-center,axis=1),percent))
    r=radius(shaft,85)
    rg=radius(walk,94)
    rc=radius(roof,94)
    z=float(np.median(walk[:,2]))
    cap=float(np.median(roof[:,2]))
    top=float(np.max(q[:,2]))
    bottom=float(g.z(center))
    assert 4<r<5.8 and 6<rg<8 and 5<rc<7 and 20<z<23 and 26.5<cap<28
    def ring(w,v,n=12):
        t=(np.arange(n)+.5)*2*np.pi/n
        return np.stack([w*np.cos(t),w*np.sin(t),np.full(n,v)],1)
    def tier(a,b,lo,hi,material,n=12):
        m.belt(ring(a,lo,n),ring(b,hi,n),material)
    def deck(w,hi,thick,k):
        tier(w,w,hi-thick,hi,k)
        m.face(ring(w,hi),k)
        m.face(ring(w,hi-thick)[::-1],k)
    tier(r,r,bottom-1,z-3.1,[4,4,1,4,4,4,4,4,1,4,4,4])
    for a,b in zip(ring(r,bottom-.6),ring(r,z-3.1)):
        m.pole(a,b,.096,16)
    for k in range(4):
        y=bottom+3.45+4.14*k
        tier(r+.035,r+.035,y-.15,y+.07,16)
        for face in [0,3,6,9]:
            a,b=ring(r+.058,y)[[face,(face+1)%12]]
            left=.77*a+.23*b
            right=.23*a+.77*b
            m.face([left,right,right+[0,0,1.65],left+[0,0,1.65]],11)
    tier(r,rg-.98,z-3.1,z-.98,1)
    tier(rg-.98,rg-.98,z-.98,z,19)
    deck(rg,z,.37,4)
    for y in [z+.57,z+1.09]:
        a=ring(rg-.13,y)
        for k,v in enumerate(a):
            m.pole(v,a[(k+1)%12],.034,19)
            if y>z+1:m.pole(v-[0,0,1.13],v,.047,19)
    tier(rc-.9,rc-.9,z,z+1.12,4)
    tier(rc-.87,rc-.87,z+1.12,z+1.49,3)
    a,b=ring(rc-.9,z+1.49),ring(rc+.05,cap-.58)
    m.belt(a,b,[29,11,11,29,29,11,11,29,11,11,29,29])
    for x,y in zip(a,b):m.pole(x,y,.107,3)
    for x,y in zip(a+np.roll(a,-1,axis=0),b+np.roll(b,-1,axis=0)):m.pole(x*.5,y*.5,.047,31)
    deck(rc+.33,cap,.59,1)
    deck(rc+.42,cap-.33,.12,3)
    for x,y,k in [(-1.6,1.2,2),(1.3,-2.1,1),(0,0,4)]:
        m.box([x,y,cap+.59],[1.81,1.43,1.18],k)
    for x,y,d in [(-3.,.84,0.),(3.4,-2.8,.31),(-.4,-4.3,1.44),(2.7,3.3,.85)]:
        m.pole([x,y,cap],[x,y,top-d],.082,10,r2=.035)
    m.part('tower',center,22,dict(shaft_samples=len(shaft),gallery_samples=len(walk),roof_samples=len(roof),
           shaft_radius=r,deck_radius=rg,roof_radius=rc,deck=z,roof=cap,top=top,bottom=bottom))

def structures(m,p,g):
    for i,seed in enumerate([(371,-30),(392,-10),(411,-24),(394,-49)]):
        q=within(p,seed,[5.,5.])
        q=q[q[:,2]>4]
        center=np.median(q[:,:2],0)
        bottom=float(g.z(center))
        hi=float(np.percentile(q[:,2],98))
        assert 14<hi<22
        t=np.arange(3)*np.pi*2/3
        foot=np.stack((np.cos(t),np.sin(t)),1)
        for j in range(6):
            z1,z2=bottom-.37+(hi-1.-bottom+.37)*np.array([j,j+1])/6
            a=foot*(2.6-j*.16)
            b=foot*(2.6-(j+1)*.16)
            paint=[0,14,0,14,0,14][j]
            for k in range(3):
                m.pole([*a[k],z1],[*b[k],z2],.142,paint)
                m.pole([*b[k],z2],[*b[k-1],z2],.083,paint)
                m.pole([*a[k],z1],[*b[k-1],z2],.05,paint)
                m.pole([*a[k-1],z1],[*b[k],z2],.05,paint)
        m.box([0,0,hi-.83],[3.4,3.4,.38],1)
        m.pole([0,0,hi-.71],[0,0,hi],.18,9)
        m.part('frame'+str(i),center,-12,dict(height=hi,samples=len(q)))
    m.box([0,0,.32],[5.9,4.6,3.2],4)
    m.box([0,0,2.04],[6.4,5.,.25],30)
    m.box([-.9,-2.34,.2],[1.4,.15,2.68],9)
    m.part('shed',[398,-31],-26)

def terminal(m,p,g):
    # A raised centre strip along the south-facing pier, a run of tall apron lamps,
    # and telescoping bridge proxies along both faces. Coordinates in a rotated frame.
    center=np.array([-290.,390.])
    rot=-10.2
    q=within(p,[-284,427],[75,58])
    q[:,:2]=(q[:,:2]-center)@basis(rot)[:2,:2].T
    ridge=q[(abs(q[:,0])<4)&(q[:,2]>13.3)&(q[:,2]<14.1)]
    strip=np.polyfit(ridge[:,1],ridge[:,0],1)
    level=float(np.median(ridge[:,2]))
    assert len(ridge)>8 and 13.2<level<14.2
    def cross(y,x,z):return np.array([np.polyval(strip,y)+x,y,z])
    def profile(y):
        pts=[(-15,7.1),(-15,8.6),(-8,9.6),(-6,10.3),(-6,12.4),(-4,13.),(0,level),(4,13.),(6,12.4),(6,10.3),(8,9.6),(15,8.6),(15,7.1)]
        return np.array([cross(y,x,z) for x,z in pts])
    m.belt(profile(-13),profile(96),[1,4,16,11,10,30,30,10,11,16,4,1,2])
    for y in [-13.,96.]:
        # Split the non-convex roof end into strips above a common base.
        a=profile(y)
        for l,r in zip(a,a[1:]):
            if abs(l[0]-r[0])>.01:
                m.face([(l[0],y,7.1),(r[0],y,7.1),r,l],1)
    for y in np.linspace(-12.8,95.8,20):
        a=profile(y)
        for l,r in zip(a[1:-2],a[2:-1]):m.pole(l,r,.056,9,4)
    for sign in [-1,1]:
        for y in np.arange(-10.,94.,4):
            m.box(cross(y,sign*15.1,6.36),[.3,3.96,1.85],29)
            m.box(cross(y,sign*15.3,6.42),[.23,.21,2.02],10)
        for y0,y1,reach in [(-4,-10,32),(28,40,33),(65,76,32)]:
            first=len(m.verts)
            a=cross(y0,sign*12,0)
            b=cross(y1,sign*reach,0)
            d=float(np.linalg.norm(b-a))
            m.box([d/2,0,5.12],[d,2.91,2.93],1)
            m.box([d/2,0,6.58],[d,3.04,.22],30)
            m.box([d*.68,0,5.17],[d*.47,3.14,3.15],4)
            m.box([d,0,5.15],[2.9,3.32,3.55],3)
            foot=(a+.77*(b-a))@basis(rot)
            wheel=float(g.z(foot[:2]+center))+.55
            m.box([d*.77,0,(3.78+wheel)*.5],[.59,2.22,3.78-wheel],9)
            for side in (-1,1):
                m.pole([d*.77,-1.05*side,wheel],[d*.77,-1.47*side,wheel],.56,8,12)
            m.transform(a,basis(np.degrees(np.arctan2(*(b-a)[1::-1]))),first)
    lamps=[]
    for seed in [(-15,-8),(18,-10),(-18,20),(19,17),(-17,66),(21,63),(-17,93),(17,92)]:
        tops=within(q,seed,(3.6,3.6))
        tops=tops[(tops[:,2]>18)&(tops[:,2]<21.)]
        assert len(tops)
        x,y,z=np.median(tops[:,:3],0)
        lamps.append(list(map(float,[x,y,z])))
        ground=float(g.z(center+np.array([x,y])@basis(rot)[:2,:2]))
        m.pole([x,y,ground-.2],[x,y,z-.3],.29,9,r2=.13)
        m.box([x,y,z-.39],[.34,3.67,.23],9)
        for v in np.linspace(-1.51,1.51,4):
            m.box([x,y+v,z],[.64,.61,.48],2)
            m.box([x+.32*np.sign(x),y+v,z],[.03,.5,.41],15)
    m.part('pier',center,rot,dict(ridge_samples=len(ridge),ridge_z=level,lamps=lamps))

def service(m,g):
    # Illustrative static apron equipment and road cars. Establish tangent bases
    # from the same 3DEP triangles used for the rolling aircraft.
    def equipment(kind):
        if kind=='tug':
            m.box([0,0,.52],[3.41,1.72,.66],0)
            m.box([1.44,0,.95],[.49,1.67,.25],1)
            m.box([.25,0,1.32],[1.43,1.67,1.14],11)
            for x in [-.46,.96]:
                for y in [-.81,.81]:m.box([x,y,1.37],[.07,.07,1.07],0)
            m.box([.25,0,1.93],[1.64,1.78,.14],0)
            m.box([.25,0,2.066],[.16,.21,.16],21)
            for side in [-1,1]:
                m.box([0,side*.87,.69],[3.35,.025,.13],21)
                m.box([1.72,side*.59,.63],[.035,.26,.17],15)
        else:
            m.box([0,0,.43],[2.61,1.54,.26],10)
            m.box([0,0,.81],[2.59,1.52,.56],19)
            for x in [-1.21,0.,1.21]:
                for y in [-.73,.73]:m.box([x,y,1.36],[.067,.067,1.04],1)
            for x in [-1.23,1.23]:m.box([x,0,1.46],[.074,1.49,.76],1)
            m.box([0,0,1.86],[2.63,1.56,.115],4)
            m.pole([1.22,0,.37],[2.18,0,.37],.064,9)
        r=.32 if kind=='tug' else .216
        for x in [-.99,.99]:
            for s in [-1,1]:
                m.pole([x,.62*s,r],[x,.88*s,r],r,8,12)
                m.pole([x,.88*s,r],[x,.90*s,r],r*.59,10,10)
    def place(label,point,angle,kind,tint=0):
        base=len(m.verts)
        z,n=g.sample(np.asarray(point))
        v=unit(np.cross(n,basis(angle)[0]))
        axes=np.stack([np.cross(v,n),v,n])
        if kind=='car':m.vehicle(tint,tint%2==0)
        else:equipment(kind)
        local=np.asarray(m.verts[base:])
        # Only the wheel rims reach below 9 cm. Set the lowest tyre vertices
        # directly on the triangulated ground, fading the small displacement
        # through the tread instead of pitching the entire vehicle.
        world=local@axes+np.r_[point,z]
        tire=local[:,2]<.09
        contact=local[tire,2].min()
        grade=g.z(world[tire,:2])
        offset=grade+(local[tire,2]-contact)-world[tire,2]
        weight=np.clip((.09-local[tire,2])/(.09-contact),0,1)
        world[tire,2]+=offset*weight
        m.verts[base:]=list(world)
        m.part(label,[0.,0.],0,dict(kind=kind,xy=list(map(float,point)),adjustment_m=float(abs(offset*weight).max())))
    for i,(x,y,angle,count) in enumerate([(47,-27,0,3),(-47,-25,180,2),(22,56,90,2),(-22,36,-90,3),
                                         (43,58,5,2),(-41,83,162,2)]):
        for j in range(count+1):
            center=np.array([x,y])-basis(angle)[0,:2]*(3.55*j)
            point=np.array([-290.,390.])+center@basis(-10.2)[:2,:2]
            place(f'train{i}_{j}',point,angle-10.2,'cart' if j else 'tug')
    for i,(index,row,k) in enumerate([(1,0,1),(3,0,0),(4,0,3),(8,0,5),(9,1,0),(7,1,6),(1,1,1)]):
        a=np.array([306.,-117.])+[-74.,-56.]+(index+.5)*np.array([2.85,.98])
        point=a+np.array([-.33,.945])*(16*row+2.7)
        place('car'+str(i),point,109+row*180,'car',k)

def build(glb):
    p=load()
    g=Ground()
    m=Model()
    tower(m,p,g)
    structures(m,p,g)
    terminal(m,p,g)
    service(m,g)
    pts=np.asarray(m.verts)
    indices=np.asarray(m.faces)
    x,y,z=pts[indices].transpose(1,0,2)
    assert np.linalg.norm(np.cross(y-x,z-x),axis=1).min()>1e-7
    tex=np.repeat(np.repeat(np.asarray(swatches,np.uint8).reshape(4,8,3)[:,:,::-1],64,0),64,1)
    save_json(folder/'geometry.json',dict(triangles=len(indices),groups=m.groups))
    return glb('landmarks.glb',pts,indices,np.asarray(m.uv),tex)
