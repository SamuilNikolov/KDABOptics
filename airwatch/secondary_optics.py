"""Development-only support for selecting the next detail camera field of view."""
import argparse
from collections import Counter,defaultdict

import numpy as np

from .decision_timeline import rows
from .development_pair import bind
from .recheck import frame_clearance
from .recordings import STORE,read
from .release_continuity import episodes,trace,reconcile
from .reserve_audit import completed_clips,ARMS
from .reserve_protocol import digest,identifier
from .score import table
from .weather_data import ROOT


WIDTHS = (1280,1920,3840)
FIELDS = (1.,1.05,1.10,1.25,1.5)


def projection(center,size,lens,width,factor):
    """Same optical center and axis. Factor multiplies horizontal angle, not sensor width."""
    fov = float(lens.spec['fov'])
    target = fov*factor
    if (lens.model!=1 or any(lens.k) or not np.isfinite([fov,target,width]).all()
            or width<=0 or not 0<fov<=target<180 or (lens.w,lens.h)!=(1280,720)
            or not np.allclose(lens.center,[639.5,359.5],rtol=0,atol=1.e-6)):
        raise ValueError('expect centered calibrated 720p pinhole and nondecreasing angle')
    center,size = np.asarray(center,float),np.asarray(size,float)
    if (center.shape!=size.shape or center.ndim!=2 or center.shape[1]!=2 or not len(center)
            or not np.isfinite([center,size]).all() or np.any(size<=0)):
        raise ValueError('invalid projected bounds')
    scale = width/lens.w*np.tan(np.radians(fov/2))/np.tan(np.radians(target/2))
    half = np.array([width,width*9/16])/2
    clearance = ((half-np.abs(center-lens.center)*scale)/(size*scale)).min(axis=1)-.5
    return size*scale,clearance


def camera_rows(center,size,lens):
    for width in WIDTHS:
        for factor in FIELDS:
            projected,margin = projection(center,size,lens,width,factor)
            supported = margin>=.25
            yield (width,factor),Counter(n=len(margin),margin10=int((margin>=.10).sum()),
                margin25=int(supported.sum()),width120=int((projected[:,0]>=120).sum()),
                both120=int((supported & (projected[:,0]>=120)).sum()),
                both80=int((supported & (projected[:,0]>=80)).sum()))


def describe(segment,actor,assigned,frames,gt,lens):
    indices = [frames[j]['frame'] for j,*_ in segment]
    times = np.array([t for _,t,_,_ in segment])
    center,size = gt['center'][indices],gt['size'][indices]
    drift = np.linalg.norm(np.diff(center,axis=0),axis=1)/np.diff(times)
    _,margin = projection(center,size,lens,1280,1.)
    counts = Counter(s for _,_,s,_ in segment)
    observed,ratios,offsets = [],[],[]
    flags = Counter()
    for i,(j,_,state,_) in enumerate(segment):
        if state=='miss':
            continue
        o = assigned[j,actor]
        clearance = frame_clearance(o,lens.w,lens.h)
        if o['visual_model'] and clearance<.1:
            raise ValueError('unexpected decision near border')
        observed.append(clearance)
        ratios.append(o['width_px']/size[i,0])
        offsets.append(np.linalg.norm(o['center_px']-center[i])/size[i,0])
        for name in ('frame_limited','motion_limited','outline_limited','demand_withheld','startup_withheld'):
            flags[name]+=int(bool(o.get(name)))
    if offsets and max(offsets)>=.25:
        raise ValueError('association exceeds evaluation gate')
    return dict(visible=len(indices),correct=counts['correct'],wrong=counts['wrong'],withheld=counts['abstain'],
                missed=counts['miss'],median_width_px=round(float(np.median(size[:,0])),2),
                median_height_px=round(float(np.median(size[:,1])),2),
                median_range_m=round(float(np.median(gt['distance'][indices])),2),
                median_drift_px_s=round(float(np.median(drift)),2) if len(drift) else None,
                geometric_margin10=int((margin>=.1).sum()),geometric_margin25=int((margin>=.25).sum()),
                detected_margin10=sum(int(v>=.1) for v in observed),
                detected_margin25=sum(int(v>=.25) for v in observed),
                median_width_ratio=round(float(np.median(ratios)),4) if ratios else None,
                median_center_offset_widths=round(float(np.median(offsets)),4) if offsets else None,
                **{k:flags[k] for k in ('frame_limited','motion_limited','outline_limited',
                                       'demand_withheld','startup_withheld')})


def report(clips):
    details,grid = [],defaultdict(Counter)
    for clip,group,scene,arms in clips:
        rec,target,truth = scene
        lens = rec.lenses[0]
        signature = None
        for arm in ARMS:
            frames = arms[arm]
            tracks,assigned = trace(scene,frames)
            current = {a:[r[:2] for r in samples] for a,samples in tracks.items()}
            if signature is None:
                signature = current
            elif current!=signature:
                raise ValueError('different exposure sets')
            for actor,samples in sorted(tracks.items()):
                role = 'target' if actor==target else 'secondary'
                gt = truth[actor]
                for j,segment in enumerate(episodes(samples)):
                    stats = describe(segment,actor,assigned,frames,gt,lens)
                    details.append(dict(clip=clip,actor=actor,role=role,episode=j,arm=arm,
                                        fov_deg=lens.spec['fov'],**stats))
                    if arm==ARMS[0]:
                        idx = [frames[i]['frame'] for i,*_ in segment]
                        for (w,factor),counts in camera_rows(gt['center'][idx],gt['size'][idx],lens):
                            grid[role,w,factor].update(counts)
    return details,[dict(role=k,width=w,fov_factor=f,**stats) for (k,w,f),stats in sorted(grid.items())]


def study(folder):
    plan,index = bind(folder)
    marker = read(folder/'audit'/'receipt.json')
    if (identifier(plan)!=marker['protocol'] or identifier(index)!=marker['inputs']
            or digest(folder/'audit'/'clip.csv')!=marker['results']['clip.csv']):
        raise ValueError('development comparison changed')
    details,grid = report(completed_clips(folder,index,STORE))
    reconcile(details,rows(folder/'audit','clip.csv'))
    return details,grid


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.name.isidentifier() or not a.source.isidentifier() or dest.exists():
        p.error('provide a local source and fresh output')
    details,grid = study(ROOT/a.source)
    dest.mkdir()
    table(dest/'detail.csv',details)
    table(dest/'grid.csv',grid)
    for row in grid:
        if row['role']=='secondary':
            print(*(row[k] for k in ('width','fov_factor','n','margin10','margin25','both80','both120')))
