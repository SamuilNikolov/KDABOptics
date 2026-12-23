"""Development variants for sustained bearing uncertainty on a linked optical track."""
import numpy as np

from .dose_grid import norm,rolling
from .joint_change import FLOOR,run as compare

ANGLES = dict(joint5=0.,angle30=.03,angle60=.06,angle90=.09)


def decisions(t,rays,points):
    """Change only the slow level radius. Keep transient tests identical."""
    obs,base = compare(t,rays,points)
    distance = rolling(norm(points),obs['start'])
    jump = obs['origin']['joint5']>=0
    radii = obs['slow_radius']
    output = {}
    # Rebuild the slow covariance before taking the maximum with Peak.
    # Never add alignment uncertainty twice to a winning Peak radius.
    sigma,rho,k = FLOOR
    extra = np.empty(len(t))
    for j,left in enumerate(obs['start']):
        stamps = t[left:j+1]
        dt = abs(stamps[:,None]-stamps)/.2
        extra[j] = np.mean(sigma**2*rho**dt-9.*.9**dt)
    variance = obs['scale']**2+extra
    for name,degrees in ANGLES.items():
        radius = np.maximum(obs['rules']['peak']['radius'],
                            k*np.sqrt(variance+(np.radians(degrees)*distance)**2))
        high = (obs['nearest']>radius)&obs['valid']
        level = high.copy()
        level[:,0] = False
        level[:,1:] &= high[:,:-1]
        output[name] = dict(level=level,active=level|jump,radius=radius)
    if (not np.array_equal(output['joint5']['level'],base['floor'])
            or not np.array_equal(output['joint5']['active'],base['joint5'])
            or not np.allclose(output['joint5']['radius'],radii,atol=1.e-8,rtol=1.e-12)):
        raise ValueError('changed reference')
    return obs,output
