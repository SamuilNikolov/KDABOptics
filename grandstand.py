"""Build an illustrative speedway grandstand from local 2018 lidar profiles.
Use the fitted line of the inclined deck at u=20 m as a curvilinear datum.
"""
from scenery_scan import points,Ground,np,save_json,out
from scipy.interpolate import CubicSpline
from landmarks import Model,swatches
from functools import lru_cache
import cv2

center=np.array([-1442.83,861.70])
axis=np.array([.5856143,.8105898])
axis/=np.linalg.norm(axis)
basis=np.stack([axis,[-axis[1],axis[0]]])

@lru_cache(None)
def fit():
    old,p=points('stand',68)
    x,y=((p[:,:2]-center)@basis.T).T
    z=p[:,2]
    # First mode in a narrow height slice separates the seating from rear roofs.
    knots=np.arange(-500,501,20)
    offsets=[]
    for low in knots:
        k=(abs(x-low)<10)&(abs(y-(35-.00051*x*x))<65)&(z>16)&(z<24)
        corrected=y[k]-1.37*(z[k]-20)
        first=np.percentile(corrected,23)
        actual=corrected[(corrected>first-6)&(corrected<first+6)]
        assert len(actual)>=12
        offsets.append(float(np.median(actual)))
    v=np.pad(offsets,1,mode='linear_ramp',end_values=(offsets[0]-7.7,offsets[-1]-7.7))
    path=CubicSpline(knots,(v[2:]+3*v[1:-1]+v[:-2])/5,bc_type='natural')
    yrel=y-path(x)
    front=(abs(x)<506)&(abs(yrel)<31)&(z>10)&(z<41)
    residual=z[front]-(20+yrel[front]*.721)
    fitpts=residual[abs(residual)<6]
    upper=(abs(x)<514)&(yrel>12)&(yrel<41)&(z>37)
    # Locate sections with a higher, continuous enclosure along the seating.
    caps=[]
    for low in np.arange(-510.,511.,10.):
        k=upper&(abs(x-low)<5)
        caps.append([float(low),int(k.sum()),float(np.percentile(z[k],75)) if k.sum() else 0])
    info=dict(origin=center.tolist(),orientation=basis.tolist(),samples=int(front.sum()),
        fitted_inliers=len(fitpts),inlier_threshold_m=6.,abs_residual_m=np.percentile(abs(fitpts),[50,90]).tolist(),
        knots=knots.tolist(),offsets_m=offsets,upper=caps)
    return path,info

def coordinate(x,y,z):
    station=fit()[0](x)
    return np.r_[center+np.array([x,station+y])@basis,z]

class Stand(Model):
    def row(self,l,r,y0,z0,y1,z1,tint):
        self.face([coordinate(l,y0,z0),coordinate(r,y0,z0),coordinate(r,y1,z1),coordinate(l,y1,z1)],tint)
    def prism(self,l,r,near,far,base,top,tint,roof=None):
        a=np.array([coordinate(l,near,base),coordinate(r,near,base),coordinate(r,far,base),coordinate(l,far,base)])
        b=a+[0,0,top-base]
        self.belt(a,b,tint)
        self.face(b,tint if roof is None else roof)
        self.face(a[::-1],tint)
    def girder(self,p,q,r=.32,tint=10):
        self.pole(coordinate(*p),coordinate(*q),r,tint,4)

