"""Replace coarse outer clusters using multi-scale branch geometry along runway rays."""
from crown_survey import groups
from crown_lab import *
def build():
    root,h,r=groups()
    t=read_json(base/'CrownLab.json')
    arr=t['root']['children']
    arr[:]=[item for item in arr if item['content']['uri'] not in ('Hybrid/belt.glb','Hybrid/south.glb')]
    d=np.linalg.norm(root[:,:2]-[1416.29,413.61],axis=1)
    az=np.degrees(np.arctan2(413.61-root[:,1],1416.29-root[:,0]))
    hero=(az>6)&(az<47)
    tier=np.select([(d<720)&hero,(d<850),hero&(d<2350)],[0,1,2],default=3)
    # Maintain the lidar elevations. Within the derived canopy envelope,
    # vary the width of mature crowns to soften the old fixed-radius cutoff.
    rad=r*rng.uniform(.82,1.025,len(r))
    raw=cv2.imdecode(np.fromfile(folder/'Sprays.png',np.uint8),-1)
    old=tiles.out
    report={}
    try:
        tiles.out=out
        for i,(n,k) in enumerate([(47,7),(24,5),(16,4),(12,3)]):
            use=tier==i
            if not use.any():continue
            img=cv2.resize(raw,(1024,1024),interpolation=cv2.INTER_AREA)
            img[:,:,:3]=np.clip(img[:,:,:3]*np.array([.85,.84,.77])+[7,5,6],0,255)
            pos,f,uv,norm=sprigs(root[use],h[use],rad[use],n,k,True)
            name='perimeter_'+str(i)+'.glb'
            node=tiles.glb(name,pos,f,uv,img,norm)
            assert np.max(abs(inspect(out/name)[0]-pos))<.0002
            node['content']['uri']='CrownLab/'+name
            arr.append(node)
            report[name]=dict(trees=int(use.sum()),triangles=len(f),sprays=n*k)
            print(name,report[name],flush=True)
    finally:tiles.out=old
    assert sum(q['trees'] for q in report.values())==5014
    save_json(base/'CopseLab.json',t)
    save_json(folder/'Perimeter.json',report)
if __name__=='__main__':build()
