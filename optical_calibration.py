"""Normalized live intrinsics for the existing radial sensor projection."""
from math import radians,isfinite,comb
from struct import pack,unpack
fields=['t','fov','ev','cx_norm','cy_norm','focal_norm','k1','k2','k3','k4']
ranges={'cx_norm':(0.,1.),'cy_norm':(0.,1.),'focal_norm':(0.,8.),**{'k'+str(i):(-2.,2.) for i in range(1,5)}}
profiles=('equidistant','equisolid','stereographic','orthographic')

def float32(x):return unpack('<f',pack('<f',x))[0]

def coefficients(spec):return [float32(spec['k'+str(j)]) for j in range(1,5)]

def safe_slope(fov,k):
    """Bound the derivative on the whole field using a Bernstein subdivision.
    For u=(theta/theta_max)^2, d r / d theta is a quartic in u.
    Reject uncertain borderline models if eight bisections do not resolve them.
    """
    theta=radians(float32(fov)/2)
    a=[1.]+[(2*i+1)*float32(v)*theta**(2*i) for i,v in enumerate(k,1)]
    if len(a)!=5 or not all(map(isfinite,a)):return False
    def bounded(points,remaining):
        if min(points)>=.025 and max(points)<=16:return True
        if not remaining or not (.025<=points[0]<=16 and .025<=points[-1]<=16):return False
        left=[points[0]];right=[points[-1]]
        while len(points)>1:
            points=[(x+y)*.5 for x,y in zip(points,points[1:])]
            left.append(points[0])
            right.append(points[-1])
        return bounded(left,remaining-1) and bounded(right[::-1],remaining-1)
    return bounded([sum(a[j]*comb(i,j)/comb(4,j) for j in range(i+1)) for i in range(5)],8)

def validate_profile(spec):
    if (spec['focal_norm'] and spec['focal_norm']<.05) or not safe_slope(spec['fov'],coefficients(spec)):
        raise ValueError('unstable focal length or radial mapping')

def preset(projection,fov,t=0,ev=14,cx=.5,cy=.5,focal=0):
    """Taylor series for the two sine models. Fit the tangent law over this field only."""
    import numpy as np
    if projection not in profiles or not 30<=fov<=240:raise ValueError('unknown projection or field')
    if projection=='orthographic' and fov>170:
        raise ValueError('orthographic projection is limited to 170 deg to retain a stable inverse')
    theta=np.linspace(0,radians(fov*.5),4097)
    if projection=='equidistant':k=[0.]*4
    elif projection=='stereographic':
        k=np.linalg.lstsq(np.stack([theta**n for n in (3,5,7,9)],1),2*np.tan(theta/2)-theta,rcond=None)[0]
    else:
        a=1. if projection=='orthographic' else .5
        k=[-a**2/6,a**4/120,-a**6/5040,a**8/362880]
    obj=dict(t=t,fov=fov,ev=ev,cx_norm=cx,cy_norm=cy,focal_norm=focal,**{f'k{i}':float(v) for i,v in enumerate(k,1)})
    for name,(lo,hi) in ranges.items():
        if not lo<=obj[name]<=hi:raise ValueError(name)
    validate_profile(obj)
    return obj
