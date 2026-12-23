"""Closed-form excursions past a fixed eye, independent of the airport circuit generator.

This is an analytical test of bearing geometry, not a renderer or an
airworthiness model. No sensor, report, identity or alert state enters a path.
"""
from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Pass:
    # At t=0, clockwise heading and bearing from north, relative to a fixed eye.
    bearing_deg: float
    ground_range_m: float
    height_m: float
    heading_deg: float
    speed_mps: float
    longitudinal_mps2: float
    climb_mps: float
    vertical_mps2: float
    lateral_mps2: float
    period_s: float
    phase_deg: float

    def __post_init__(self):
        if (not all(math.isfinite(x) for x in vars(self).values())
                or min(self.period_s,self.ground_range_m,self.speed_mps)<=0.):
            raise ValueError('expected a finite, forward moving pass')

    def state(self,time):
        """Relative ENU position, velocity and acceleration evaluated at the same times."""
        t = np.asarray(time,float)
        if not np.isfinite(t).all() or np.any((t< -17.)|(t>10.)):
            raise ValueError('outside analytic pass support')
        w = 2.*math.pi/self.period_s
        phi = math.radians(self.phase_deg)
        theta = w*t+phi
        heading = math.radians(self.heading_deg)
        bearing = math.radians(self.bearing_deg)
        start = np.array([self.ground_range_m*math.sin(bearing),
                          self.ground_range_m*math.cos(bearing),self.height_m])
        frame = np.array([[math.sin(heading),math.cos(heading),0.],
                          [math.cos(heading),-math.sin(heading),0.],[0.,0.,1.]])
        along = self.speed_mps+self.longitudinal_mps2*t
        if np.any(along<=0.):
            raise ValueError('longitudinal reversal')
        a = self.lateral_mps2
        def rotate(x,y,z):
            return np.stack(np.broadcast_arrays(x,y,z),axis=-1)@frame
        displacement = rotate(t*(self.speed_mps+.5*self.longitudinal_mps2*t),
                              a*(w*t*math.cos(phi)+math.sin(phi)-np.sin(theta))/w**2,
                              t*(self.climb_mps+.5*self.vertical_mps2*t))
        velocity = rotate(along,a*(math.cos(phi)-np.cos(theta))/w,
                          self.climb_mps+self.vertical_mps2*t)
        acceleration = rotate(self.longitudinal_mps2,a*np.sin(theta),self.vertical_mps2)
        return start+displacement,velocity,acceleration

    def clearance(self):
        """Conservative bounds over [-17, 10] s independent of sensor sampling.

        At most 50 ms separate a point from its closest 100 ms grid node.
        Subtract the distance it could have traveled at the maximum speed.
        """
        t = np.linspace(-17.,10.,271)
        pos,_,_ = self.state(t)
        vmax = math.hypot(self.speed_mps+17.*abs(self.longitudinal_mps2),
                          abs(self.lateral_mps2)*self.period_s/math.pi)
        vz = abs(self.climb_mps)+17.*abs(self.vertical_mps2)
        return float(np.min(np.linalg.norm(pos[:,:2],axis=1))-.05*vmax),float(np.min(pos[:,2])-.05*vz)

    def station(self):
        """Reference kinematics at zero, without inferring aircraft body attitude."""
        delta = (self.heading_deg-self.bearing_deg)%360.
        return dict(aspect_deg=abs(delta-180.),range_m=math.hypot(self.ground_range_m,self.height_m),
                    height_above_eye_m=self.height_m,speed_mps=self.speed_mps,
                    climb_mps=self.climb_mps,course_deg=self.heading_deg%360.,
                    lateral_mps2=self.lateral_mps2*math.sin(math.radians(self.phase_deg)))
