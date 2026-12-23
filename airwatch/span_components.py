"""Compare report height and horizontal depth to independent apparent-span positions."""
import math
import numpy as np

FRACTIONS = (0., .05, .10, .15, .20)
AXES = ('up','depth')


def interval(result, fraction):
    """Allow a separate range error at each sample, relative to the measured range."""
    if not math.isfinite(fraction) or not 0<=fraction<=1:
        raise ValueError('invalid fractional error')
    half = result['base_m']+fraction*result['sensitivity_m']
    center = result['estimate_m']
    return dict(fraction=fraction, low_m=center-half, high_m=center+half,
                sign=1 if center>half else -1 if center < -half else 0)


def estimate(t, rays, points, spans, exposure, *, sigma=3., rho=.9, angle_deg=.05,
             bound=.25, speed=100., climb=6.):
    """Only the final subtraction uses reported coordinates. Equal weights over time samples."""
    t,r,p,d,e = (np.asarray(x,float) for x in (t,rays,points,spans,exposure))
    if (t.ndim!=1 or t.shape!=d.shape or t.shape!=e.shape or p.shape!=(len(t),3)
            or r.shape!=p.shape or not all(np.isfinite(x).all() for x in (t,r,p,d,e))
            or np.any(np.diff(t)<=0) or np.any(np.diff(e)<=0)
            or np.any(e<t) or np.any(e-t>.0650001) or np.any(d<=0)
            or np.any(np.abs(np.linalg.norm(r,axis=1)-1.)>1.e-6)):
        raise ValueError('invalid span observations')
    if (not all(math.isfinite(x) for x in (sigma,rho,angle_deg,bound,speed,climb))
            or sigma<0 or not 0<=rho<1 or not 0<=angle_deg<=10 or not 0<=bound<=1
            or not 0<=climb<=speed):
        raise ValueError('invalid span uncertainty assumptions')
    if len(t)<25 or t[-1]-t[0]<5. or np.max(np.diff(t))>.65:
        return dict(status='insufficient_scale')
    horizontal = np.linalg.norm(r[:,:2],axis=1)
    if np.any(horizontal<.05):
        return dict(status='outside_geometry')
    axes = dict(up=np.tile([0.,0.,1.],(len(t),1)),
                depth=np.column_stack((r[:,:2]/horizontal[:,None],np.zeros(len(t)))))
    # If reference distance at exposure is within f*d of d, and its rate of
    # change is bounded by speed, the difference at the packet is bounded by
    # f*d + speed*lag. Split r*d - true_ray*true_d at true_ray*d.
    chord = 2*math.sin(math.radians(angle_deg)/2.)
    cov = sigma**2*rho**(np.abs(t[:,None]-t[None,:])/.2)
    output = dict(status='estimated', samples=len(t), mean_time_s=float(t.mean()),
                  span_mean_m=float(d.mean()), span_min_m=float(d.min()), span_max_m=float(d.max()))
    residual = p-d[:,None]*r
    for key,a in axes.items():
        dot = np.sum(a*r,axis=1)
        sensitivity = np.minimum(1.,np.abs(dot)+chord)
        noise = 3*math.sqrt(max(0.,float(np.mean(cov*(a@a.T)))))
        clock = bound*(climb if key=='up' else speed)
        optical = float(np.mean(d*chord+speed*(e-t)*sensitivity))
        scale = float(np.mean(d*sensitivity))
        h = float(np.mean(np.sum(a*residual,axis=1)))
        base = noise+clock+optical
        excess = max(0.,abs(h)-base)
        output[key] = dict(estimate_m=h, sensitivity_m=scale, noise_m=noise,
                           clock_m=clock, optical_m=optical, base_m=base,
                           critical_fraction=excess/scale if scale else None)
    return output
