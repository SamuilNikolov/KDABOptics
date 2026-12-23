import unittest

from .check_startup import reconcile
from .startup_campaign import CONDITIONS,POLICIES,validate
from .startup_report import summarize


def sample():
    for c in CONDITIONS:
        interrupted = c in ('interrupted','interrupted_noisy','combined')
        opp = 2700 if interrupted else 2995
        block = []
        for m in POLICIES:
            cold = 0 if m in ('minimum','roughness') else 19
            rough = 0 if m=='minimum' else 29
            ready = opp-48
            active = 12 if m=='nominal' else 0
            block.append(dict(policy=m,packets=3000,opportunities=opp,measured=cold+rough+ready,
                              cold=cold,roughness=rough,ready=ready,active=active,episodes=active//6,
                              cold_starts=0,roughness_starts=0,ready_starts=active//6,clusters=int(bool(active))))
        spec = dict(actor='C172P',seed=0,condition=c)
        validate(spec,block,{'C172P':600})
        for r in block:
            yield dict(spec,**r,seconds=600,nominal=2,strict=0)


class StartupReportTests(unittest.TestCase):
    def test_reconstruct_from_exposures(self):
        data = list(sample())
        summary = list(summarize(data))
        self.assertEqual(reconcile(data,summary,{'C172P':600},1),63)
        nominal = next(r for r in summary if r['policy']=='nominal')
        self.assertEqual(nominal['episodes_per_hour'],12.)
        self.assertEqual(nominal['clusters_per_hour'],6.)
        self.assertEqual(nominal['strict_delta'],2)
        with self.assertRaises(ValueError):
            reconcile(data[1:],summary,{'C172P':600},1)
        nominal['episodes_per_hour'] = 0.
        with self.assertRaises(ValueError):
            reconcile(data,summary,{'C172P':600},1)

    def test_reject_changed_pair(self):
        data = list(sample())
        data[-1]['nominal'] += 1
        with self.assertRaises(ValueError):
            reconcile(data,list(summarize(data)),{'C172P':600},1)
