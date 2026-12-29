import unittest

from .admit_stereo import admit,order,RATES


class AdmissionTests(unittest.TestCase):
    def test_grid(self):
        prior=set(range(480))
        for hz in RATES:
            kept={s for s in range(480) if admit(s,hz)}
            self.assertTrue(kept<=prior)
            self.assertTrue(set(range(0,480,3))<=kept)
            self.assertEqual(len(kept),hz*16)
            for end in range(60,181,15):
                self.assertGreaterEqual(len(kept&set(range(end-60,end))),2*hz-1)
            prior=kept
        for s,hz in ((480,30),(-1,25),(0,15)):
            with self.assertRaises(ValueError):
                admit(s,hz)

    def test_reversed_order(self):
        cells=[{'sha':str(i)} for i in range(5)]
        jobs=list(order(cells))
        self.assertEqual(len(jobs),30)
        for cell in cells:
            a,b=([hz for j,c,hz in jobs if j==block and c==cell] for block in range(2))
            self.assertEqual(set(a),set(RATES))
            self.assertEqual(a,b[::-1])
        with self.assertRaises(ValueError):
            list(order([cells[0]]*5))

    def test_query_metrics(self):
        from .admit_report import timing,longest
        def rows(hz,slow):
            return {('a',s):dict(slot=s,finish_s=s/30.+(.1 if s in slow else .01),
                    changed_a=0,changed_b=0) for s in range(480) if admit(s,hz)}
        x=timing(rows(20,[45,48,78]),rows(30,[45,60]))
        self.assertEqual((x['skipped'],x['query_count'],x['query_late50']),(160,131,3))
        self.assertEqual((x['added50'],x['saved50']),(2,1))
        self.assertEqual(longest([dict(status=s) for s in
                         ('late','no_fix','supported','late','late','unsupported')]),3)
