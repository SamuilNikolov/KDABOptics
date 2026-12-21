"""Causal motion baseline. The only inputs are RGB images and their order.

No scene model, labels, report, angle, ground-truth projection, clean plate or
prior aircraft position enters this module. Requires a stationary sensor.
"""
import cv2,numpy as np,json,time,argparse,zlib
from collections import deque,Counter
from scipy.optimize import linear_sum_assignment
from pathlib import Path
ROOT=Path(__file__).resolve().parent
class Motion:
    def __init__(self,threshold=14,min_area=3,adaptive=False):
        self.history=deque(maxlen=7)
        self.threshold=threshold
        self.min_area=min_area
        self.adaptive=adaptive
        self.filtered=[]
        self.overload=[]
        self.kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5))
    def denoise(self,gray,old,delta,binary,edge):
        # Estimate change density from images, independently per lens. Average
        # BEFORE taking absolute differences. Averaging magnitudes keeps the
        # positive noise floor. Preserve native precision for the patch network.
        for cam in range(6):
            x,y=cam%3*edge,cam//3*edge
            roi=np.s_[y:y+edge,x:x+edge]
            if cv2.countNonZero(binary[roi])<=max(64,edge*edge*.0008):continue
            g,a,b=(cv2.blur(im[roi],(3,3)) for im in (gray,old[-2],old[0]))
            response=cv2.min(cv2.absdiff(g,a),cv2.absdiff(g,b))
            delta[roi]=response
            for cutoff in [self.threshold,12,18,26,40]:
                mask=cv2.threshold(response,cutoff,255,cv2.THRESH_BINARY)[1]
                if cv2.countNonZero(mask)<=max(128,.0015*edge*edge):
                    self.filtered.append((cam,cutoff))
                    binary[roi]=mask
                    break
            else:
                # A cut, severe noise or camera motion can invalidate the
                # stationary-background assumption. Withhold this sensor.
                binary[roi]=0
                self.overload.append(cam)
    def __call__(self,bgr):
        if bgr.dtype!=np.uint8 or bgr.ndim not in (2,3) or bgr.shape[0]*3!=bgr.shape[1]*2 or bgr.shape[0]%2:
            raise ValueError('expected six square uint8 camera images')
        gray=bgr if bgr.ndim==2 else cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
        old=self.history
        self.filtered=[]
        self.overload=[]
        out=[]
        if len(old)>=old.maxlen:
            # Two lookback distances reject the ghost of a previously occupied position.
            delta=cv2.min(cv2.absdiff(gray,old[-2]),cv2.absdiff(gray,old[0]))
            binary=cv2.threshold(delta,self.threshold,255,cv2.THRESH_BINARY)[1]
            edge=gray.shape[1]//3
            if self.adaptive:self.denoise(gray,old,delta,binary,edge)
            dilated=cv2.dilate(binary,self.kernel)
            contours=cv2.findContours(dilated,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
            if self.adaptive and len(contours)>96:
                # Bound the neural batch and the assignment matrix even for
                # pathological high-frequency changes across many pixels.
                groups=[[] for _ in range(6)]
                for q in contours:
                    x,y,w,h=cv2.boundingRect(q)
                    groups[y//edge*3+x//edge].append(q)
                contours=[]
                for cam,group in enumerate(groups):
                    if len(group)>96:self.overload.append(cam)
                    else:contours.extend(group)
            for contour in contours:
                x,y,w,h=cv2.boundingRect(contour)
                if w*h<15 or w>edge*.25 or h>edge*.25:continue
                roi=binary[y:y+h,x:x+w]
                v,u=np.nonzero(roi)
                if len(u)<self.min_area:continue
                uu,vv=x+u,y+v
                cx,cy=int(np.median(uu))//edge,int(np.median(vv))//edge
                bx=uu-cx*edge;by=vv-cy*edge
                x0,x1,y0,y1=int(bx.min()),int(bx.max()),int(by.min()),int(by.max())
                if min(x0,y0)<0 or max(x1,y1)>=edge:continue
                out.append(dict(camera=cy*3+cx,center=[float(bx.mean()),float(by.mean())],
                    bbox=[x0,y0,x1+1,y1+1],area=len(u),peak=int(delta[vv,uu].max())))
        old.append(gray)
        return sorted(out,key=lambda q:(q['camera'],q['center'][0]))
class Tracker:
    """Gated constant-velocity assignment in per-camera image coordinates."""
    def __init__(self):
        self.active={}
        self.serial=0
    def step(self,i,observed):
        self.active={k:q for k,q in self.active.items() if i-q['frame']<=3}
        for cam in range(6):
            tr=[(k,q) for k,q in self.active.items() if q['cam']==cam]
            candidates=[o for o in observed if o['camera']==cam]
            if not candidates:continue
            if tr:
                pred=np.array([q['xy']+(i-q['frame'])*q['speed'] for _,q in tr])
                measured=np.array([o['center'] for o in candidates])
                costs=np.linalg.norm(pred[:,None]-measured[None,:],axis=-1)
                for a,(_,q) in enumerate(tr):
                    costs[a,costs[a]>(22 if q['hits']==1 else 12)*(i-q['frame'])]=1.e6
                for a,b in zip(*linear_sum_assignment(costs)):
                    if costs[a,b]>=1.e6:continue
                    key,q=tr[a]
                    obs=candidates[b]
                    dv=(measured[b]-q['xy'])/(i-q['frame'])
                    speed=dv if q['hits']==1 else .6*dv+.4*q['speed']
                    q.update(frame=i,speed=speed,xy=measured[b],hits=q['hits']+1)
                    obs.update(track=key,hits=q['hits'])
            for obs in candidates:
                if 'track' in obs:continue
                self.serial+=1
                self.active[self.serial]=dict(cam=cam,frame=i,xy=np.array(obs['center']),speed=np.zeros(2),hits=1)
                obs.update(track=self.serial,hits=1)
def process(folder,count,threshold=14,min_area=3):
    # Explicit count ignores leftover frames from older jobs in the bounded capture directory.
    motion=Motion(threshold,min_area);tracking=Tracker()
    rows=[];cost=[]
    for i in range(count):
        path=folder/f'{i:04d}.png'
        encoded=np.fromfile(path,np.uint8)
        bgr=cv2.imdecode(encoded,cv2.IMREAD_COLOR)
        assert bgr.ndim==3 and bgr.shape[1]*2==bgr.shape[0]*3
        start=time.perf_counter()
        objects=motion(bgr)
        tracking.step(i,objects)
        cost.append((time.perf_counter()-start)*1000)
        rows.append(dict(frame=i,png_crc32=zlib.crc32(encoded),warmup=i<7,objects=objects))
    stats=dict(image_count=count,first_scored=7,algorithm='two-delay motion + velocity assignment',
               threshold=threshold,min_area=min_area,median_ms=float(np.median(cost[7:])),p95_ms=float(np.percentile(cost[7:],95)))
    print(stats,Counter(o['track'] for row in rows for o in row['objects']).most_common(20))
    return dict(metadata=stats,frames=rows)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--frames',type=int,default=48,choices=range(8,193))
    args=parser.parse_args()
    out=process(ROOT/'Sim/Saved/Optics/Sequence',args.frames)
    (ROOT/'Results/detections.json').write_text(json.dumps(out,indent=2))
