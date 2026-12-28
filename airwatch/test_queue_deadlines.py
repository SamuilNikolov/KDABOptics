import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .deadline_report import queries,decisions,percentile
from .latest_replay import schedule,subset
from .queue_deadlines import Q,deliver,check_baseline


class DeadlineTests(unittest.TestCase):
    def test_checked_release(self):
        from .check_deadlines import check
        self.assertEqual(check(),72)

    def test_survival_is_decided_at_dispatch(self):
        rows=[(0,.100),(1,.300),(2,.002),(3,.010),(5,.010)]
        fifo=schedule(rows,False)
        self.assertAlmostEqual(fifo[5],.422)
        latest=schedule(rows,True)
        self.assertEqual(list(latest),[0,3,5])
        self.assertAlmostEqual(latest[3],.11)
        # A still unstarted job cannot affect the previous release time.
        self.assertEqual(latest,schedule([(0,.100),(1,123.),(2,.1),*rows[3:]],True))

    def test_free_worker_does_not_wait_for_a_newer_pair(self):
        rows=[(0,.09),(2,.100),(3,.03)]
        self.assertAlmostEqual(schedule(rows,True)[2],.19)

    def test_invalid_records(self):
        for rows in ([],[(1,.1)],[(0,.1),(0,.2)],[(0,.2),(480,.2)],[(0,float('nan'))],
                     [(0,-1.)],[(0,.1),(2,.1),(1,.1)]):
            with self.assertRaises(ValueError):
                schedule(rows,True)

    def test_copy_preserves_original_indices(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/'frames.mjpg').write_bytes(b'a\xff\xd9b\xff\xd9c\xff\xd9')
            (base/'capture.json').write_text(json.dumps(dict(frames=[[s,3*s,3,s+10] for s in range(3)])))
            subset(base,base/'trial',{0,2})
            self.assertEqual((base/'trial'/'frames.mjpg').read_bytes(),b'a\xff\xd9c\xff\xd9')
            data=json.loads((base/'trial'/'capture.json').read_text())
            self.assertEqual(data['frames'],[[0,0,3,10],[2,3,3,12]])
            with self.assertRaises(ValueError):
                subset(base,base/'bad',{0,3})

    def estimate(self):
        x=np.full((len(Q),2,3),np.nan)
        x[:2]=[[100.,200.,50.],[12.,-10.,1.]]
        labels=np.full(len(Q),'A',object)
        return x,np.zeros(len(Q),bool),labels

    def test_deadline_equality_and_no_future_projection(self):
        done={45:1.55,48:1.66}
        est=self.estimate()
        out,src,reasons=deliver(est,done,'wait50')
        self.assertEqual(list(src[:3]),[0,-1,-1])
        self.assertEqual(reasons[:3],['supported','late','unprocessed'])
        out,src,_=deliver(est,done,'project50')
        self.assertEqual(list(src[:5]),[0,0,1,1,-1])
        np.testing.assert_allclose(out[0][1,0],[101.2,199.,50.1])
        self.assertIsNone(out[2][1])
        self.assertEqual(est[0][0,0,0],100.)
        self.assertEqual(deliver(est,done,'project0')[1][0],-1)

    def test_audit_support_never_selects_the_source(self):
        est=self.estimate()
        est[1][1]=True
        done={45:1.53,48:1.62}
        _,src,reason=deliver(est,done,'project50')
        self.assertEqual(src[2],1)
        self.assertEqual(reason[2],'unsupported')
        with self.assertRaises(ValueError):
            deliver(est,{45:1.53},'exact')

    def test_report_counts_abstentions(self):
        rows=[dict(reason='no_fix',baseline='supported'),
              dict(reason='supported',baseline='late',along_m=-22.,speed_mps=-2.,height_m=.1,age_s=.1)]
        out=queries(rows)
        self.assertEqual([out[x] for x in ('positions','gains','losses','outside20','predicted')],[1]*5)
        self.assertEqual(out['along_mae_m'],22.)
        self.assertIsNone(queries(rows[:1])['along_mae_m'])
        self.assertEqual(percentile([3.,0.,7.],50),3.)
        self.assertIsNone(percentile([],95))
        data=[dict(control='missing',plus40='missing',minus40='missing',baseline='ahead'),
              dict(control='behind',plus40='ahead',minus40='behind',baseline='missing')]
        c=decisions(data)
        self.assertEqual([c[k] for k in ('usable','missing','plus40_gains','plus40_losses','false_direction')],[1]*5)

    def test_estimate_consistency(self):
        class Reference:
            def execute(self,sql,args):
                return [(0,None,None,'missing'),(1,2.,5.,'inside')]
        first=(0,3,1,None,None,'missing')
        check_baseline(Reference(),1,[first,(1,4,4,2.,5.,'inside')])
        for row in [(1,4,4,-1.,5.,'inside'),(1,4,4,None,None,'missing')]:
            with self.assertRaises(ValueError):
                check_baseline(Reference(),1,[first,row])
