"""Online-style consistency measurements. Accepts only calibrated cameras, image tracks and reports.

The first N scored images form a trusted association interval. After that, report
motion never selects a replacement track. A lost lock yields missing evidence.
"""
from collections import Counter, defaultdict
from scipy.optimize import linear_sum_assignment
from sitegeo import np, enu

def unit(x):
    length=np.linalg.norm(x)
    if not np.isfinite(length) or length<1.e-7:raise ValueError("undefined direction")
    return x/length

def angle(a,b):
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))))

class Monitor:
    def __init__(self,ids,acquisition=8,gate_deg=2.,minimum_views=2):
        if acquisition<3 or minimum_views<1:raise ValueError("invalid policy")
        self.ids=tuple(sorted(ids))
        self.seen=0
        self.last_time=None
        self.gate=gate_deg
        self.minimum_views=minimum_views
        self.acquisition=acquisition
        self.votes=defaultdict(Counter)
        self.locks={}
        self.prev={}

    def acquire(self,i,lens,hits,positions):
        expected=[]
        for name,pos in positions.items():
            if np.linalg.norm(pos-lens.eye)>=1e-7 and lens.project(pos)[1]:expected.append((name,unit(pos-lens.eye)))
        if not expected or not hits:return
        measured=list(hits.items())
        a=np.array([v for _,v in expected])
        b=np.array([v[1] for _,v in measured])
        cost=np.degrees(np.arccos(np.clip(a@b.T,-1,1)))
        cost[cost>self.gate]=1.e6
        for r,c in zip(*linear_sum_assignment(cost)):
            if cost[r,c]<=self.gate:self.votes[i,expected[r][0]][measured[c][0]]+=1

    def step(self,t,lenses,objects,reports):
        if not np.isfinite(t) or self.last_time is not None and t<=self.last_time:
            raise ValueError("frame timestamps must increase")
        self.last_time=t
        positions={}
        for key,q in reports.items():
            if key not in self.ids or abs(q['t']-t)>1.e-5:raise ValueError("misaligned report")
            p=enu(q['lon'],q['lat'],q['h'])
            if not np.isfinite(p).all():raise ValueError('invalid position')
            positions[key]=p
        hits=[{} for lens in lenses]
        for q in objects:
            i=q['camera']
            lens=lenses[i]
            ray,valid=lens.rays(q['center'])
            if valid and np.isfinite(ray).all():hits[i][q['track']]=(q,unit(ray))
        if self.seen<self.acquisition:
            for i,lens in enumerate(lenses):self.acquire(i,lens,hits[i],positions)
            self.seen+=1
            if self.seen==self.acquisition:
                for k,votes in self.votes.items():
                    track,count=votes.most_common(1)[0]
                    if count>self.acquisition/2:self.locks[k]=(track,count)
            return None
        records={}
        current={}
        for name in self.ids:
            measured=[]
            locks=0
            for i,lens in enumerate(lenses):
                key=(i,name)
                if key not in self.locks:continue
                locks+=1
                track,votes=self.locks[key]
                if track not in hits[i]:continue
                q,ray=hits[i][track]
                item=dict(camera=i,track=track,votes=votes,observed_px=q['center'])
                measured.append(item)
                if name not in positions:continue
                delta=positions[name]-lens.eye
                if np.linalg.norm(delta)<1.e-7:
                    item['undefined_bearing']=True
                    continue
                expected=unit(delta)
                uv,inside=lens.project(positions[name])
                item.update(angle_deg=angle(ray,expected),predicted_in_fov=bool(inside),
                    predicted_px=uv.tolist() if inside else None,
                    pixel_error=float(np.linalg.norm(uv-q['center'])) if inside else None)
                if key in self.prev:
                    prev_t,prev_ray,prev_expected=self.prev[key]
                    # Difference of chord velocities in a common ENU frame, expressed as degrees/s for small steps.
                    item['rate_residual_dps']=float(np.degrees(np.linalg.norm((ray-prev_ray)-(expected-prev_expected))/(t-prev_t)))
                current[key]=(t,ray,expected)
            state=('no_report' if name not in positions else
                   'no_lock' if locks<self.minimum_views else
                   'insufficient_views' if len(measured)<self.minimum_views else
                   'undefined_bearing' if sum('angle_deg' in m for m in measured)<self.minimum_views else 'measured')
            record=dict(t=t,id=name,state=state,locked=locks,views=len(measured),angle_deg=None,per_lens=measured)
            if state=='measured':
                for field in ('angle_deg','pixel_error','rate_residual_dps'):
                    data=[v[field] for v in measured if v.get(field) is not None]
                    record[field]=float(np.median(data)) if data else None
            records[name]=record
        self.prev=current
        return records

class PersistentGate:
    def __init__(self,threshold_deg=1.5,consecutive=3,max_gap_s=.16):
        self.threshold=threshold_deg
        self.consecutive=consecutive
        self.max_gap=max_gap_s
        self.last=None
        self.count=0
    def update(self,row):
        if self.last is not None and row['t']-self.last>self.max_gap:self.count=0
        self.last=row['t']
        outside=row['angle_deg'] is not None and row['angle_deg']>self.threshold
        self.count=self.count+1 if outside else 0
        return self.count>=self.consecutive
