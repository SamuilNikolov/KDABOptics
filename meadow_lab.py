"""A reversible near-field airfield grass layer. No geometry placed using Google data."""
from hybrid_site import base,tiles,signed,read_json,save_json,cv2,np
from audit_tiles import inspect
from runway_view import runway_frame
from ground import Ground
from field_surface import start,forward,right,length
from pathlib import Path
cv2.setNumThreads(1)
out=base/'MeadowLab'
eye=np.array([1416.29,413.61])
rng=np.random.default_rng(322615)
def atlas():
    # Seed clumps occupy a thin irregular ground-aligned fan about 0.9 m across.
    img=np.zeros((512,1024,4),np.uint8)
    for k in range(16):
        y,x=divmod(k,2)
        im=img[64*y:64*(y+1),512*x:512*(x+1)]
        basecolor=np.array([[48,84,77],[60,88,91],[48,77,70],[58,92,85]])[k//4]*(.86+.085*(k%4))
        im[:,:,:3]=basecolor
        a=rng.normal(0,6,10)
        for j in range(340):
            c=rng.uniform(12,500)
            b=rng.integers(53,62)
            ht=rng.uniform(13,43)*(.46+.54*np.sin(c*np.pi/512)**.35)
            top=int(max(2,b-ht+np.interp(c,np.linspace(0,512,10),a)))
            w=rng.uniform(.5,2.6)
            off=rng.normal(2,5)
            poly=np.array([[c-w,b],[c+off*.6-w,top+.35*ht],[c+off,top],[c+off*.6+w,top+.38*ht],[c+w,b]],'i')
            col=np.clip(basecolor*rng.uniform(.6,1.28),0,255)
            cv2.fillPoly(im,[poly],(*col,255))
        im[:,:,:3]=np.clip(im[:,:,:3]*np.linspace(1.19,.54,64)[:,None,None],0,255)
    return img
def reject_lanes(q,margin=0.):
    ok=np.ones(len(q),bool)
    for rw,width in [('07L',27),('07R',19),('16',27)]:
        if rw=='16':p,a,b,m=start,forward,right,length
        else:p,a,b,m=runway_frame(rw)
        delta=q-p[:2]
        t=delta@a[:2]
        l=delta@b[:2]
        ok&=(t< -66-margin)|(t>m+66+margin)|(abs(l)>width+margin)
        if rw!='16':
            ok&=(t< -66-margin)|(t>m+66+margin)|(abs(l+(154 if rw=='07L' else 69))>16+margin)
    return ok
def seed(path):
    p,tri,uv,im,_=inspect(path)
    v=p[tri,:2]
    center=v.mean(1)
    d=np.linalg.norm(center-eye,axis=1)
    a=v[:,1]-v[:,0];b=v[:,2]-v[:,0]
    area=abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])*.5
    good=(d<940)&(center[:,0]<1500)&(center[:,1]<810)&(center[:,1]>-465)&(d>35)
    good&=area>0
    if not good.any():return None
    prob=np.where(good,area*np.clip(120./np.maximum(d,1),.10,1.45),0.)
    which=rng.choice(len(tri),int(prob.sum()*1.85),p=prob/prob.sum())
    t=tri[which]
    ab=rng.uniform(size=(len(t),2))
    ab=np.where(ab.sum(1,keepdims=True)>1,1.-ab,ab)
    wt=np.column_stack([1-ab.sum(1),ab])
    q=np.einsum('ij,ijk->ik',wt,p[t])
    st=np.einsum('ij,ijk->ik',wt,uv[t])
    coords=np.clip(st*[im.shape[1],im.shape[0]],0,[im.shape[1]-1,im.shape[0]-1]).astype(int)
    # Require grass-colored samples across the footprint, exclude paint and grey asphalt.
    ok=reject_lanes(q[:,:2],.83)
    for i,j in [(0,0),(-3,0),(3,0),(0,-3),(0,3)]:
        b,g,r=im[np.clip(coords[:,1]+j,0,len(im)-1),np.clip(coords[:,0]+i,0,im.shape[1]-1),:3].astype('f').T
        ok&=(g>b+19)&(r<g+12)&(r>b+9)&(g<206)&(g>87)
    q=q[ok]
    q=q[signed(q[:,:2])>5]
    return q
def blades(q):
    n=len(q)
    angle=rng.uniform(0,np.pi,n)
    w=rng.uniform(.16,.69,n)
    h=rng.uniform(.09,.22,n)*(1+.15*np.sin(q[:,0]*.61+q[:,1]*.35))
    side=np.c_[np.cos(angle)*w,np.sin(angle)*w,np.zeros(n)]
    bottom=q-[0,0,.045]
    top=q+np.c_[h*.22,h*.04,h]
    xyz=np.stack([bottom-side,bottom+side,top+side,top-side],1)
    idx=np.arange(n)[:,None,None]*4+np.array([[0,1,2],[0,2,3]])
    choice=rng.integers(0,16,n)
    uv=(np.stack([choice%2,choice//2],1)[:,None,:]+[[.01,.99],[.99,.99],[.99,.01],[.01,.01]])/[2,8]
    norm=np.c_[np.sin(angle)*.29,-np.cos(angle)*.29,np.full(n,.957)]
    norm/=np.linalg.norm(norm,axis=1)[:,None]
    return xyz.reshape(-1,3),idx.reshape(-1,3),uv.reshape(-1,2),np.repeat(norm,4,axis=0)
def build():
    out.mkdir(exist_ok=True)
    scene=read_json(base/'CopseLab.json')
    layers=scene['root']['children']
    clusters={}
    for row in layers:
        name=row['content']['uri']
        if not name.startswith('Hybrid/surface_'):continue
        seeds=seed(base/name)
        if seeds is not None and len(seeds):clusters[name]=seeds
    q=np.concatenate(list(clusters.values()))
    assert len(q)>2000 and reject_lanes(q[:,:2]).all()
    err=abs(Ground().z(q[:,:2])-q[:,2])
    q=q[err<.008]
    assert len(q)>2000
    tex=atlas()
    old=tiles.out
    try:
        tiles.out=out
        for k,flag in enumerate((q[:,1]>142,q[:,1]<=142)):
            xyz,idx,uv,norm=blades(q[flag])
            assert reject_lanes(xyz[:,:2]).all()
            name=f'turf{k}.glb'
            node=tiles.glb(name,xyz,idx,uv,tex,norm)
            node['content']['uri']='MeadowLab/'+name
            assert abs(inspect(out/name)[0]-xyz).max()<.0002
            layers.append(node)
    finally:tiles.out=old
    report=dict(accepted=len(q),sources={k:len(v) for k,v in clusters.items()},max_accepted_ground_error_mm=float(err[err<.008].max()*1000),excluded_outside_tolerance=int((err>=.008).sum()))
    save_json(base/'MeadowLab.json',scene)
    save_json('Results/Overnight/Meadow.json',report)
    print(report)
if __name__=='__main__':build()
