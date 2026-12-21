"""Create matching low tufts on the existing tested seeds. No streamed data."""
from mow_lab import *
import meadow_lab
from ground import Ground
from itertools import product
def samples():
    meadow_lab.rng=np.random.default_rng(322615)
    sources=read_json(qa/'Meadow.json')['sources']
    q=[];colors=[]
    for layer in read_json(base/'CopseLab.json')['root']['children']:
        name=layer['content']['uri']
        if not name.startswith('Hybrid/surface_'):continue
        pts=meadow_lab.seed(base/name)
        if pts is None or not len(pts):continue
        assert len(pts)==sources[name]
        p,_,uv,img,_=inspect(base/name)
        a=mapping(p,uv)
        st=(pts[:,:2]-a[2])@np.linalg.inv(a[:2])
        coords=np.clip(st*[img.shape[1],img.shape[0]],0,[img.shape[1]-1,img.shape[0]-1]).astype(int)
        bgr=cv2.GaussianBlur(img,(5,5),1.3)[coords[:,1],coords[:,0]]
        q.append(pts);colors.append(bgr)
    pts=np.concatenate(q)
    assert len(pts)==229538 and np.max(abs(Ground().z(pts[:,:2])-pts[:,2]))<.008
    return pts,np.concatenate(colors).astype('f')
def build():
    pts,bgr=samples()
    # Match each seed to its sector's approximate colour and brightness.
    palette=np.array([[g-22-9*j,g,g-15+9*i] for g in np.arange(86,179,13) for i,j in product([0,1],[0,1])])
    assert len(palette)==32
    from scipy.spatial import cKDTree
    delta,group=cKDTree(palette).query(bgr)
    old=tiles.out
    tiles.out=out
    report=dict(ground_points=len(pts),median_color_gap=round(float(np.median(delta)),3))
    try:
        for k,use in enumerate((pts[:,1]>142,pts[:,1]<=142)):
            name=f'turf{k}.glb'
            p,f,uv,source,_=inspect(base/'MeadowLab'/name)
            oldpos=p.reshape(-1,4,3)
            q=pts[use]
            assert np.max(abs(oldpos[:,:2].mean(1)+[0,0,.045]-q))<.0003
            # Short clippings and small groups of uncut grass, pitched away
            # from the stem in a range of azimuths. Keep the lit face upwards.
            n=len(q)
            theta=rng.uniform(-np.pi,np.pi,n)
            w=rng.uniform(.06,.245,n)
            h=rng.uniform(.035,.084,n)
            side=np.c_[np.cos(theta)*w,np.sin(theta)*w,np.zeros(n)]
            perp=np.c_[-np.sin(theta),np.cos(theta),np.zeros(n)]
            bottom=q-[0,0,.022]
            top=q+perp*h[:,None]*1.12
            top[:,2]+=h
            xyz=np.stack([bottom-side,bottom+side,top+side,top-side],1).reshape(-1,3)
            assert reject_lanes(xyz[:,:2]).all()
            norm=-.15*perp
            norm[:,2]=np.sqrt(1.-.15**2)
            normal=np.repeat(norm,4,axis=0)
            idx=group[use]
            coords=(np.stack([idx%4,idx//4],1)[:,None,:]+[[.01,.99],[.99,.99],[.99,.01],[.01,.01]])/[4,8]
            tex=np.tile(source,(1,2,1))
            for i,color in enumerate(palette):
                a,b=divmod(i,4)
                swatch=tex[a*64:a*64+64,b*512:b*512+512]
                src=swatch[:,:,:3].astype('f')
                brightness=src.mean(2)
                scale=brightness/np.maximum(1.,brightness[swatch[:,:,3]>128].mean())
                swatch[:,:,:3]=np.clip(color*(1.02+.53*(scale[:,:,None]-1.)),0,248)
            node=tiles.glb(name,xyz,f,coords.reshape(-1,2),tex,normal)
            test,faces,v,atlas,_=inspect(out/name)
            assert np.max(abs(test-xyz))<.0003 and np.array_equal(faces,f) and np.array_equal(tex,atlas)
            node['content']['uri']='MownLab/'+name
            report[name]=dict(node=node,tufts=n,minimum_height=float(h.min()),maximum_height=float(h.max()))
    finally:tiles.out=old
    save_json(qa/'ShortTufts.json',report)
    return report
def register(report):
    covered=read_json(qa/'MownSurfaces.json')
    total=0
    for prefix in product(('','Woodline'),('','Bough'),('','Shed'),('','Cable')):
        for stem in ['CopseLab','RoofLab','MeadowLab','RoofMeadowLab']:
            filename=''.join(prefix)+stem+'.json'
            doc=read_json(base/filename)
            layers=doc['root']['children']
            count=0
            for i,layer in enumerate(layers):
                k=layer['content']['uri']
                if k in covered:
                    layer['content']['uri']='MownLab/'+Path(k).name
                    count+=1
                if k.startswith('MeadowLab/turf'):
                    layers[i]=report[Path(k).name]['node']
            assert count==len(covered)
            assert all((base/item['content']['uri']).is_file() for item in layers)
            save_json(base/('Mown'+filename),doc)
            total+=1
    print('Verified',total,'manifests with',report['ground_points'],'tufts at unchanged bases. Palette median error',report['median_color_gap'])
if __name__=='__main__':register(build())
