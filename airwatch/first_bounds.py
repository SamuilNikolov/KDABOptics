"""Optional experimental ranges on the first Robust 4.5 indication per linked segment."""
from math import isfinite

# Frozen development parameters from allowance_899. No archive I/O on the live path.
PARAMS = {'linked':{'floor':(9.,2.09222962299363),'worst':(0.,5.375700582472599)},
          'enu':{'floor':(10.,2.5712625113278302),'worst':(0.,5.1399944925617165)}}


def bounds(fit):
    out = dict(status=fit['status'],calibration='allowance899_development',
               samples=fit['samples'])
    if fit['status']!='measured':
        return out
    dt = fit['timing_allowance_s']
    if dt!=.25:
        raise ValueError('different timing sensitivity')
    out['timing_allowance_s'] = dt
    for name,rules in PARAMS.items():
        f = fit[name]
        key,axes,label = (('report_enu_m',('east','north','up'),'reported_step') if name=='enu'
                          else ('optical_right_up_m',('right','up'),'optical_disagreement'))
        values = f[key]
        velocity = f['velocity_mps']
        scale = f['uncalibrated_scale_m']
        low = f['minimum_timing_only_m']
        high = low+f['width_timing_only_m']
        if (len(values)!=len(axes) or len(velocity)!=len(axes) or not 0.<=low<=high
                or not scale>0. or not all(isfinite(v) for v in [*values,*velocity,scale,high])):
            raise ValueError('invalid first estimate')
        result = {}
        for rule,(b,k) in rules.items():
            radius = max(b,k*scale)+1.e-8
            interval = {}
            for axis,v,speed in zip(axes,values,velocity,strict=True):
                margin = dt*abs(speed)+radius
                interval[axis] = [v-margin,v+margin]
            result[rule] = dict(radius_m=radius,magnitude_m=[max(0.,low-radius),high+radius],
                                components_m=interval)
        out[label] = result
    return out


class First:
    """A later overlapping fit cannot replace an absent or uncertain first one."""
    def __init__(self):
        self.consumed = False

    def push(self,history,fit):
        # History inserts at most one linked packet and clears on gaps.
        if len(history.rows)<=1:
            self.consumed = False
        if fit is None or self.consumed:
            return None
        self.consumed = True
        return bounds(fit)
