"""Optional weathered metal on local park geometry. No displacement or inferred buildings."""
from hybrid_site import base,tiles,read_json,save_json
from audit_tiles import inspect
from roof_finish_lab import material
from surface_probe import parts
import numpy as np,cv2
cv2.setNumThreads(1)
rng=np.random.default_rng(37605)
dest=base/'ParkLab'
def field(h,w,r,c):
    return cv2.resize(rng.standard_normal((r,c),dtype='f'),(w,h),interpolation=cv2.INTER_CUBIC)
def roof(a,b,c,d,tone,pitch):
    w,h=2032,240
    width,depth=np.linalg.norm(c-b),np.linalg.norm(b-a)
    x=np.linspace(0,width,w,dtype='f')[None,:]
    y=np.linspace(0,depth,h,dtype='f')[:,None]
    down=y/depth if b[2]<a[2] else 1.-y/depth
    panel=x/pitch-.18/pitch
    offset=(panel+.5)%1-.5
    age=np.clip(.48+.22*field(h,w,6,17)+.09*field(h,w,13,94),0,1)
    tarnish=field(h,w,4,round(width*2.4))*(5+3*down)
    edge=np.minimum(np.minimum(x,width-x),np.minimum(y,depth-y))
    seam=26*np.exp(-abs(offset)/.056)
    variance=rng.normal(0,6,int(width/pitch)+4)[np.floor(panel).astype(int)+1]
    age+=.25*down**3
    streaks=field(h,w,8,round(width*4))*3
    shade=tarnish+variance+streaks-23*age-seam-9*np.exp(-edge/.34)
    # Small lap joints, a few panels in a lighter repair tone.
    shade-=15*(abs((y+.15)%5-.05)<.042)
    shade+=16*(np.floor(panel+7)%39==1)
    color=np.clip(shade[:,:,None]+tone+np.array([6,6,5]),36,237).astype('uint8')
    rough=np.clip(125+age*72+tarnish,100,228).astype('uint8')
    return color,rough

def build():
    input_file=base/'Hybrid/park.glb'
    _,p,f,uv=next(parts(input_file))
    tex=inspect(input_file)[3]
    assert tex.shape==(4096,2048,3)
    atlas=np.full((4096,4096,3),118,'uint8')
    atlas[:,:2048]=tex
    mask=np.full((4096,4096),205,'uint8')
    mask[3072:3328,:1024]=73
    def assign(x,y,img,rough):
        h,w=img.shape[:2]
        for big,patch in [(atlas,img),(mask,rough)]:
            big[y:y+h+16,x:x+w+16]=cv2.copyMakeBorder(patch,8,8,8,8,cv2.BORDER_REPLICATE)
    assert np.all(f.reshape(-1,6)==np.arange(len(p)).reshape(-1,4)[:,[0,1,2,0,2,3]])
    coords=uv.reshape(-1,4,2)*[2048,4096]
    geom=p.reshape(-1,4,3)
    old=coords.copy()
    ids=[0,87,972,1185,2746,3050,5152,5423,8857,11012,14213]
    for row,j in enumerate(ids):
        y=int(old[j,0,1])
        assert y in [4,260,516]
        tone=tex[y+25:y+218,80:1910].mean((0,1))
        color,rough=roof(*geom[j],tone,.78 if j in [0,87,972,1185,14213] else .92)
        assign(2048,256*row,color,rough)
        coords[j]=[2056,256*row+8]+np.array([[0,0],[0,240],[2032,240],[2032,0]])
    # Each hangar opening comprises four tall panels. Vary their paint,
    # retain the individual original door trim, glazing and bay numbers.
    span=np.linalg.norm(geom[:,1]-geom[:,0],axis=1)
    height=np.abs(geom[:,2,2]-geom[:,0,2])
    doors=np.flatnonzero((old[:,0,1]==2566)&(old[:,0,0]<1024)&(height>4.9)&
                        (span>2.4)&(span<5.1)&(np.arange(len(p)//4)<2746))
    assert len(doors)>10
    for i in range(8):
        tint=tex[2566:3066,(i%2)*512+6:(i%2)*512+506]
        q=cv2.resize(tint,(496,496),interpolation=cv2.INTER_AREA)
        h,w=q.shape[:2]
        y=np.arange(h)[:,None]/h
        x=np.arange(w)[None,:]/w
        drips=field(h,w,3,125)*(4+7*y)+field(h,w,4,7)*5
        runoff=24*np.exp(-y/.07)+23*np.exp(-(1-y)/.11)
        shade=drips-runoff-16*np.exp(-abs(y-.286)/.034)
        shade-=23*np.exp(-np.minimum(x,1-x)/.04)
        shade+=rng.uniform(-8,10)
        patch=np.clip(q.astype('f')+shade[:,:,None],32,244).astype('uint8')
        rough=np.clip(172+drips+runoff,99,225).astype('uint8')
        assign(2048+512*(i%4),2816+512*(i//4),patch,rough)
    for j in doors:
        variant=int(rng.integers(4))*2+int(old[j,0,0]//512)
        coords[j]=[2056+512*(variant%4),2824+512*(variant//4)]+(old[j]-old[j].min(0))*(496/500)
    assert np.all((coords>0)&(coords<4096))
    dest.mkdir(exist_ok=True)
    prev=tiles.out
    try:
        tiles.out=dest
        tiles.glb('park.glb',p,f,coords.reshape(-1,2)/4096,atlas)
        material(dest/'park.glb',mask)
    finally:tiles.out=prev
    q,g,v,img,_=inspect(dest/'park.glb')
    assert np.array_equal(p,q) and np.array_equal(f,g)
    assert np.array_equal(atlas,img) and np.allclose(v*4096,coords.reshape(-1,2))
    names=[x for x in base.glob('*Shed*Lab.json') if not x.name.startswith('Park')]
    assert len(names)==128
    for src in names:
        data=read_json(src)
        node,=[a for a in data['root']['children'] if a['content']['uri']=='Hybrid/park.glb']
        node['content']['uri']='ParkLab/park.glb'
        save_json(base/('Park'+src.name),data)
    print('roofs',len(ids),'panels',len(doors),'verified unchanged vertices',len(p),'manifests',len(names))
if __name__=='__main__':build()
