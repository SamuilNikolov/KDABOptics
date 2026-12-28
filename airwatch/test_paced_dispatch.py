from collections import Counter
import unittest

from .paced_dispatch import order,pending,audit,MODES


def sample(slot,now,done):
    return dict(slot=slot,dispatch_s=now,decoded_s=now+.001,completion_s=done,
                seconds=[0.,0.,0.,0.,done-now-.001])


class DispatchTests(unittest.TestCase):
    def test_rotating_order(self):
        seq=list(order())
        self.assertEqual(len(seq),36)
        self.assertEqual(len({(view,mode,rank) for _,view,rank,mode in seq}),36)
        self.assertEqual(Counter(v for r,v,k,m in seq),{i:9 for i in range(4)})
        self.assertEqual({m for _,_,_,m in seq},set(MODES))

    def test_same_pass_arrivals(self):
        slots=[0,1,3,4,7]
        self.assertIsNone(pending(slots,1,.01,'fifo'))
        self.assertEqual(pending(slots,1,.1,'latest'),2)
        self.assertEqual(pending(slots,1,.1,'fifo'),1)
        self.assertEqual(pending(slots,1,.0999999,'latest'),1)

    def test_skip_is_allowed_only_for_waiting_jobs(self):
        trace=dict(mode='latest',arrivals=[0,1,2,3],
                   samples=[sample(0,0.,.089),sample(2,.09,.099),sample(3,.1,.15)])
        audit(trace)
        trace['mode']='fifo'
        with self.assertRaises(ValueError):
            audit(trace)
        trace['mode']='latest'
        trace['samples'][1]=sample(2,.061,.097)
        with self.assertRaises(ValueError):
            audit(trace)

    def test_cadence_and_missing_exposures(self):
        trace=dict(mode='stride20',arrivals=[0,1,2,5,6],
                   samples=[sample(0,0.,.03),sample(1,.034,.06),sample(6,.201,.24)])
        audit(trace)
        trace['samples'].pop()
        with self.assertRaises(ValueError):
            audit(trace)

    def test_malformed_service(self):
        for value in (-.1,float('inf'),float('nan')):
            with self.assertRaises(ValueError):
                audit(dict(mode='fifo',arrivals=[0],samples=[sample(0,0.,value)]))
