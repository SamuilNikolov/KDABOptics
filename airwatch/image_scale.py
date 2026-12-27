"""Projected displacement at the image centre, conditional on known simulated geometry."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from . import freshness_trials
from . import image_bearing as optics
from .receiver_results import save

AMOUNTS = (10,25,50,100)


def projection(point,direction,bearing):
    """Decompose motion and signed image-plane bias with the true target at frame centre."""
    centre = optics.unit(point)
    axis = optics.unit(direction)
    distance = optics.norm(point).ravel()
    tangent = axis-(axis*centre).sum(1)[:,None]*centre
    fraction = optics.norm(tangent).ravel()
    depth = (bearing*centre).sum(1)
    if (depth<=0.).any() or (fraction<1.e-6).any():
        raise ValueError('need forward bearings with measurable transverse motion')
    along_error = (bearing*optics.unit(tangent)).sum(1)/depth
    radial = (axis*centre).sum(1)
    return distance,fraction,radial,along_error


def signal(distance,fraction,radial,amount):
    """Exact rectilinear offset in focal-length units, signed along apparent travel."""
    depth = distance+radial*amount
    if (depth<=0.).any():
        raise ValueError('shift crosses the image plane')
    return amount*fraction/depth


def measure(cache):
    fleet = Fleet()
    for name in optics.study.base.clips('test'):
        raw = (cache/(name+'.json')).read_bytes()
        if sha256(raw).hexdigest()!=freshness_trials.clips()[name]:
            raise ValueError('changed camera record')
        data = json.loads(raw)
        actor = data['actor']
        t = np.asarray([f['t'] for f in data['optical']])
        p = fleet.at(t)[actor][:,:3]-data['eye']
        v = (fleet.at(t+.05)[actor][:,:3]-fleet.at(t-.05)[actor][:,:3])/.1
        seen = [(i,o['ray_enu']) for i,(f,labels) in enumerate(
            zip(data['optical'],data['targets'],strict=True))
            for o,key in zip(f['observations'],labels,strict=True) if key==actor]
        indices,rays = zip(*seen,strict=True)
        idx = np.asarray(indices)
        distance,fraction,radial,err = projection(p[idx],v[idx],np.asarray(rays))
        for shift in AMOUNTS:
            near = signal(distance,fraction,radial,float(shift))
            far = signal(distance,fraction,radial,-float(shift))
            # Use the smaller absolute image shift, separately at each exposure.
            lower = np.minimum(abs(near),abs(far))
            row = dict(clip=name,n=len(idx),shift_m=shift,
                       median_range_m=round(float(np.median(distance)),2),
                       median_fraction=round(float(np.median(fraction)),5),
                       above_error=int((lower>abs(err)).sum()))
            for key,lens in optics.LENSES.items():
                unit = optics.pixel(*lens)
                disp = lower/unit
                row[key+'_p05_px'] = round(float(np.percentile(disp,5)),4)
                row[key+'_median_px'] = round(float(np.median(disp)),4)
                row[key+'_one_px'] = int((disp>=1.).sum())
                row[key+'_three_px'] = int((disp>=3.).sum())
                row[key+'_error_p95_px'] = round(float(np.percentile(abs(err)/unit,95)),4)
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('use a fresh path')
    save(a.out,list(measure(a.cache)))
