"""Explain absent optical support in the 5 Hz lateral step study on matched noise controls."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from flight import Fleet
from .cadence_campaign import ONSET,make_feed,signals
from .integrity import Integrity
from .recordings import read
from .reserve_protocol import identifier
from .step_evidence import StepHistory
from .step_report import collect


def reasons(frames,feed,times,left,right):
    controller = Integrity(5)
    cursor = 0
    causes = set()
    for frame in frames:
        t = frame['t']
        checks = controller.step(t,frame['observations'],feed.snapshot(t))
        while cursor<right and times[cursor]<=t:
            if cursor>=left:
                match = next((r for r in checks if r.get('packet_t')==times[cursor]),None)
                if match is None:
                    causes.add('absent')
                elif match['support']=='competing':
                    causes.add('competing')
            cursor += 1
        if cursor>=right:
            break
    if cursor<right:
        causes.add('incomplete')
    return '+'.join(sorted(causes)) or 'complete'


def audit(source,folder):
    rows = collect(source,folder)
    fleet = Fleet()
    model = StepHistory(5,order=2)
    counts = Counter()
    for r in rows:
        if r['hz']!=5 or r['case']!='side25' or r['order']!=2:
            continue
        if r['opt_status']!='missing_optics':
            counts['other',r['opt_status']] += 1
            continue
        if not r['event_aligned']:
            raise ValueError('cannot assume first changed packet is the fitted onset')
        name = '_'.join((r['weather'],r['phase'],r['actor']))
        clip = read(source/(name+'.json'))
        seed = r['seed']
        state = signals(fleet,clip,5,int(identifier([name,seed,5,'cadence836'])[:12],16))
        j = int(np.searchsorted(state[0],ONSET))
        def classify(case):
            feed,_ = make_feed(state,case,(-1)**seed)
            return reasons(clip['optical'],feed,state[1],j-model.before,j+model.after)
        control,changed = classify('noisy'),classify('side25')
        if changed=='complete':
            raise ValueError('support loss did not reproduce')
        counts[control,changed] += 1
    return counts


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    args = p.parse_args()
    print('control fit, displaced fit, windows')
    for (control,changed),n in sorted(audit(args.source,args.folder).items()):
        print(control,changed,n)
