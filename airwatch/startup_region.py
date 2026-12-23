"""Compare initialization policies on the same optical samples and report history.

One engine computes all factors. None of the policies can inspect the future,
the simulation condition, an intervention boundary or a reference trajectory.
"""
import math

from .displacement import project as plane
from .prior_scatter import PriorScatter
from .residual_scale import ResidualScale
from .transverse_region import Envelope,distance,region

POLICIES = ('nominal','roughness','minimum','immediate','staged','guarded','cautious')


def factors(packet_scale,residual_scale):
    """Separate the time cost of obtaining a scale from the effect of applying it."""
    a,b = packet_scale,residual_scale
    if any(v is not None and not 1.<=v<=4. for v in (a,b)):
        raise ValueError('invalid inflation')
    ready = min(a,b) if a is not None and b is not None else None
    return dict(nominal=1.,roughness=a,minimum=ready,immediate=ready or 1.,
                staged=ready or a or 1.,guarded=ready or a or 1.5,cautious=ready or a or 2.)


class Startup:
    """Keep runs intact across a scale change but never across missing support."""
    def __init__(self,hz=5,bound=.25,multiplier=4.):
        if not 0<multiplier<math.inf or not 0<=bound<=1.:
            raise ValueError('invalid uncertainty assumptions')
        self.geometry = Envelope(hz,bound=bound)
        self.hz = hz
        self.multiplier = multiplier
        self.reset()

    def reset(self):
        self.roughness = PriorScatter(self.hz)
        self.residual = ResidualScale(self.hz)
        self.votes = dict.fromkeys(POLICIES,0)

    def push(self,p):
        observation = self.geometry.push(p,self.multiplier)
        if len(self.geometry.q)<=1:
            self.reset()
        if not self.geometry.q:
            return None
        a,b = self.roughness.push(p),self.residual.push(p)
        if observation is None:
            self.votes = dict.fromkeys(POLICIES,0)
            return None
        adjusted = factors(a,b)
        required = distance(observation['center_m'],observation['velocity_mps'],observation['bound_s'])
        score = required/observation['scale_m']
        outcomes = {}
        for key,x in adjusted.items():
            previous = self.votes[key]
            streak = previous+1 if x is not None and score>self.multiplier*x else 0
            self.votes[key] = streak
            outcomes[key] = dict(inflation=x,measured=x is not None,active=streak>=2,
                                 onset=streak==2,margin_m=None if x is None else
                                 required-self.multiplier*x*observation['scale_m'])
        return dict(nominal=observation,first_s=observation['first_s'],last_s=observation['last_s'],
                    samples=observation['samples'],decision_s=observation['decision_s'],
                    stage='ready' if adjusted['minimum'] is not None else
                          'roughness' if a is not None else 'cold',outcomes=outcomes)


def project(packet,row,policy):
    """Expose one decision and interval in the original recorded-region format."""
    if policy not in POLICIES:
        raise ValueError('unknown startup policy')
    if row is None:
        if packet.point is None:
            return dict(status='invalid_position')
        if packet.observation is None:
            return dict(status='no_bearing')
        status = 'warming_up' if plane(packet.observation,packet.point) is not None else 'outside_geometry'
        return dict(status=status)
    result = row['outcomes'][policy]
    if not result['measured']:
        return dict(status='calibrating')
    obs = row['nominal']
    scale = result['inflation']
    adjusted = region(obs['center_m'],obs['velocity_mps'],obs['bound_s'],obs['scale_m']*scale,
                      obs['radius_m']/obs['scale_m'])
    return dict(adjusted,status='measured',persistent=result['active'],method=policy,
                track=packet.observation['track'],epoch=packet.epoch,inflation=scale,
                multiplier=obs['radius_m']/obs['scale_m'],samples=row['samples'],
                first_s=row['first_s'],last_s=row['last_s'],exposure_s=row['decision_s'],
                stage=row['stage'])
