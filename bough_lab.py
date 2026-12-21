"""Compare correlated limbs against the same LiDAR tree bases and heights.
Regenerates only new BoughLab tiles and isolated manifests."""
from crown_survey import groups
from crown_lab import base,out,inspect,tiles,read_json,save_json,np,cv2,sprigs,unit
from pathlib import Path
import sys
cv2.setNumThreads(1)
rand=np.random.default_rng(8512)
folder=base/'BoughLab'
review=Path('Results/Overnight')
eye=np.array([1416.29,413.61])
def habit(a,v,d,r,h):
    """Correlated limb directions, variable skirt height, gaps and asymmetry."""
    n=len(r)
    axis=rand.uniform(-np.pi,np.pi,(n,1))
    start=rand.uniform(.17,.44,(n,1))
    count=rand.integers(3,7,(n,1))
    bend=rand.uniform(-.2,.2,(n,1))
    # Draw tips together around a handful of true branch directions, then
    # stagger their heights. The tree stays fixed when the camera changes.
    phase=count*(a-axis)+1.25*v
    direction=a-.69*np.sin(phase)/count
    sector=np.cos(direction*3+axis)
    height=start+(.925-start)*v
    z=np.clip(height+.062*sector+.039*np.cos(phase)+.034*np.sin(direction-axis),.21,.973)
    skirt=np.clip((.47-height)*4,0,1)
    breadth=rand.uniform(.85,1.09,(n,1))
    reach=breadth*d*(1+.22*np.cos(phase)+.13*np.sin(direction+axis)+.08*sector)
    reach=np.clip(reach+.09*skirt,0,1.13)
    x=np.cos(direction)*reach+bend*z
    y=np.sin(direction)*reach+.16*np.sin(axis)*z
    return x,y,z
def fork_mesh(root,h,stem,p):
    # Trunk start and end recovered from the original six-sided stems.
    # Target a real group of foliage in each of four angular sectors.
    a=stem[:,:6].mean(1)
    b=stem[:,6:].mean(1)
    assert np.max(abs(a-root+[0,0,1.]))<.001
    centers=p.reshape(len(h),-1,9,3).mean(2)
    v=centers-root[:,None]
    angles=np.arctan2(v[:,:,1],v[:,:,0])
    phase=rand.uniform(-np.pi,np.pi,(len(h),1))
    tip=[]
    for i in range(4):
        score=np.cos(angles-phase-i*np.pi*.5)+.10*np.linalg.norm(v[:,:,:2],axis=2)-4.*abs(v[:,:,2]/h[:,None]-(.405+.082*i))
        tip.append(centers[np.arange(len(h)),np.argmax(score,1)])
    tip=np.stack(tip,1)
    split=rand.uniform(.33,.62,(len(h),4,1))
    f0=a[:,None]+(b-a)[:,None]*split
    bend=f0+(tip-f0)*[.48,.48,.69]+rand.normal(0,.09,tip.shape)
    pts=np.stack([f0,bend,tip],2).reshape(-1,3,3)
    up=unit(pts[:,2]-pts[:,0])
    tangent=unit(np.cross(up,[0.,0.,1.]))
    normal=unit(np.cross(up,tangent))
    az=np.arange(4)*np.pi*.5
    ring=np.cos(az)[None,:,None]*tangent[:,None]+np.sin(az)[None,:,None]*normal[:,None]
    thick=np.repeat(np.clip(h*.0051,.026,.116),4)[:,None]*[1.,.6,.12]
    verts=pts[:,:,None]+thick[:,:,None,None]*ring[:,None]
    j=np.arange(8)
    k=j//4*4+(j+1)%4
    faces=np.vstack((np.c_[j,k,k+4],np.c_[j,k+4,j+4]))[None]+np.arange(len(pts))[:,None,None]*12
    tex=np.clip(rand.normal(1,.08,(64,64,1))*[45,60,69],20,110).astype('uint8')
    uv=np.repeat(rand.random((len(pts),2)),12,axis=0)
    return verts.reshape(-1,3),faces.reshape(-1,3),uv,tex,np.tile(ring,(1,3,1)).reshape(-1,3)
