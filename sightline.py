"""Post-hoc occlusion probe against the actual local GLBs. No input to the detector.
The fraction of hull vertices obstructed is not a fraction of silhouette area.
"""
from sitegeo import ROOT,np,read_json,save_json
from audit_tiles import out as tiles,inspect
from flight import Fleet
from optics import axes
from airframe_pose import posed_hull,animation
from numba import njit
from collections import Counter
from study_images import image,lens_image
import sys,zlib
from range_score import out

def bvh(p,f):
    # Order triangles by interleaved centroid coordinates. Build a packed,
    # complete binary hierarchy over groups of eight consecutive triangles.
    xyz=p[f].mean(1)
    xyz=((xyz-xyz.min(0))*65535/(np.ptp(xyz,axis=0)+.00001)).astype('u8')
    code=np.zeros(len(f),'u8')
    for i in range(16):
        for j in range(3):code|=((xyz[:,j]>>i)&1)<<(3*i+j)
    indices=np.ascontiguousarray(f[code.argsort()])
    nodes=1
    while nodes*8<len(indices):nodes*=2
    bounds=np.full((nodes*2,6),np.inf)
    bounds[:,3:]=-np.inf
    groups=np.arange(0,len(f),8)
    t=p[indices]
    bounds[nodes:nodes+len(groups),:3]=np.minimum.reduceat(t.min(1),groups)
    bounds[nodes:nodes+len(groups),3:]=np.maximum.reduceat(t.max(1),groups)
    while nodes>1:
        a,b=bounds[nodes::2][:nodes//2],bounds[nodes+1::2][:nodes//2]
        bounds[nodes//2:nodes,:3]=np.minimum(a[:,:3],b[:,:3])
        bounds[nodes//2:nodes,3:]=np.maximum(a[:,3:],b[:,3:])
        nodes//=2
    return indices,bounds

@njit(cache=True)
def trace(eye,rays,dist,hits,tag,p,faces,uv,alpha,tree):
    n=len(tree)//2
    stack=np.empty(48,np.int64)
    for i in range(len(rays)):
        dx,dy,dz=rays[i]
        size=1
        stack[0]=1
        while size:
            size-=1
            node=stack[size]
            if tree[node,0]>tree[node,3]:continue
            near=.001
            far=dist[i]
            for j in range(3):
                a=tree[node,j]-eye[j]
                b=tree[node,j+3]-eye[j]
                d=rays[i,j]
                if abs(d)<1.e-12:
                    if a>0 or b<0:far=-1.
                else:
                    near=max(near,min(a/d,b/d))
                    far=min(far,max(a/d,b/d))
                if near>far:break
            if near>far:continue
            if node<n:
                stack[size]=2*node
                stack[size+1]=2*node+1
                size+=2
                continue
            first=8*(node-n)
            for k in range(first,min(first+8,len(faces))):
                a,b,c=faces[k]
                ax,ay,az=p[a]
                bx,by,bz=p[b,0]-ax,p[b,1]-ay,p[b,2]-az
                cx,cy,cz=p[c,0]-ax,p[c,1]-ay,p[c,2]-az
                px,py,pz=dy*cz-dz*cy,dz*cx-dx*cz,dx*cy-dy*cx
                det=px*bx+py*by+pz*bz
                if abs(det)<1e-12:continue
                x,y,z=eye[0]-ax,eye[1]-ay,eye[2]-az
                u=(px*x+py*y+pz*z)/det
                if u<0 or u>1:continue
                qx,qy,qz=y*bz-z*by,z*bx-x*bz,x*by-y*bx
                v=(dx*qx+dy*qy+dz*qz)/det
                if v<0 or v+u>1:continue
                distance=(cx*qx+cy*qy+cz*qz)/det
                if distance<=.001 or distance>=dist[i]:continue
                if len(alpha):
                    col=int((u*uv[b,0]+v*uv[c,0]+(1-u-v)*uv[a,0])*alpha.shape[1])
                    row=int((u*uv[b,1]+v*uv[c,1]+(1-u-v)*uv[a,1])*alpha.shape[0])
                    if alpha[row%alpha.shape[0],col%alpha.shape[1]]<128:continue
                dist[i]=distance
                hits[i]=tag

def exercise():
    p=np.array([[2,-1,-1],[2,1,-1],[2,0,1]],float)
    f,tree=bvh(p,np.array([[0,1,2]]*19,'u4'))
    for mask,expected in [(np.empty((0,0),'B'),[7,0,0,0]),(np.zeros((1,1),'B'),[0]*4)]:
        d=np.array([3,1,3,3],float)
        hit=np.zeros(4,'i')
        trace(np.zeros(3),np.array([[1,0,0],[1,0,0],[0,1,0],[-1,0,0]],float),d,hit,7,p,f,np.zeros((3,2),'f'),mask,tree)
        assert hit.tolist()==expected
        if not mask.size:assert d[0]==2

def evaluate(folder,source=None):
    scores=read_json(folder/'summary.json')['clips']
    windows=[read_json(folder/f'{i:02d}.json') for i in range(len(scores))]
    fleet=Fleet()
    eye=np.array(windows[0]['calibration']['cameras']['cam0']['enu'])
    stacks=[]
    for q,w in zip(scores,windows):
        assert all(np.linalg.norm(eye-c['enu'])<1.e-5 for c in w['calibration']['cameras'].values())
        name=q['subject']
        spec=fleet.info[name]
        t=w['rows'][19]['t']
        row=fleet.at(t)[name]
        pose=animation(name,spec,t+spec['offset'])
        shape=posed_hull(name,pose['gear'],pose['shaft_deg'])
        stacks.append(shape@axes(*row[3:])+row[:3]-eye)
    sizes=np.cumsum([0]+list(map(len,stacks)))
    vectors=np.vstack(stacks)
    d=np.linalg.norm(vectors,axis=1)
    rays=vectors/d[:,None]
    # Tolerance avoids counting a contact vertex as a terrain obstruction.
    d-=.02
    hit=np.zeros(len(rays),'i')
    names=['open']
    for node in read_json(tiles/'tileset.json')['root']['children']:
        key=node['content']['uri']
        p,f,uv,tex,_=inspect(tiles/key)
        mask=np.ascontiguousarray(tex[:,:,3]) if tex.shape[2]==4 else np.empty((0,0),'B')
        tri,tree=bvh(p,f)
        trace(eye,rays,d,hit,len(names),p,tri,uv,mask,tree)
        names.append(key)
    # Estimate the static background from the other time windows. Crop first
    # to keep memory bounded. No background is used in image tracking.
    pool=[[] for _ in scores]
    for index,w in enumerate(windows):
        rgb,_=image((source or folder)/f'{index:02d}.png')
        assert zlib.crc32(rgb)==w['rows'][19]['crc']
        for j,q in enumerate(scores):
            box=q['preview']
            if not box:continue
            x,y=np.rint(box['center']).astype(int)
            im=lens_image(rgb,box['camera'])
            r=int(np.ceil(box['size']/2))+2
            pool[j].append(im[max(0,y-r):y+r+1,max(0,x-r):x+r+1].copy())
    results=[]
    for j,q in enumerate(scores):
        sl=slice(sizes[j],sizes[j+1])
        arr=hit[sl]
        counts=Counter(names[k] for k in arr)
        blockers=arr!=0
        med=float(np.median(d[sl][blockers])) if blockers.any() else None
        a=pool[j]
        changed=peak=None
        if a:
            clean=np.median(np.stack(a[:j]+a[j+1:]),axis=0)
            delta=np.abs(a[j]-clean).max(axis=2)
            changed=int((delta>=10).sum())
            peak=int(delta.max())
        row=dict(subject=q['subject'],phase=q['phase'],counts=dict(counts),
                 open_fraction=float((~blockers).mean()),block_distance_m=med,peak=peak,changed_pixels=changed)
        results.append(row)
        print(row['subject'],row['phase'],counts.most_common(2),changed,peak)
    save_json(folder/'obstruction.json',results)

if __name__=='__main__':
    exercise()
    for key in sys.argv[1:] or ['standard']:
        assert key in ('standard','detail','pair','direct')
        evaluate(out/key)
