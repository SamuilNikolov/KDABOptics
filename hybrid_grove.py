"""Volumetric crowns tied to local USGS heights, with continuous outward normals."""
from hybrid_site import boundary,base,out,folder,signed,read_json,save_json,np,cv2,tiles
from audit_tiles import inspect
from nearfield import crown_surfaces
from sitegeo import roof_xy,geoid,enu
rng=np.random.default_rng(50491)
def atlas():
    # Individual compound twigs. Irregular lobes of fine leaflets, bright
    # undersides and occasional sun-facing yellow growth. No opaque canopy cap.
    n=512;im=np.zeros((n*4,n*4,4),np.uint8)
    colors=[[65,102,89],[47,90,86],[74,110,110],[68,105,96]]
    for i in range(16):
        tile=im[i//4*n:(i//4+1)*n,i%4*n:(i%4+1)*n]
        tint=np.array(colors[i//4])*(.87+.096*(i%4))
        tile[:,:,:3]=tint
        for a in np.arange(16)*2*np.pi/16+rng.uniform(-.16,.16,16):
            delta=np.array([np.cos(a),np.sin(a)])
            tip=delta*rng.uniform(127,212)+256
            cv2.line(tile,(256,256),tuple(tip.astype(int)),(43,62,71,255),4)
            for sign in (-1,1):
                for g in (.32,.52,.72,.91):
                    b=256+(tip-256)*g
                    end=b+np.array([np.cos(a+.85*sign),np.sin(a+.85*sign)])*rng.uniform(32,64)
                    cv2.line(tile,tuple(b.astype(int)),tuple(end.astype(int)),(56,76,76,255),2)
                    color=tint*rng.uniform(.58,1.28)*(.85+g*.29)
                    for j in range(43):
                        pt=b+(end-b)*rng.uniform(.08,1.25)+rng.normal(0,13,2)
                        if np.linalg.norm(pt-256)>235:continue
                        c=np.clip(color*rng.uniform(.70,1.28)+rng.normal(0,5,3),15,185)
                        cv2.ellipse(tile,tuple(pt.astype(int)),(int(rng.integers(5,14)),int(rng.integers(2,6))),rng.uniform(-80,80)+np.degrees(a),0,360,(*c,255),-1)
        # Give the interior a denser second layer with visible breaks at the rim.
        alpha=tile[:,:,3]
        buds=cv2.dilate(alpha,np.ones((7,7),np.uint8))
        tile[:,:,3]=np.maximum(alpha,(buds*.53).astype('uint8'))
    return im

def unit(a):return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-8)
def grow(root,h,r,count,far=False):
    N=len(root)
    size=(N,count)
    variety=rng.random((N,1))
    phase=rng.uniform(0,6.283,(N,1))
    az=phase+np.arange(count)*2.39996+rng.normal(0,.23,size)
    v=(np.arange(count)+rng.uniform(.05,.95,size))/count
    # A crown consists of asymmetric branch clusters, lofted over the trunk fork.
    # Broader lateral habit on mature trees and a deeper skirts on younger ones.
    bottom=(.14+.29*variety) if far else (.23+.24*variety)
    f=bottom+(.95-bottom)*v
    ridge=(np.sin(v*np.pi)**.46)*(1+.17*np.sin(az*3+phase)+.11*np.sin(az*7-phase))
    reach=r[:,None]*ridge*rng.uniform(.33,1.0,size)
    angle=az+np.sin(v*5)*.2
    u=np.stack([np.cos(angle),np.sin(angle)],-1)
    lean=rng.uniform(-.25,.25,(N,1,2))*r[:,None,None]*v[:,:,None]
    xy=root[:,None,:2]+reach[...,None]*u+lean
    z=root[:,2,None]+h[:,None]*f
    core=np.concatenate([xy,z[...,None]],-1)
    w=rng.uniform(.235,.50,size)*r[:,None]*(1.48 if far else 1.)
    l=w*rng.uniform(.65,1.12,size)
    a=az+1.57+rng.uniform(-1.25,1.25,size)
    tilt=rng.uniform(-1.24,.37,size)-.3*v
    across=np.stack([np.cos(a),np.sin(a),np.zeros(size)],-1)*w[...,None]
    along=np.stack([np.sin(a)*np.sin(tilt),-np.cos(a)*np.sin(tilt),np.cos(tilt)],-1)*l[...,None]
    blades=np.stack([core-across-along,core+across-along,core+across+along,core-across+along],axis=2)
    variant=rng.integers(0,4,(N,1))*4+np.clip((v*3.7+rng.normal(0,.67,size)).astype(int),0,3)
    uv=(np.stack([variant%4,variant//4],-1)[:,:,None,:]+[[.005,.995],[.995,.995],[.995,.005],[.005,.005]])/4
    pts,faces,coords,normals=crown_surfaces(blades,uv)
    pts=pts.reshape(N,-1,3)
    dz=pts[:,:,2]-root[:,2,None]
    dz*=h[:,None]/dz.max(1)[:,None]
    pts[:,:,2]=dz+root[:,2,None]
    assert abs(pts[:,:,2].max(1)-root[:,2]-h).max()<.0001
    center=root+np.c_[np.zeros((N,2)),.56*h]
    norm=unit((pts-center[:,None,:])/np.stack([r,r,h*.38],1)[:,None]+[0,0,.85])
    normals=normals.reshape(norm.shape)
    normals=np.where((normals*norm).sum(-1,keepdims=True)<0,-normals,normals)
    return pts.reshape(-1,3),faces,coords,unit(.86*norm+.4*normals).reshape(-1,3)

def stems_for_belt(points,h):
    """Tapered stems spanning the lidar bases and the interior of each crown."""
    n=len(h)
    az=np.arange(6)*np.pi/3+rng.uniform(-.4,.4,(n,1))
    ring=np.stack([np.cos(az),np.sin(az),np.zeros_like(az)],-1)
    radius=np.clip(h*rng.uniform(.009,.021,n),.08,.39)
    start=points[:,None,:]+ring*radius[:,None,None]-[0,0,1.]
    offset=np.c_[rng.normal(0,.028,(n,2)),rng.uniform(.58,.73,n)]*h[:,None]
    stop=points[:,None,:]+ring*radius[:,None,None]*.41+offset[:,None,:]
    pos=np.concatenate([start,stop],1)
    a=np.arange(6);b=(a+1)%6
    f=np.vstack([np.c_[a,b,b+6],np.c_[a,b+6,a+6]])[None]+np.arange(n)[:,None,None]*12
    uv=np.repeat(rng.random((n,2)),12,axis=0)
    texture=np.clip(rng.normal(1,.19,(32,32,1))*[52,65,71],20,105).astype('uint8')
    return tiles.glb('stems.glb',pos.reshape(-1,3),f.reshape(-1,3),uv,texture,np.tile(ring,(1,2,1)).reshape(-1,3))

def build():
    atlas_img=atlas()
    cv2.imencode('.png',atlas_img)[1].tofile(folder/'Sprays.png')
    stems=inspect(base/'branches.glb')[0]
    trees=read_json('Results/vegetation.json')['crowns']
    root=stems[:trees*88].reshape(trees,88,3)[:,:7,:].mean(1)+[0,0,.92]
    canopy=inspect(base/'canopy.glb')[0].reshape(trees,-1,3)
    h=canopy[:,:,2].max(1)-root[:,2]
    r=np.ptp(canopy[:,:,:2],axis=1).mean(1)*.485
    p=inspect(base/'groves.glb')[0].reshape(2,-1,4,3)[0]
    base2=p[:,:2].mean(1)
    radius=np.linalg.norm(p[:,0]-p[:,1],axis=1)*.465
    height=p[:,2,2]-base2[:,2]
    use=(signed(base2[:,:2])>9)&(height>1.6)&(radius>.5)
    south=use&(base2[:,1]<-515)&(base2[:,0]>-465)&(base2[:,0]<535)
    rest=use&~south
    layers=[]
    previous=tiles.out
    try:
        tiles.out=out
        for label,points,high,rad,branches,distant in [
            ('oak',root,h,r,112,False),('belt',base2[rest],height[rest],radius[rest],17,True),
            ('south',base2[south],height[south],radius[south],37,True)]:
            pos,faces,uv,norm=grow(points,high,rad,branches,distant)
            # The masked canopy shader reads its own leaf texture and
            # bypasses the glTF base color multiplier. Set reflectance
            # when synthesizing each atlas, retaining the fine alpha mask.
            leaf=atlas_img.copy()
            gain=[.68,.59,.58] if distant else [.89,.79,.78]
            leaf[:,:,:3]=np.rint(leaf[:,:,:3]*np.array(gain,dtype='f')).astype('uint8')
            node=tiles.glb(label+'.glb',pos,faces,uv,leaf,norm)
            restored=inspect(out/(label+'.glb'))[0]
            assert np.max(abs(restored-pos))<.0002
            node['content']['uri']='Hybrid/'+label+'.glb'
            layers.append(node)
            print(label,len(points),len(faces),flush=True)
        node=stems_for_belt(base2[use],height[use])
        node['content']['uri']='Hybrid/stems.glb'
        layers.append(node)
    finally:tiles.out=previous
    t=read_json(base/'Hybrid.json')
    t['root']['children']=[q for q in t['root']['children'] if q['content']['uri'] not in ('canopy.glb','Hybrid/woodland.glb','Hybrid/oak.glb','Hybrid/belt.glb','Hybrid/south.glb','Hybrid/stems.glb')]+layers
    save_json(base/'Hybrid.json',t)
    meta=read_json(folder/'Inset.json')
    meta['tiles']=len(t['root']['children'])
    save_json(folder/'Inset.json',meta)
    save_json(folder/'Grove.json',dict(near=len(root),outer=int(rest.sum()),south=int(south.sum()),near_clusters=112,outer_clusters=17,south_clusters=37))
if __name__=='__main__':build()
