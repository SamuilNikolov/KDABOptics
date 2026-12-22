"""Cross-sweep accounting when two trackers see different sets of aircraft."""
from collections import Counter
from copy import deepcopy
from itertools import product
import unittest

import numpy as np

from .decision_timeline import timeline
from .material_trials import AIRFRAMES,COATS,PASSES
from .sweep_delta import compare,outcomes,transitions,validate


def settings(sweep='rank',sustain=True):
    return dict(sweep=sweep,sustain=sustain,history=6),1920,False,False


class SweepComparison(unittest.TestCase):
    def test_isolate_options(self):
        validate(settings(),settings('slow'),'sweep')
        validate(settings(sustain=False),settings(),'sustain')
        for cfg in (settings(),settings('slow',False),(settings('slow')[0],1920,True,False)):
            with self.assertRaises(ValueError):
                validate(settings(),cfg,'sweep')

    def test_real_misses_in_denominator(self):
        counts = Counter({('miss','miss'):8,('abstain','miss'):3,('wrong','correct'):4,
                          ('miss','abstain'):2,('correct','correct'):1})
        row = transitions(counts)
        self.assertEqual((row['projected'],row['union_localized'],row['both_localized']),(18,10,5))
        self.assertEqual((row['baseline_missed'],row['variant_missed']),(10,11))
        self.assertEqual((row['new_correct'],row['lost_correct']),(4,0))
        self.assertEqual(counts['miss','miss'],8)
        self.assertEqual(transitions(Counter())['projected'],0)

    def test_associate_by_reference(self):
        keys = {(0,'DA62'):122.,(0,'DA42'):180.,(1,'DA62'):125.}
        a = dict(frame=0,reference='DA62',visual='DA42')
        hits = [a,dict(a,reference='DA42',visual=None),dict(a,reference=None)]
        states = outcomes(keys,hits)
        self.assertEqual(list(states.values()),['wrong','abstain','miss'])
        for extra in (a,dict(a,frame=2)):
            with self.assertRaises(ValueError):
                outcomes(keys,hits+[extra])

    def test_coincident_exposures(self):
        def generate(variant):
            data = {}
            for actor,phase,coat in product(AIRFRAMES,PASSES,COATS):
                hit = variant or coat!='blue'
                labels = [actor if hit else '',actor]
                states = {(0,actor):'correct' if hit else 'miss',(1,actor):'correct',(0,'C172P'):'miss'}
                clock = [0.,1/30]
                data[actor,phase,coat] = dict(clock=clock,states=states,projected=dict.fromkeys(states,180.),
                    labels=labels,settings=settings('slow' if variant else 'rank'),timing={'ms95':18.},
                    timeline=timeline(list(zip(range(2),clock,labels)),actor),
                    extras={'unexplained':int(variant)},identity_changes=0,
                    angles=[.02 if hit else np.nan,.01])
            return data
        a,b = generate(False),generate(True)
        (target,secondary),clips,groups,extra = compare(a,b,'sweep')
        self.assertEqual((target['projected'],target['paired'],target['new_correct']),(40,36,4))
        self.assertEqual((secondary['projected'],secondary['both_missed']),(20,20))
        self.assertEqual((len(clips),len(groups),extra['variant_unexplained_calls']),(40,4,20))
        self.assertEqual((groups[0]['baseline_all_correct'],groups[0]['variant_all_correct']),(1,2))
        bad = deepcopy(b)
        bad['DA42','landing','blue']['clock'][1] += .01
        with self.assertRaises(ValueError):
            compare(a,bad,'sweep')
        b.popitem()
        with self.assertRaises(ValueError):
            compare(a,b,'sweep')
