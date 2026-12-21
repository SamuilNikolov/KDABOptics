"""Supplement low-detail distant vegetation with independent USGS coverage.
Limit to district forest cells outside the existing campus tree layer and
preserve the surveyed local envelope, without altering streamed geometry."""
from crown_lab import out,base,sprigs,read_json,save_json,inspect,tiles,np,cv2
from hybrid_grove import signed,stems_for_belt
from bough_lab import habit,eye
from scipy.spatial import cKDTree
cv2.setNumThreads(1)
def build():
    p=inspect(base/'groves.glb')[0].reshape(2,-1,4,3)[0]
    root=p[:,:2].mean(1)
    h=p[:,2,2]-root[:,2]
    r=np.linalg.norm(p[:,0]-p[:,1],axis=1)*.465
    bearing=np.degrees(np.arctan2(eye[1]-root[:,1],eye[0]-root[:,0]))
    dist=np.linalg.norm(root[:,:2]-eye,axis=1)
    keep=(bearing>6)&(bearing<24)&(dist>3250)&(h>8)&(h<29)&(r>1.5)
    cond=signed(root[keep,:2])<=9
    root,h,r=root[keep][cond],h[keep][cond],r[keep][cond]
    d=np.load('Data/Lidar/district.npy',mmap_mode='r')
    west=d[(d[:,0]<-1500)&(d[:,1]>-1600)&(d[:,1]<200)]
    # Discard isolated high returns and locations near building returns.
    tops=west[(west[:,3]==1)&(west[:,2]>5)&(west[:,2]<32),:3]
    tree=cKDTree(tops)
    support=tree.query_ball_point(root+np.c_[np.zeros((len(h),2)),h-1.],6.5,return_length=True)
    roof=cKDTree(west[west[:,3]==6,:2]).query(root[:,:2])[0]
    good=(roof>9.)&(support>=6)
    root,h,r=root[good],h[good],r[good]
    assert 100<len(root)<2000
    # Bound the crown by the original footprint to keep scripted clearances.
    v,f,uv,n=sprigs(root,h,r*.84,17,4,True,habit)
    pts=v.reshape(len(h),-1,3)
    margin=pts[:,:,:2]-root[:,None,:2]
    scale=np.maximum(1.,np.linalg.norm(margin,axis=2).max(1)/r)
    pts[:,:,:2]=root[:,None,:2]+margin/scale[:,None,None]
    pts[:,:,2]=np.maximum(pts[:,:,2],root[:,None,2]+.09*h[:,None])
    atlas=inspect(out/'perimeter_2.glb')[3]
    dest=base/'WoodlineLab'
    dest.mkdir(exist_ok=True)
    old=tiles.out
    try:
        tiles.out=dest
        branches=stems_for_belt(root,h)
        crowns=tiles.glb('woodline.glb',v,f,uv,atlas,n)
    finally:tiles.out=old
    check=inspect(dest/'woodline.glb')[0].reshape(len(h),-1,3)
    assert abs(check[:,:,2].max(1)-root[:,2]-h).max()<.0003
    assert (np.linalg.norm(check[:,:,:2]-root[:,None,:2],axis=2).max(1)<=r+.0003).all()
    for node in [branches,crowns]:node['content']['uri']='WoodlineLab/'+node['content']['uri']
    files=list(base.glob('*CopseLab.json'))+list(base.glob('*RoofLab.json'))+list(base.glob('*MeadowLab.json'))
    files=[p for p in files if not p.name.startswith('Woodline')]
    assert len(files)==32
    for path in files:
        t=read_json(path)
        assert all('WoodlineLab/' not in q['content']['uri'] for q in t['root']['children'])
        t['root']['children'].extend([branches,crowns])
        save_json(base/('Woodline'+path.name),t)
    data=dict(cells=len(h),faces=len(f)+12*len(h),min_support=int(support[good].min()),min_building_gap_m=float(roof[good].min()),max_z=float((root[:,2]+h).max()))
    save_json('Results/Overnight/Woodline.json',data)
    print(data)
if __name__=='__main__':build()
