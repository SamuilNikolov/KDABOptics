"""Fresh ray-space sensitivity check. No detector, association or real receiver in this test."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sitegeo import llh,enu
from .geometry import unit
from .displacement import Offset
from .displacement_study import perturbations,shift,METHODS
from .integrity_study import percentile
from .reserve_protocol import digest,write_once
from .score import table

CASES = [('nominal',0),('east',25),('north',25),('height',10),('right',10),('right',25),
         ('ramp',2),('radial',150),('lag',0)]
RANGES = (1000,2500,5000)
ANGLES = (0,35,90)
SEEDS = range(16)


def sample(distance,angle,seed):
    """Different initial heights, speeds and true headings. Elevation and azimuth vary."""
    rng = np.random.default_rng(91830+seed+distance*10+angle*100000)
    az = np.radians(rng.uniform(0,360))
    altitude = rng.uniform(30.,450.)
    climb = rng.uniform(-2.,4.)
    heading = az+np.pi+np.radians(angle)
    speed = rng.uniform(32.,80.)
    velocity = np.array([np.sin(heading)*speed,np.cos(heading)*speed,climb])
    start = np.array([np.sin(az)*distance,np.cos(az)*distance,altitude])
    # 2 s of buildup and 8 s of evaluation. Random intervals near 200 ms.
    t = np.arange(-10,40)*.2+rng.uniform(-.025,.025,50)
    t -= t[10]
    positions = start+t[:,None]*velocity
    # Local tangent observation error around each true ray. Include fixed camera alignment error.
    boresight = rng.normal(0,.015,2)
    angular = np.radians(rng.normal(0,.02,(50,2))+boresight)
    rays = unit(positions)
    right = unit(np.cross(rays,[0.,0.,1.]))
    observed = unit(rays+angular[:,:1]*right+angular[:,1:]*np.cross(right,rays))
    obs = [dict(eye_enu=[0.,0.,0.],ray_enu=r,track=1) for r in observed]
    noise,_ = perturbations(int(rng.integers(100000000)),50,'correlated3')
    return t,positions,obs,noise


def run_case(sample_data,axis,amount):
    t,positions,obs,noise = sample_data
    monitor = Offset(3.,correlation=.9)
    values = {}
    for i,(stamp,o,p) in enumerate(zip(t,obs,positions,strict=True)):
        offset = np.zeros(3) if i<10 else shift(axis,amount,np.zeros(3),p,positions[i-1],stamp)
        report = enu(*llh(p+offset+noise[i]))
        result = monitor.step(float(stamp),o,report,fit=i==49)
        if i>=10:
            for name in METHODS:
                if result[name]:
                    values.setdefault(name,float(stamp))
    fit = result['constant_offset']
    return dict(**values,accepted=int(fit['status']=='conditional'),
                error_m=float(np.linalg.norm(fit['enu_m']-offset)),
                sigma_m=fit['worst_sigma_m'])


def run(out):
    if out.exists():
        raise FileExistsError(out)
    grouped = defaultdict(list)
    for distance,angle,seed in product(RANGES,ANGLES,SEEDS):
        scenario = sample(distance,angle,seed)
        for axis,amount in CASES:
            row = run_case(scenario,axis,amount*(-1 if seed%2 else 1))
            for dist,aspect in ((distance,angle),(0,angle),(0,-1)):
                grouped[dist,aspect,axis,amount].append(row)
        if seed==15:
            print(distance,angle,flush=True)
    rows = []
    for (distance,aspect,axis,amount),g in sorted(grouped.items()):
        result = dict(start_horizontal_m=distance,approach_deg=aspect,axis=axis,amount=amount,
                      cases=len(g),accepted=sum(r['accepted'] for r in g))
        for field in (*METHODS,'error_m','sigma_m'):
            values = [r[field] for r in g if field in r]
            result[field] = len(values)
            result[field+'_median'] = percentile(values,50)
            result[field+'_p95'] = percentile(values,95)
        rows.append(result)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'audit'
        dest.mkdir()
        p = dest/'geometry.csv'
        table(p,rows)
        p.write_bytes(p.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(code={n:digest(Path(__file__).with_name(n+'.py'))
                   for n in ('displacement','displacement_study','displacement_validation')},
                   lf_tables={p.name:digest(p)}))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    run(parser.parse_args().out)
