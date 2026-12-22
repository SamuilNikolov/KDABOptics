"""Search wide lenses jointly for angularly consistent motion. No report or trajectory input."""
from collections import deque
from time import perf_counter
import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from .geometry import direction, unit


class Eye:
    def __init__(self,lens):
        self.lens = lens
        self.history = deque(maxlen=32)

    def candidates(self,frame,t):
        gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY) if frame.ndim==3 else frame
        q = self.history
        if q and (t-q[-1][0]>.36 or t<=q[-1][0]):
            q.clear()
        q.append((t,gray))
        if t-q[0][0]<.16:
            return []
        while len(q)>3 and t-q[1][0]>.34:
            q.popleft()
        older = min(q,key=lambda x:abs(t-x[0]-.115))[1]
        diff = cv2.min(cv2.absdiff(gray,q[0][1]),cv2.absdiff(gray,older))
        mask = cv2.threshold(diff,13,255,cv2.THRESH_BINARY)[1]
        if cv2.countNonZero(mask)>gray.size*.015:
            return []
        contours = cv2.findContours(cv2.dilate(mask,np.ones((5,5),'u1')),
                                    cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
        points = []
        for contour in contours:
            x,y,w,h = cv2.boundingRect(contour)
            if max(w,h)>120 or w*h<32:
                continue
            region = diff[y:y+h,x:x+w]
            weights = cv2.subtract(region,12)
            m = cv2.moments(weights)
            score = m['m00']
            if score<50:
                continue
            points.append((score,x+m['m10']/score,y+m['m01']/score,max(w,h)-4))
        if not points:
            return []
        points = sorted(points,reverse=True)[:8]
        rays,ok = self.lens.rays(np.array(points)[:,1:3])
        return [(unit(ray),s,[u,v],span) for (s,u,v,span),ray,valid in zip(points,rays,ok) if valid]


class Ring:
    def __init__(self,lenses):
        self.eyes = {i:Eye(l) for i,l in lenses.items()}
        self.tracks = {}
        self.index = 0

    def observe(self,images,t):
        items = [(i,*c) for i,eye in self.eyes.items() for c in eye.candidates(images[i],t)]
        if not items:
            return []
        ids,rays,weights,_,_ = map(np.asarray,zip(*items))
        near = rays@rays.T>np.cos(np.deg2rad(.91))
        order = np.argsort(-weights)
        groups,used = [],set()
        for j in order:
            if j in used:
                continue
            chosen = {}
            for k in order:
                if near[j,k] and k not in used:
                    chosen.setdefault(int(ids[k]),int(k))
            if len(chosen)<2:
                continue
            take = list(chosen.values())
            used.update(take)
            ray = unit(np.average(rays[take],axis=0,weights=np.sqrt(weights[take])))
            groups.append((ray,{i:{'center_px':items[k][3],'motion_px':items[k][4]} for i,k in chosen.items()}))
        return groups

    def step(self,images,t):
        groups = self.observe(images,t)
        self.tracks = {k:q for k,q in self.tracks.items() if 0<t-q[-1][0]<.29}
        keys = list(self.tracks)
        assignments = {}
        if keys and groups:
            costs = []
            for k in keys:
                q = self.tracks[k]
                stamp,ray = q[-1]
                dt = t-stamp
                if len(q)>=2:
                    t0,r0 = q[-min(len(q),4)]
                    pred = unit(ray+(ray-r0)*min(2.,dt/(stamp-t0)))
                    gate = .017+.17*dt
                else:
                    pred = ray
                    gate = .022+.38*dt
                costs.append([np.linalg.norm(pred-r)/gate for r,_ in groups])
            costs = np.array(costs)
            costs[costs>1.] = 1e4
            for a,b in zip(*linear_sum_assignment(costs)):
                if costs[a,b]<=1.:
                    assignments[b] = keys[a]
        results = []
        for j,(ray,hits) in enumerate(groups):
            if j not in assignments:
                self.index += 1
                self.tracks[self.index] = deque(maxlen=12)
            k = assignments.get(j,self.index)
            q = self.tracks[k]
            q.append((t,ray))
            if len(q)<3:
                continue
            az,el = direction(ray)
            t0,r0 = q[0]
            speed = np.rad2deg(np.arccos(np.clip(r0@ray,-1,1)))/(t-t0)
            if speed<.12:
                continue
            results.append(dict(track=k,azimuth_deg=az,elevation_deg=el,ray_enu=ray.tolist(),
                                eye_enu=np.mean([self.eyes[i].lens.eye for i in hits],axis=0).tolist(),
                                angular_rate_dps=float(speed),sensors=hits,model=None,metric=None,
                                status='motion_bearing'))
        return results


def benchmark(path,stride):
    from .recordings import Recording, evaluation_labels
    rec = Recording(path)
    rig = Ring(rec.lenses)
    truth = evaluation_labels(rec,1)
    eyes = np.mean([l.eye for l in rec.lenses.values()],axis=0)
    # Distinguish a ray to the visual extent from the simulator's custom bottom
    # datum. The latter is several metres below the moving fuselage.
    from passage_fit import envelope
    from optics import axes
    states = truth['state']
    anchor_rays = unit(states[:,:3]-eyes)
    pts = envelope(truth['model']) @ np.stack([axes(*row[3:]) for row in states])
    extent = unit(pts+states[:,None,:3]-eyes)
    rays = unit((extent.max(1)+extent.min(1))*.5)
    anchor_errors = []
    ages,misses,distances,ids,other = [],0,[],set(),0
    prev = -1
    for i,frame in rec.frames(stride):
        if rec.times[i]<=prev:
            continue
        prev = rec.times[i]
        start = perf_counter()
        results = rig.step({j:rec.crop(frame,j) for j in rec.lenses},prev)
        ages.append((perf_counter()-start)*1e3)
        errors = [np.degrees(np.arccos(np.clip(rays[i]@r['ray_enu'],-1,1))) for r in results]
        other += len(results)
        if not errors or min(errors)>1.:
            misses += 1
        else:
            distances.append(min(errors))
            anchor_errors.append(np.degrees(np.arccos(np.clip(
                anchor_rays[i]@results[int(np.argmin(errors))]['ray_enu'],-1,1))))
            ids.add(results[int(np.argmin(errors))]['track'])
            other -= 1
    return dict(clip=path.parent.name,n=len(ages),matched=len(ages)-misses,tracks=len(ids),other=other,
                angle50=float(np.median(distances)) if distances else None,
                angle95=float(np.percentile(distances,95)) if distances else None,
                datum50=float(np.median(anchor_errors)) if anchor_errors else None,
                ms50=float(np.median(ages)),ms95=float(np.percentile(ages,95)))


if __name__=='__main__':
    import argparse
    from .recordings import STORE,WORK
    from .score import table
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stride',type=int,default=3)
    parser.add_argument('--group',default='R5_array')
    args = parser.parse_args()
    cv2.setNumThreads(2)
    rows = []
    for p in sorted(STORE.glob(args.group+'*/*/Live.mp4')):
        rows.append(benchmark(p.parent,args.stride))
        print(rows[-1],flush=True)
    if not rows:
        raise FileNotFoundError('Extract the gallery archive first')
    WORK.mkdir(exist_ok=True,parents=True)
    table(WORK/'wide.csv',rows)
