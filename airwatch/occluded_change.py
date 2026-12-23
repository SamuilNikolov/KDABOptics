"""Local evidence around a brief loss of bearings while position reports continue."""
from collections import deque
import math

import numpy as np

from .compare import separation
from .displacement import project
from .integrity import GATE
from .step_evidence import Sample,estimate

BEFORE,AFTER,MAX_LOST = 6,3,2
POLICIES = ('contrast','timed','guarded','strict')


def measure(rows,lost):
    """Six linked observations, one or two missing, three linked after the gap.

    Only use received positions and measured rays. The bracket for an
    optical change is deliberately wider than the report-side estimate.
    """
    if lost not in (1,2) or len(rows)!=BEFORE+lost+AFTER:
        raise ValueError('wrong gap dimensions')
    before,after = rows[:BEFORE],rows[-AFTER:]
    valid = before+after
    if (any(p.observation is None or p.epoch is None for p in valid)
            or any(p.observation is not None for p in rows[BEFORE:-AFTER])
            or any(p.point is None for p in rows)):
        return None
    same = {(p.epoch,p.observation['track'],tuple(p.observation['eye_enu'])) for p in valid}
    dt = np.diff([p.stamp for p in rows])
    if (len(same)!=1 or np.any(dt<=0.) or np.any(dt>.3000001)
            or after[0].stamp-before[-1].stamp>.65 or after[0].available-before[-1].available>.65):
        return None
    # The timing fit uses the uninterrupted report stream. The optical
    # comparison always uses the same nine visible observations.
    samples = [Sample(p.stamp,p.point,p.observation) for p in rows]
    visible = estimate(samples[:BEFORE]+samples[-AFTER:],BEFORE)
    visual = visible['visual']
    if visual['status']!='available':
        return None
    choices = [estimate(samples,j) for j in range(BEFORE,BEFORE+lost+1)]
    best = max(choices,key=lambda f:f['score'])
    onset = next(i for i,p in enumerate(rows) if p.stamp==best['onset_s'])
    anchors = sum(separation(p.observation,p.point)<=GATE for p in before)
    delta = np.asarray(best['enu_m'])
    v = np.array([visual['right_m'],visual['up_m']])
    terms = [project(p.observation,p.point) for p in after]
    predicted = terms[0][0]@delta
    center = np.mean([item[1] for item in terms],axis=0)
    agreement = float(np.linalg.norm(v-predicted))
    aligned = bool(v@center>.7*np.linalg.norm(v)*np.linalg.norm(center))
    contrast = visual['score']>=4. and aligned and anchors>=2
    timed = contrast and best['time_score']>=5.
    guarded = timed and agreement<=max(3.*visible['noise_m'],.35*best['magnitude_m'])
    strict = guarded and best['time_score']>=6. and visual['score']>=5. and anchors>=4
    return dict(first_s=rows[0].stamp,last_s=rows[-1].stamp,missing=lost,
                optical_bracket_s=[before[-1].stamp,after[0].stamp],
                report_bracket_s=[rows[onset-1].stamp,rows[onset].stamp],
                report_jump_enu_m=delta.tolist(),optical_jump_right_up_m=v.tolist(),
                disagreement_m=agreement,prior_in_gate=anchors,track=before[-1].observation['track'],
                report_score=best['time_score'],visual_score=visual['score'],
                policy=dict(contrast=contrast,timed=timed,guarded=guarded,strict=strict))


class Occlusion:
    """Try once on the third visible packet. A gap is never retrospectively filled."""
    def __init__(self):
        self.q = deque(maxlen=BEFORE+AFTER+MAX_LOST)
        self.last = self.ready = -math.inf

    def push(self,packet):
        p = packet
        if (not self.last<p.stamp<math.inf or not p.stamp<=p.available<math.inf
                or p.available<self.ready):
            raise ValueError('invalid measurement time')
        if p.point is None or p.stamp-self.last>.3000001:
            self.q.clear()
        self.last,self.ready = p.stamp,p.available
        if p.point is None:
            return None
        self.q.append(p)
        if len(self.q)<BEFORE+AFTER+1 or self.q[-AFTER-1].observation is not None:
            return None
        for lost in range(1,MAX_LOST+1):
            n = BEFORE+lost+AFTER
            if len(self.q)>=n:
                r = measure(list(self.q)[-n:],lost)
                if r is not None:
                    return r
        return None
