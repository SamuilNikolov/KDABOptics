import unittest

from .pass_selection import rank,POSITIVE,CANDIDATES


class SelectionTests(unittest.TestCase):
    def test_screen_then_prompt_then_accuracy(self):
        controls = [dict(policy=m,scope='all',episodes_per_hour=.2,active_fraction=.0001)
                    for m in CANDIDATES for j in range(15)]
        stations = [dict(method=m,direction=k,metres=d,raw=0,windows=320,by_2s=min(i+1,3),optical_5m=i)
                    for i,m in enumerate(CANDIDATES) for j in range(16)
                    for k,d in (*POSITIVE,('radial',150))]
        self.assertEqual(rank(controls,stations)[0]['method'],'joint3')
        stations[-1]['raw'] = 17
        self.assertEqual(rank(controls,stations)[0]['method'],'joint_soft')
        for a in controls:
            a['episodes_per_hour'] = .55+CANDIDATES.index(a['policy'])*.05
        r = rank(controls,stations)
        self.assertEqual(r[0]['method'],'joint5')
        self.assertTrue(all(not a['eligible'] for a in r))
        with self.assertRaises(ValueError):
            rank(controls,stations[:-1])
