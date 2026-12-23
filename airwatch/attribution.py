"""Conservative attribution overlay. Candidate links and observations never change."""
from collections import deque
from dataclasses import dataclass,field
from math import isfinite


@dataclass
class Candidate:
    seen: float
    trusted: bool = False
    conflicted: bool = False
    models: deque = field(default_factory=lambda:deque(maxlen=5))


class Attribution:
    def __init__(self,trusted_until=None):
        if trusted_until is not None and not isfinite(trusted_until):
            raise ValueError('invalid end of trusted interval')
        self.until = trusted_until
        self.history = {}

    def update(self,t,checks,scene):
        self.history = {k:v for k,v in self.history.items() if t-v.seen<.65}
        for r in checks:
            k = (r['track'],r['report_id'])
            r['attributed_id'] = None
            if not k[1]:
                r['attribution'] = 'unresolved'
                self.history = {key:v for key,v in self.history.items() if key[0]!=k[0]}
                continue
            c = self.history.setdefault(k,Candidate(t))
            c.seen = t
            if 'residual' in r:
                c.models.append(r['residual'].get('model_match'))
            r['type_evidence'] = ('conflict' if c.models.count(False)>=4 else
                                  'consistent' if c.models.count(True)>=4 else 'inconclusive')
            if (r['status'] in ('ambiguous','report_gap') or r['type_evidence']=='conflict'
                    or scene['status']=='identity_conflict'):
                c.conflicted = True
            if (self.until is not None and t<=self.until and r['status']=='within_bearing_gate'
                    and r['support']=='unique' and not c.conflicted):
                c.trusted = True
            if c.conflicted:
                r['attribution'] = 'withheld_conflict_or_gap'
            elif not c.trusted:
                r['attribution'] = 'unverified_candidate'
            elif r['support']!='unique' or r['status']!='within_bearing_gate':
                r['attribution'] = 'prior_only'
            else:
                r['attribution'] = 'prior_and_current_geometry'
                r['attributed_id'] = k[1]
