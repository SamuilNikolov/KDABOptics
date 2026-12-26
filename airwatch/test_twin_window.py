import unittest

from .position_join import Observation
from .twin_window import radius,release_order,select
from .window_results import score


class WindowTests(unittest.TestCase):
    def test_first_release_only_even_if_key_gets_earlier_stamp(self):
        snapshots = (1.,2.)
        receipts = [(1.,0,0,Observation(.9,token=10)),
                    (1.1,2,0,Observation(.9,token=10)),
                    (1.5,1,0,Observation(.5,token=10)),
                    (2.1,2,1,Observation(.9,token=10))]
        fast,direct,skips,_ = select(receipts,snapshots,3.,0.)
        self.assertEqual((fast,direct,skips),({0:(.9,1.1)},1,1))
        slow,direct,skips,_ = select(receipts,snapshots,3.,.55)
        self.assertEqual((slow,direct,skips),({0:(.5,1.55)},1,1))
        changed = receipts[:2]+[(1.8,1,0,Observation(.4,token=10))]
        self.assertEqual(select(changed,snapshots,3.,.55)[0],{0:(.9,1.55)})
        self.assertEqual(select(changed,snapshots,3.,.55)[0],
                         select(receipts[:2],snapshots,3.,.55)[0])

    def test_delivery_order_and_end_of_clip(self):
        obs = Observation(.5,token=1)
        events = [(2.3,2,0,obs),(2.,1,0,obs),(1.1,2,0,obs)]
        self.assertEqual([(t,k) for t,k,_,_ in release_order(events,[1.],1.)],
                         [(2.,1),(2.,2),(2.3,2)])
        self.assertEqual(select(events,[1.],1.999,1.)[0],{})
        with self.assertRaises(ValueError):
            list(release_order(events,[1.],1.01))

    def test_future_pairs_are_unavailable(self):
        pairs = [(2.,1.),(4.,3.5),(7.,2.),(7.,3.)]
        self.assertIsNone(radius(pairs,3.8,2.,3.))
        self.assertEqual(radius(pairs,4.,2.,3.),1.)
        self.assertEqual(radius(pairs,7.,2.,3.),0.)
        with self.assertRaises(ValueError):
            radius(pairs,2.,3.,3.)

    def test_withheld_control_does_not_earn_credit(self):
        event = [False,True,4.,25.,25.]
        arms = {'0':event,'1':event,'-1':[False,True,4.,-25.,-25.]}
        support = {'0':None,'1':1.1,'-1':1.}
        r = dict(arms=arms,n=5,direct=2,support=support,old_repeat=0,skips=1)
        self.assertEqual(score(r,None)['false'],1)
        result = score(r,1.)
        self.assertEqual(result['false'],0)
        self.assertEqual(result['first'],1)
        self.assertEqual(result['lost_accurate'],1)
        self.assertEqual(result['paired_first'],0)
        self.assertEqual(result['within6'],0)
