"""Opt-in body attitude and visual scale comparisons after geometric association."""
from collections import deque
from math import isfinite

from .pose_evidence import ANGLES,EARLIER,RECENT,THRESHOLDS,PoseHistory,wrap
from .track_stream import Associations,contributors


class PoseAssociations(Associations):
    """Allow incomplete attitude metadata without ever using it to choose an object."""
    def step(self,t,observations,reports):
        # The original association expects all three angles if any are present.
        # Compare the available subset only after the geometric checks.
        optical = [dict(o,attitude=None) if o.get('attitude') else o for o in observations]
        checks = super().step(t,optical,reports)
        for o,r in zip(observations,checks,strict=True):
            if 'residual' not in r:
                continue
            pose = o.get('attitude') or {}
            report = reports[r['report_id']]
            for a in ANGLES:
                if pose.get(a) is not None and a in report:
                    if type(pose[a]) not in (int,float) or not isfinite(pose[a]):
                        raise ValueError('invalid optical angle')
                    r['residual'][a] = wrap(pose[a]-report[a])
        return checks


class Monitor:
    """Keep histories for a single linked aircraft. A changing span model resets scale only."""
    def __init__(self):
        self.angles = PoseHistory()
        self.scale = PoseHistory()
        self.times = deque(maxlen=EARLIER+RECENT)
        self.support = deque(maxlen=EARLIER+RECENT)

    def push(self,row,o):
        stamp = row['t']
        self.times.append(stamp)
        self.support.append(row['support'])
        x = row.get('residual',{})
        angles,metric = {},{}
        link = scale_key = None
        if o is not None and row['link_sequence'] is not None and row['support'] in ('unique','history_only'):
            link = row['link_sequence'],o['track'],tuple(o['eye_enu'])
            angles = x.get('supplemental',{})
            cond = x.get('conditional') or {}
            if cond.get('method')=='frontal_span':
                scale_key = link,x.get('visual_model')
                if 'ellipsoid_height_m' in cond:
                    metric['height_m'] = cond['ellipsoid_height_m']
                if 'range_m' in cond:
                    metric['range_m'] = cond['range_m']
        measures = self.angles.step(stamp,link,angles)
        measures.update(self.scale.step(stamp,scale_key,metric))
        if link is None:
            return dict(status='no_link')
        values = dict(angles,**metric)
        if not values:
            return dict(status='no_common_fields')
        output = {}
        for (field,method),record in measures.items():
            count = record['last']-record['first']+1
            value = record['value']
            output.setdefault(field,{})[method] = dict(value=value,first_s=self.times[-count],
                last_s=stamp,links=contributors(self.support,count),
                crossed=[limit for limit in THRESHOLDS[field] if abs(value)>=limit])
        return dict(status='measured' if output else 'insufficient_support',
                    available=sorted(values),estimates=output)
