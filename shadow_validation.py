"""Test sun-space body approximations against triangulated aircraft geometry.
IoU measures projected mesh overlap in direct sunlight, excluding gear and rotors.
No optical recognition or image segmentation is used.
"""
from airframe_shadow import shapes,dims,np
from shadow_sections import root
from functools import lru_cache
from night_report import export
import cv2
cv2.setNumThreads(1)

@lru_cache(None)
def mesh(actor):
    path=root/f'SourceAssets/Articulated/{actor}/{actor}_Body.obj'
    lines=path.read_text().splitlines()
    v=np.array([s.split()[1:4] for s in lines if s.startswith('v ')],float)*[-.01,.01,.01]
    tris=[]
    for s in lines:
        if s.startswith('f '):
            ids=[int(x.split('/')[0])-1 for x in s.split()[1:]]
            for j in range(2,len(ids)):tris.append([ids[0],ids[j-1],ids[j]])
    t=np.asarray(tris)
    assert t.min()>=0 and t.max()<len(v)
    return v,t

def legacy(x,y,sun,actor):
    length,span,h=dims[actor]
    sx,sy=sun[:2]/sun[2]
    jet=length>20
    r=1.88 if jet else .60
    body=np.hypot(np.maximum(abs(x)-length*.5+r,0),y)<r
    shift=1.2 if jet else (-.55 if span<12 else .35)
    s=abs(y+shift*sy)
    k=np.minimum(2*s/span,1)
    chord=(3.45-2.72*k) if jet else (.9-.51*k)
    wing=(s<span*.5)&(abs(x+shift*sx-.076*length+(.47 if jet else .095)*s)<chord)
    z=2.7 if jet else .46
    w=abs(y-z*sy)
    tail=(w<.17*span)&(abs(x-z*sx+.38*length+.32*w)<(1.32 if jet else .39))
    return body|wing|tail

def score(actor,az,el,n=448):
    a,e=np.radians([az,el])
    sun=np.array([np.cos(a)*np.cos(e),np.sin(a)*np.cos(e),np.sin(e)])
    side=np.array([-np.sin(a),np.cos(a),0.])
    basis=np.array([side,np.cross(sun,side)])
    length,span,h=dims[actor]
    scale=n/(1.34*max(length,span))
    centre=np.array([0.,0.,h])
    def uv(xyz):return (xyz-centre)@basis.T*scale+n*.5
    def draw(dst,p):
        cv2.fillConvexPoly(dst,np.rint(p*16).astype(np.int32),1,shift=4)
    actual=np.zeros((n,n),np.uint8)
    v,tri=mesh(actor)
    pts=np.rint(uv(v)*16).astype(np.int32)
    for p in pts[tri]:cv2.fillConvexPoly(actual,p,1,shift=4)
    approx=np.zeros_like(actual)
    theta=np.arange(64)*np.pi/32
    rim=np.stack([np.cos(theta),np.sin(theta)],1)
    for mode,p in shapes(actor):
        if mode=='tube':
            q=uv(p[:,:3])[:,None]+rim*p[:,None,3:]*scale
            draw(approx,cv2.convexHull(q.reshape(-1,2).astype('f')))
        else:draw(approx,uv(p))
    y,x=(np.mgrid[:n,:n]-n*.5)/scale
    u=x*basis[0,0]+y*basis[1,0]
    w=x*basis[0,1]+y*basis[1,1]
    k=y*basis[1,2]/sun[2]
    old=legacy(u-k*sun[0],w-k*sun[1],sun,actor)
    def iou(test):return round(float((actual&test).sum()/(actual|test).sum()),5)
    return dict(actor=actor,relative_azimuth=az,elevation=el,legacy=iou(old),proxy=iou(approx))

def run():
    rows=[]
    for actor in dims:
        group=[score(actor,a,e) for a,e in [(0,90),(0,20),(45,32),(89,25),(135,51),(180,40),(207,73),(298,16)]]
        print(actor,*[round(float(np.mean([r[k] for r in group])),4) for k in ('legacy','proxy')],
            sum(r['proxy']>r['legacy'] for r in group),'of',len(group),flush=True)
        rows+=group
    export('shadow_geometry.csv',rows)
if __name__=='__main__':run()