def build(glb):
    m=Stand()
    rng=np.random.default_rng(519)
    grid=np.linspace(-511.,516.,97)
    # Deck levels measured in local ENU, fittings and colour bands are illustrative.
    for i,(l,r) in enumerate(zip(grid,grid[1:])):
        q=(l+r)/2
        vip=abs(q)<70
        m.prism(l,r,-22,31,-5.5,5.4,18,16)
        m.prism(l,r,-21,31,5.38,7.4,19,1)
        # Rear circulation and three occupied levels behind the seating.
        for h,front in [(7.4,-9.9),(16.7,2.6),(25.6,14.9)]:
            m.prism(l,r,front,38,h,h+.69,10,1)
            m.prism(l,r,front+1,34,h+.69,h+4.36,19)
            m.row(l,r,34.05,h+1.24,34.05,h+3.58,29)
        for d in (-.8,.8):
            w=q+d*(r-l)/2
            m.girder((w,37,-5.4),(w,37,33),.39,1)
            m.girder((w,19,10),(w,37,32),.27,9)
        if any(a<q<b for a,b in [(-495,-451),(-413,-337),(-306,-202),(-72,72),(203,303),(351,413),(455,495)]):
            m.prism(l,r,36.9,51,-5.35,22,1,10)
            for z in (5.2,12.1,19.):m.row(l,r,51.1,z,51.1,z+1.9,12)
        if -1<q<72:m.prism(l,r,37.1,67.,-5.4,16.,16,10)
        if i%2==1:m.girder((l,35,-5),(r,35,15),.19,9)
        hi=16 if vip else 28
        steps=28 if vip else 37
        ys=np.linspace(-18,hi,steps+1)
        def elev(y):return 20+.72*y
        # A narrow aisle every other bay. Shallow gaps break up the continuous texture.
        for j,(a,b) in enumerate(zip(ys,ys[1:])):
            h0=elev(a);h1=elev(b)
            k=int(rng.choice([5,6,13,14,16,17,19,21,22],p=[.17,.1,.09,.13,.1,.07,.08,.1,.16]))
            if j in (8,20):k=10
            m.row(l,r,a,h0,b,h0,9)
            front=r-.82 if i%2==0 else r
            m.row(l,front,b,h0,b,h1,k)
            if front<r:m.row(front,r,b,h0,b,h1,1)
        m.row(l,r,-18,6,-18,elev(-18),16)
        m.row(l,r,-18,6.7,hi,elev(hi)-.7,18)
        m.row(l,r,hi,elev(hi)-.7,hi,elev(hi),19)
        for h in [14.91,25.64]:
            y=(h-20)/.72
            m.prism(l,r,y-1.07,y+.25,h-.97,h+.38,10,1)
        if vip:
            m.prism(l,r,16,37,30,44.37,19,1)
            for h in [31.4,35.51,39.62]:
                m.row(l,r,15.92,h,15.92,h+3.27,29)
                m.row(l,r,15.85,h-.47,15.85,h,10)
                m.row(l,l+.27,15.83,h,15.83,h+3.27,16)
            m.prism(l,r,14.7,37.3,43.84,44.8,1,30)
            if i%3==0:m.prism(l+1,r-2,20,25,44.75,46.2,10)
        else:
            m.row(l,r,28,38,28,42.4,1)
            m.prism(l,r,27.6,30.2,39.94,42.,1)
        if i%3==1:
            high=48 if vip else 50.2
            m.girder((q,30.,27.),(q,30.,high),.22,9)
            m.prism(q-1.93,q+1.93,29.3,30.5,high-.70,high+.23,1)
            m.row(q-1.82,q+1.82,29.27,high-.58,29.27,high+.15,15)
        if i%5==0:
            m.girder((l,-19,6.9),(l,-19,11.5),.088,19)
            m.girder((l,-19,11.5),(grid[min(i+5,96)],-19,11.5),.047,19)
    p=np.asarray(m.verts);f=np.asarray(m.faces)
    a,b,c=p[f].transpose(1,0,2)
    assert np.linalg.norm(np.cross(b-a,c-a),axis=1).min()>.000001
    info=fit()[1]
    info.update(vertices=len(p),triangles=len(f),bounds=[p.min(0).tolist(),p.max(0).tolist()])
    save_json(out/'stand.json',info)
    print('Stand',info['samples'],info['fitted_inliers'],info['abs_residual_m'],len(f),info['bounds'])
    atlas=np.asarray(swatches,np.uint8).reshape(4,8,3)[:,:,::-1]
    return glb('oval.glb',p,f,np.asarray(m.uv),cv2.resize(atlas,(512,256),interpolation=cv2.INTER_NEAREST))
