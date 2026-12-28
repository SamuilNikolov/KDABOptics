"""Test changed template origins with an independent repeat measurement of the mount."""
import argparse
from collections import Counter,defaultdict
from copy import copy
from datetime import datetime,timezone
from pathlib import Path

import cv2
import numpy as np

from .fixed_mount import check
from .moving_audit import table
from .pose_confounds import counts
from .register_frame import FixedCenter
from .survey_gate import verify
from .survey_trials import survey
from .template_challenge import study

DISTANCES=(-1.,-.5,-.25,-.2,-.1,-.05,0.,.05,.1,.2,.25,.5,1.)


def challenges(a,b,axis,template,other,image,changed,late,seed):
    """Keep image motion. Shift both the template origin and every late control together."""
    target=FixedCenter(b,template).update(changed).lens
    _,(xyz,uv)=survey(late,seed,0.,0.)
    direction=b.eye-a.eye
    direction=direction/np.linalg.norm(direction)
    rng=np.random.default_rng(seed^0x439890F4)
    noise=rng.normal(size=3)
    noise*=.03*rng.random()**(1./3.)/np.linalg.norm(noise)
    for amount in DISTANCES:
        delta=amount*direction
        shifted=copy(target)
        if shifted is not None:
            # Fixed-center registration determines only the change in ray direction.
            shifted.eye=b.eye+delta
        controls=(xyz+delta,uv)
        def keep(limit,shared=False):
            mount=dict(enu=b.eye+noise+(delta if shared else 0.),radius_m=.03)
            return shifted if check(shifted,controls,mount,limit).action=='accept' else None
        approved=shifted is not None and verify(shifted,*controls).ok
        yield amount,True,dict(pixels=shifted if approved else None,
                               independent10=keep(.10),independent25=keep(.25),shared10=keep(.10,True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    takes=sorted(a.directory.glob('*_*_*'))
    if not takes or a.output.exists() or (a.until is not None and a.until.tzinfo is None):
        p.error('need a populated directory, fresh output and UTC offset for any deadline')
    def stopped():
        return (any((d/'STOP').exists() for d in [a.directory,a.output.parent,*a.stop_dir])
                or (a.until is not None and datetime.now(timezone.utc)>=a.until))
    cv2.setNumThreads(1)
    totals=defaultdict(Counter)
    for i,path in enumerate(takes):
        for key,(opt,_),result,ref in study(path,stopped,challenges):
            control=counts(result,0,ref)
            ahead=counts(result,40,ref)
            behind=counts(result,-40,ref)
            false=control['ahead']+control['behind']
            totals[key].update(takes=1,accepted=opt['accepted'],late=opt['late_supported'],
                               outside20=opt['outside20'],trials=control['trials'],
                               supported=control['supported'],missing=control['missing'],
                               unsupported=control['unsupported'],inside=control['inside'],
                               unresolved=control['unresolved'],conflict=control['conflict'],
                               false=false,takes_false=int(false>0),ahead40=ahead['ahead'],
                               behind40=behind['behind'])
        print(i+1,'/',len(takes),flush=True)
    table(a.output,['offset_m','method'],totals)


if __name__=='__main__':
    main()