def build():
    folder.mkdir(exist_ok=True)
    old=tiles.out
    tiles.out=folder
    total=read_json('Results/vegetation.json')['crowns']
    roots=inspect(base/'branches.glb')[0][:total*88].reshape(total,88,3)[:,:7].mean(1)+[0,0,.92]
    canopy=inspect(base/'canopy.glb')[0].reshape(total,-1,3)
    height=canopy[:,:,2].max(1)-roots[:,2]
    rad=np.ptp(canopy[:,:,:2],axis=1).mean(1)*.485
    d=np.linalg.norm(roots[:,:2]-eye,axis=1)/rad
    layers={}
    report={}
    forks=[]
    def record(key,root,h,r,n,k,stems=None):
        name=key+'.glb'
        src=out/name
        original,faces,_,img,_=inspect(src)
        pos,f,uv,norm=sprigs(root,h,r,n,k,stems is not None,habit)
        # Guard against any above-ground or below-grade errors from bending.
        p=pos.reshape(len(h),-1,3)
        assert pos.shape==original.shape and f.shape==faces.shape
        assert np.allclose(p[:,:,2].max(1),original.reshape(len(h),-1,3)[:,:,2].max(1),atol=.0005,rtol=0)
        p[:,:,2]=np.maximum(p[:,:,2],root[:,None,2]+.05*h[:,None])
        item=tiles.glb(name,pos,f,uv,img,norm)
        check,g,coords,atlas,_=inspect(folder/name)
        assert np.array_equal(img,atlas) and np.array_equal(f,g) and np.max(abs(check-pos))<.0003
        item['content']['uri']='BoughLab/'+name
        layers['CrownLab/'+name]=item
        if stems is not None and key in ['perimeter_0','perimeter_1']:
            pp,ff,vv,tt,nn=fork_mesh(root,h,stems,p)
            mesh=tiles.glb('limbs_'+key+'.glb',pp,ff,vv,tt,nn)
            inspect(folder/mesh['content']['uri'])
            mesh['content']['uri']='BoughLab/'+mesh['content']['uri']
            forks.append(mesh)
        report[key]=dict(trees=len(h),triangles=len(f),max_top_error_m=float(abs(check.reshape(len(h),-1,3)[:,:,2].max(1)-root[:,2]-h).max()))
        print(key,len(h),len(f),flush=True)
    try:
        for key,test,n,k in [('near',d<55,67,9),('middle',(d>=55)&(d<115),45,7),('far',d>=115,32,6)]:
            record('copse_'+key,roots[test],height[test],rad[test],n,k)
        root,h,r=groups()
        d=np.linalg.norm(root[:,:2]-eye,axis=1)
        angle=np.degrees(np.arctan2(eye[1]-root[:,1],eye[0]-root[:,0]))
        hero=(angle>6)&(angle<47)
        tier=np.select([(d<720)&hero,d<850,hero&(d<2350)],[0,1,2],default=3)
        stem=inspect(base/'Hybrid/stems.glb')[0].reshape(len(h),12,3)
        radius=r*np.random.default_rng(722607).uniform(.82,1.025,len(r))
        for i,(n,k) in enumerate([(47,7),(24,5),(16,4),(12,3)]):
            mask=tier==i
            record(f'perimeter_{i}',root[mask],h[mask],radius[mask],n,k,stem[mask])
    finally:tiles.out=old
    assert sum(m['trees'] for m in report.values())==5428 and len(forks)==2
    for prefix in ('','Cable','Shed','ShedCable'):
        for name in ('CopseLab','RoofLab','MeadowLab','RoofMeadowLab'):
            filename=prefix+name+'.json'
            t=read_json(base/filename)
            arr=t['root']['children']
            assert sum(item['content']['uri'] in layers for item in arr)==7
            arr[:]=[layers.get(a['content']['uri'],a) for a in arr]+forks
            save_json(base/('Bough'+filename),t)
    save_json(review/'BoughLab.json',dict(layers=report,fork_triangles=994*4*16))
if __name__=='__main__':build()
