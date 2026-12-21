"""Retain original district height and radius limits, add crowns on oblique views."""
from scenery_scan import np,cv2,save_json,inspect,out,original,read_json
from grandstand import fit,basis,center
from sitegeo import enu,roof_xy,geoid

def leaf_tiles(texture):
    # The new overhead canopy textures include gaps and smaller rough lobes.
    rng=np.random.default_rng(11709)
    W=512
    atlas=np.zeros_like(texture)
    x,y=np.meshgrid(np.linspace(-1,1,W),np.linspace(-1,1,W))
    radius=np.hypot(x,y);ang=np.arctan2(y,x)
    for k in range(16):
        sl=np.s_[k//4*W:k//4*W+W,k%4*W:k%4*W+W]
        group=texture[sl]
        leaf=np.median(group[group[:,:,3]>240,:3],axis=0)
        def noise(n):return cv2.resize(rng.standard_normal((n,n),dtype='f'),(W,W),interpolation=cv2.INTER_CUBIC)
        large,small,fine,grain=noise(13),noise(38),noise(138),noise(452)
        shape=.87+.05*np.cos(ang*5+k)+.04*np.sin(ang*11+k*.69)+large*.06+small*.034+fine*.052+grain*.034
        buds=large*.69+small*.48+fine*.43+grain*.36
        opacity=np.clip((shape-radius)*24,0.,1.)*np.clip(3*(buds+2.3),0.,1.)
        shade=buds*12+16-32*radius**2
        atlas[sl][:,:,:3]=np.clip(leaf[None,None,:]+shade[:,:,None],21,159).astype('uint8')
        atlas[sl][:,:,3]=(255*opacity).astype('uint8')
    return np.vstack([texture,atlas])

def build(glb):
    v,f,uv,atlas,n=inspect(original/'groves.glb')
    assert n==1 and len(v)%8==0
    count=len(v)//8
    assert count==read_json('Results/groves.json')['crowns']
    old=v.reshape(2,count,4,3)
    root=(old[0,:,0]+old[0,:,1])*.5
    width=np.linalg.norm(old[0,:,0]-old[0,:,1],axis=1)
    height=old[0,:,2,2]-root[:,2]
    assert np.allclose(root,(old[1,:,0]+old[1,:,1])*.5,atol=.0004)
    x,y=((root[:,:2]-center)@basis.T).T
    offset=y-fit()[0](x)
    retain=~((x>=-518)&(x<=523)&(offset>-26)&(offset<46))
    sites=old[:,retain].reshape(-1,3)
    coords=uv.reshape(2,count,4,2)[:,retain].reshape(-1,2)*[1.,.5]
    idx=f[:4*int(retain.sum())]
    assert idx.max()==len(sites)-1
    camera=enu(*roof_xy,22.38+geoid)
    distance=np.linalg.norm(root[:,:2]-camera[:2],axis=1)
    inside=(abs(root[:,0])<2080)&(abs(root[:,1])<1120)
    use=retain&(inside|(distance<1450))
    t=int(use.sum());rng=np.random.default_rng(1818)
    shade=np.floor(uv.reshape(2,count,4,2)[0,use,0]*4)
    angle=np.arange(8)[None,:]*np.pi/4.+rng.uniform(0,2*np.pi,(t,1))
    direction=np.stack([np.cos(angle),np.sin(angle)],axis=2)
    phase=rng.uniform(.89,1.,(t,8,1))
    # Stay strictly within the swept radius used in the route clearance check.
    extent=width[use,None,None]*.5*phase
    peak=rng.uniform(.93,.988,(t,1))
    edge=rng.uniform(.51,.68,(t,8))
    inner=rng.uniform(.76,.91,(t,8))
    unit=np.concatenate([np.zeros((t,1,2)),direction*.49,direction],axis=1)
    xy=np.concatenate([np.zeros((t,1,2)),direction*.48*extent,direction*extent],axis=1)
    h=np.concatenate([peak,inner,edge],axis=1)*height[use,None]
    new=root[use,None,:]+np.concatenate([xy,h[:,:,None]],axis=2)
    texcoord=(shade[:,None,:]+.5+unit*[.48,-.48])/[4.,8.]+[0.,.5]
    delta=new-root[use,None,:]
    assert np.max(np.linalg.norm(delta[:,:,:2],axis=2)-width[use,None]*.5)<.00001
    assert np.max(delta[:,:,2]-height[use,None])<0
    face=[]
    for j in range(8):
        a,b=j+1,(j+1)%8+1
        face.extend([[0,a,b],[a,a+8,b+8],[a,b+8,b]])
    crowns=len(sites)+np.array(face)[None,:,:]+17*np.arange(t)[:,None,None]
    verts=np.vstack((sites,new.reshape(-1,3)))
    uv=np.vstack((coords,texcoord.reshape(-1,2)))
    faces=np.vstack((idx,crowns.reshape(-1,3)))
    print('Canopy',count,t,len(verts),len(faces),flush=True)
    save_json(out/'canopy.json',dict(original=count,remaining=int(retain.sum()),higher_detail=t,
        removed_at_stand=int((~retain).sum()),triangles=len(faces),height_excess_m=float(np.max(delta[:,:,2]-height[use,None]))))
    return glb('woodland.glb',verts,faces,uv,leaf_tiles(atlas))
