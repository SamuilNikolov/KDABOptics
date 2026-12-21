"""Translate a square, zero-skew fisheye matrix into a local calibration payload.
Writes JSON only. No network or rig mutation.
"""
import argparse,json
from math import radians,degrees
import numpy as np
from optical_calibration import validate_profile,ranges,coefficients,float32
from optics import radial

def convert(size,K,D,field,ev=14.,timestamp=0.):
    if type(size)!=int or not 32<=size<=65536:raise ValueError('size must be a square sensor edge in pixels')
    k=np.asarray(K,dtype=float);d=np.asarray(D,dtype=float).reshape(-1)
    if k.shape!=(3,3) or d.shape!=(4,) or not np.all(np.isfinite(k)) or not np.all(np.isfinite(d)):
        raise ValueError('expected finite 3 by 3 K and four angular coefficients D')
    f=k[0,0];u=k[0,2];v=k[1,2]
    if not np.allclose(k,[[f,0,u],[0,f,v],[0,0,1]],atol=1.e-8,rtol=0):
        raise ValueError('only isotropic focal length with zero skew is supported')
    spec=dict(t=timestamp,ev=ev,fov=field,cx_norm=float((u+.5)/size),cy_norm=float((v+.5)/size),focal_norm=float(f/size),
              **{f'k{i+1}':float(x) for i,x in enumerate(d)})
    for name,(a,b) in dict(ranges,t=(0,1e11),ev=(0,24),fov=(30,240)).items():
        if type(spec[name]) not in (int,float) or not a<=spec[name]<=b:raise ValueError(name)
    validate_profile(spec)
    return spec

def footprint(spec):
    # The renderer intersects the circular aperture with the sensor bounds.
    k=coefficients(spec)
    t=radians(float32(spec['fov'])/2)
    f=float32(spec['focal_norm']) or .5/radial(t,k)
    aperture=min(.5,f*radial(t,k))
    x,y=map(float32,(spec['cx_norm'],spec['cy_norm']))
    reach=min(x,1-x,y,1-y,aperture)
    def invert(r):
        lo,hi=0.,t
        for _ in range(48):
            mid=(lo+hi)*.5
            if f*radial(mid,k)<r:lo=mid
            else:hi=mid
        return degrees(lo+hi)
    return dict(field_requested=spec['fov'],field_all_azimuths=invert(reach),
          field_before_square_crop=invert(aperture),aperture_fraction=aperture,
          clips_by_circle=f*radial(t,k)>.5+1.e-6,clips_by_edge=reach+1.e-6<aperture)

if __name__=='__main__':
    import sys
    parser=argparse.ArgumentParser()
    parser.add_argument('file',help='JSON containing size, K, D and field. Optionally ev and timestamp')
    args=parser.parse_args()
    with open(args.file,encoding='utf8') as handle:profile=convert(**json.load(handle))
    print(json.dumps(footprint(profile)),file=sys.stderr)
    print(json.dumps(profile,indent=2))
