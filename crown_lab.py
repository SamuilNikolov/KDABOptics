"""Alternative foreground tree geometry. Retain root and crown summit per lidar tree."""
from hybrid_grove import base,folder,read_json,save_json,inspect,np,cv2,tiles,unit,crown_surfaces
from pathlib import Path
out=base/'CrownLab'
rng=np.random.default_rng(722607)

def sprigs(roots,h,r,n,children,outer=False,habit=None):
    # Forked sprays emerge in correlated groups along the outer limbs.
    a=np.arange(n)[None]*2.39996+rng.uniform(0,6.28,(len(h),1))
    v=(np.arange(n)[None]+rng.uniform(0,1,a.shape))/n
    a+=rng.normal(0,.18,a.shape)
    centre=rng.random((len(h),1))
    lobes=1+.13*np.sin(a*3+centre*8)+.08*np.cos(a*5+v*4)
    dist=(np.sin(v*np.pi)**.39)*rng.uniform(.41,.92,a.shape)*lobes
    z=.32+.13*centre+v*(.60-.13*centre)
    x=np.cos(a)*dist+.18*(centre-.5)*v
    y=np.sin(a)*dist+.085*np.sin(centre*6.28)*v
    if habit is not None:x,y,z=habit(a,v,dist,r,h)
    tip=np.stack([x,y,z],2)[:,:,None,:]
    # A whorl of outward secondary shoots and a pair of inner fans.
    size=(*a.shape,children)
    b=a[...,None]+np.arange(children)*2.39996+rng.normal(0,.24,size)
    rad=rng.uniform(.035,.24,size)
    flat=np.stack([np.cos(b),np.sin(b),np.zeros(size)],-1)
    offs=flat*rad[...,None]
    offs[...,2]=rng.normal(0,.056,size)+.11*rad
    unit_tip=tip+offs
    unit_tip[...,2]=np.clip(unit_tip[...,2],.20,1.01)
    scale=np.stack([r,r,h],1)
    p=unit_tip*scale[:,None,None,:]+roots[:,None,None,:]
    spread=np.clip((2.1/np.sqrt(n*children))*1.68,.121,.25)
    if outer:spread=np.clip(3.72/np.sqrt(n*children),.15,.56)
    w=r[:,None,None]*rng.uniform(.67,1.39,size)*spread
    length=w*rng.uniform(.60,1.07,size)
    if outer:length*=np.clip(.40*h/r,.85,1.48)[:,None,None]
    pitch=rng.uniform(-.52,1.28,size)
    across=np.stack([-np.sin(b),np.cos(b),np.zeros(size)],-1)*w[...,None]
    along=flat*np.sin(pitch)[...,None]
    along[...,2]=np.cos(pitch)
    along*=length[...,None]
    quads=np.stack([p-across-along,p+across-along,p+across+along,p-across+along],axis=-2)
    palette=rng.integers(0,4,(len(h),1,1))*4+np.clip((unit_tip[...,2]*4.8-.95+rng.normal(0,.78,size)).astype(int),0,3)
    uv=(np.stack([palette%4,palette//4],-1)[...,None,:]+[[.005,.995],[.995,.995],[.995,.005],[.005,.005]])/4
    pts,faces,coords,_=crown_surfaces(quads,uv)
    pts=pts.reshape(len(h),-1,3)
    low=roots[:,None,2]
    pts[:,:,2]=low+(pts[:,:,2]-low)*h[:,None]/(pts[:,:,2].max(1,keepdims=True)-low)
    assert np.max(abs(pts[:,:,2].max(1)-roots[:,2]-h))<1e-4
    canopy=(pts-roots[:,None])/scale[:,None]
    canopy[...,2]=(canopy[...,2]-.52)*1.5
    # Normals approximate a cluster's large-scale envelope with a smaller
    # contribution from secondary twigs. Face the outer side of each spray out.
    local=unit((pts.reshape(*size,9,3)-p[...,None,:])/w[...,None,None]+[0,0,.55])
    norm=unit(.62*unit(canopy+[0,0,.98])+.38*local.reshape(pts.shape))
    flip=(np.cross(across,along)*norm.reshape(*size,9,3).mean(-2)).sum(-1)<0
    sel=np.repeat(flip.reshape(-1),8)
    faces[sel]=faces[sel,::-1]
    return pts.reshape(-1,3),faces,coords,norm.reshape(-1,3)

def build():
    out.mkdir(exist_ok=True)
    atlas=cv2.imdecode(np.fromfile(folder/'Sprays.png',np.uint8),-1)
    # Higher cutoff near the rim keeps leaf bunches separate as mip levels blend.
    alpha=atlas[...,3]
    atlas[...,3]=np.where(alpha==255,255,np.minimum(alpha,88))
    atlas[:,:,:3]=np.clip(atlas[:,:,:3]*[.95,.97,.88]+[7,7,5],0,255).astype('uint8')
    total=read_json('Results/vegetation.json')['crowns']
    root=inspect(base/'branches.glb')[0][:total*88].reshape(total,88,3)[:,:7].mean(1)+[0,0,.92]
    canopy=inspect(base/'canopy.glb')[0].reshape(total,-1,3)
    h=canopy[:,:,2].max(1)-root[:,2]
    r=np.ptp(canopy[:,:,:2],axis=1).mean(1)*.485
    # Assign levels by angular size once. No popping when switching lenses.
    d=np.linalg.norm(root[:,:2]-[1416.29,413.61],axis=1)/r
    t=read_json(base/'RunwayLab.json')
    layers=t['root']['children']
    layers[:]=[a for a in layers if a['content']['uri']!='Hybrid/oak.glb']
    old=tiles.out
    try:
        tiles.out=out
        for key,test,n,k in [('near',d<55,67,9),('middle',(d>=55)&(d<115),45,7),('far',d>=115,32,6)]:
            pos,f,uv,norm=sprigs(root[test],h[test],r[test],n,k)
            name='copse_'+key+'.glb'
            node=tiles.glb(name,pos,f,uv,atlas,norm)
            assert np.max(np.abs(inspect(out/name)[0]-pos))<.0002
            node['content']['uri']='CrownLab/'+name
            layers.append(node)
            print(key,test.sum(),len(f))
    finally:tiles.out=old
    save_json(base/'CrownLab.json',t)
if __name__=='__main__':build()
