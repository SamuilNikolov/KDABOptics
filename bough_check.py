"""Validate projected crown and branch envelopes in an orthographic diagnostic.
The silhouettes are geometry extents, not an in-engine foliage rendering."""
from bough_lab import out,folder,inspect,base,np,cv2,review,eye,groups
import csv
def study():
    root,h,r=groups()
    d=np.linalg.norm(root[:,:2]-eye,axis=1)
    a=np.degrees(np.arctan2(eye[1]-root[:,1],eye[0]-root[:,0]))
    hero=(d<720)&(a>6)&(a<47)
    use=hero
    root,h,r=root[use],h[use],r[use]
    stems=inspect(base/'Hybrid/stems.glb')[0].reshape(-1,12,3)[use]
    branches=inspect(folder/'limbs_perimeter_0.glb')[0].reshape(len(h),4,12,3)
    tips=branches[:,:,-4:].mean(axis=2)
    foot=branches[:,:,:4].mean(axis=2)
    trunk=stems[:,6:].mean(1)-stems[:,:6].mean(1)
    axis=trunk/np.linalg.norm(trunk,axis=1)[:,None]
    gap=np.linalg.norm(np.cross(foot-stems[:,:6].mean(1)[:,None],axis[:,None]),axis=2)
    assert gap.max()<.001
    pick=np.argsort(h/r)[::8]
    w=188;cell=209
    qa=np.full((cell*2+50,w*len(pick),3),244,'uint8')
    rows=[]
    for j,t in enumerate([out,folder]):
        p=inspect(t/'perimeter_0.glb')[0].reshape(len(h),-1,9,3)
        if j:
            # Fork tips use the curved spray's centroid.
            spacing=np.linalg.norm(tips[:,:,None]-p[:,None].mean(3),axis=-1).min(2)
            assert spacing.max()<.001
        for i in range(len(h)):
            y=(p[i,:,:,2]-root[i,2])/h[i]
            assert y.min()>0 and abs(y.max()-1)<.0001
            rows.append(dict(tree=i,variant=t.name,crown_base_m=round(float(y.min()*h[i]),2),
                spread_m=round(float(np.ptp(p[i,:,:,0])),2),height_m=round(float(h[i]),2),
                low_sprays=int((y.mean(1)<.34).sum())))
        for k,i in enumerate(pick):
            def view(x):
                scale=min(146/h[i],52/r[i])
                return np.rint((x-root[i])[...,[0,2]]*[scale,-scale]+[k*w+94,182+j*cell]).astype('int32')
            for leaf in view(p[i]):
                cv2.fillConvexPoly(qa,cv2.convexHull(leaf),(83,123,81))
            cv2.fillConvexPoly(qa,cv2.convexHull(view(stems[i])),(54,67,82))
            if j:
                for fork in view(branches[i].reshape(4,3,4,3)):
                    for m in (0,1):cv2.fillConvexPoly(qa,cv2.convexHull(fork[m:m+2].reshape(-1,2)),(55,77,123))
    for j,name in enumerate(['Original    /   outer geometry only','Boughs    /   branches highlighted']):
        cv2.putText(qa,name,(12,23+j*cell),cv2.FONT_HERSHEY_SIMPLEX,.55,(40,40,40),1,cv2.LINE_AA)
    with (review/'Review'/'branch_profile.csv').open('w',newline='') as f:
        c=csv.DictWriter(f,fieldnames=rows[0]);c.writeheader();c.writerows(rows)
    for t in [out,folder]:
        print(t.name,[round(float(np.median([row[key] for row in rows if row['variant']==t.name])),3) for key in ['height_m','spread_m','crown_base_m','low_sprays']])
    cv2.imencode('.png',qa)[1].tofile(review/'BoughCheck.png')
if __name__=='__main__':study()
