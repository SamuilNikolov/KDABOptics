"""Static analytical sensitivity to an incorrect runway constraint at the synthetic camera."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import runway_bounds as geometry
from .check_archive import METRICS,read,verify_files
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,digest,write_once
from .score import table

EYE = np.array([1416.29,413.61,17.81])
OFFSETS = (0,3,10,25,45,75)
ANGLES = (-.12,-.06,0.,.06,.12)


def grid(start,axis,length,offset):
    # Every orientation error is a pure change to azimuth. Absolute angular errors
    # are bounded by the applied rotation for the full three-dimensional bearing.
    stations = np.linspace(.025,.975,39)*length
    xx,yy,zz,aa = (x.ravel() for x in np.meshgrid(
        stations,[-offset,offset] if offset else [0.],[0.,25.,100.],ANGLES,indexing='ij'))
    cross = np.array([axis[1],-axis[0],0.])
    p = start+np.outer(xx,axis)+np.outer(yy,cross)
    p[:,2] = zz
    rays = p-EYE
    rays /= np.linalg.norm(rays,axis=1,keepdims=True)
    a = np.radians(aa)
    measured = np.stack([rays[:,0]*np.cos(a)-rays[:,1]*np.sin(a),
                         rays[:,1]*np.cos(a)+rays[:,0]*np.sin(a),rays[:,2]],axis=1)
    return p,rays,measured


def panel():
    for key,(o,a,length) in geometry.runways.items():
        for offset in OFFSETS:
            p,true,measured = grid(o,a,length,offset)
            b = geometry.solve(EYE,measured[:,None],np.ones((len(p),1),bool))
            target = geometry.components(p,EYE)
            controls = np.stack([p,p+150.*true,p-150.*true])
            for rule in geometry.RULES:
                lo,hi = geometry.compare(b,controls,EYE,np.zeros(len(p)),rule)
                for j,width in enumerate(geometry.WIDTHS):
                    valid = offset<=width
                    available = b.count[j]>0
                    inside = ((target>=b.lower[j]-1.e-7)&(target<=b.upper[j]+1.e-7)).all(axis=1)
                    if valid and not inside.all():
                        raise ValueError('on-strip measurement lost coverage')
                    def count(mask):
                        return int(np.count_nonzero(mask))
                    def width50(axis):
                        if not available.any():
                            return None
                        return round(float(np.median((hi[0,j]-lo[0,j])[available,axis])),3)
                    right = count(lo[1,j,:,0]>0.)+count(hi[2,j,:,0]<0.)
                    wrong = count(hi[1,j,:,0]<0.)+count(lo[2,j,:,0]>0.)
                    false = (lo[0,j]>0.)|(hi[0,j]<0.)
                    if valid and (false.any() or wrong):
                        raise ValueError('supported bound failure')
                    yield dict(runway=key,offset_m=offset,half_width_m=width,rule=rule,within=int(valid),
                               examples=len(p),available=count(available),covered=count(inside),
                               unchanged_range=count(false[:,0]),unchanged_up=count(false[:,1]),
                               signed150=right,reversed150=wrong,range_width_p50=width50(0),up_width_p50=width50(1))


def design():
    files = ('airwatch/runway_bounds.py','airwatch/runway_stress.py','sitegeo.py')
    return dict(experiment='runway_stress910',split='analytical',eye=EYE.tolist(),offsets=list(OFFSETS),
                degrees=list(ANGLES),code={p:fingerprint_file(PROJECT/p) for p in files})


def check(folder):
    verify_files(folder)
    info = read(folder/'manifest.json')
    if info['plan']!=design():
        raise ValueError('different geometry')
    with TemporaryDirectory() as tmp:
        f = Path(tmp)/'summary.csv'
        table(f,list(panel()))
        if f.read_bytes().replace(b'\r\n',b'\n')!=(folder/f.name).read_bytes().replace(b'\r\n',b'\n'):
            raise ValueError('changed geometry results')


def publish(path):
    if path.exists():
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        out = dest/'summary.csv'
        table(out,list(panel()))
        out.write_bytes(out.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=design(),lf_tables={out.name:digest(out)}))
        check(dest)
        dest.rename(path)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.publish)
    else:
        check(METRICS/'runway_stress_910')
    print('Verified runway sensitivity grid')
