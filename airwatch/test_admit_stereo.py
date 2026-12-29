import unittest

from .admit_stereo import admit,order,weather_order,RATES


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

    def test_weather_order(self):
        cells=[dict(config=i,sky=sky,sha=(i,sky)) for i in range(5)
               for sky in ('cold-front','sunset','high-noon')]
        jobs=list(weather_order(cells))
        self.assertEqual(len(jobs),60)
        for i in range(5):
            a,b=([(r['sky'],hz) for j,r,hz in jobs if j==block and r['config']==i]
                 for block in (0,1))
            self.assertEqual(a,b[::-1])
            self.assertEqual({sky for sky,hz in a},{'cold-front','sunset'})
            self.assertEqual([hz for sky,hz in a[::2]],[hz for sky,hz in a[1::2]])
        with self.assertRaises(ValueError):
            list(weather_order(cells[1:]))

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

    def test_unrecorded_slots(self):
        from .admit_audit import check_schedule,decisions
        slots=[s for s in range(480) if s not in (47,48)]
        src={'samples':[dict(slot=s) for s in slots]}
        data=dict(samples=[r for r in src['samples'] if admit(r['slot'],20)],
                  dropped=[s for s in slots if not admit(s,20)],summary=dict(rate=20,capacity=1))
        available=check_schedule(data,src,20,True)
        self.assertEqual(available[49]['slot'],49)
        status=list(decisions(available,20))
        self.assertEqual(status[47:51],[(47,0,'no_image'),(48,0,'no_image'),
                                       (49,1,'kept'),(50,0,'rate')])
        self.assertEqual(sum(r[1] for r in status),319)
        with self.assertRaises(ValueError):
            check_schedule(data,src,20)
        data['dropped'].append(47)
        with self.assertRaises(ValueError):
            check_schedule(data,src,20,True)

    def test_absent_query_not_counted_as_late(self):
        from .admit_report import timing
        frames={('a',s):dict(slot=s,finish_s=s/30.+.01,changed_a=0,changed_b=0)
                for s in range(480) if s!=48}
        kept={key:r for key,r in frames.items() if admit(key[1],20)}
        result=timing(kept,frames)
        self.assertEqual((result['query_count'],result['query_late50']),(130,0))
        del kept['a',51]
        with self.assertRaises(ValueError):
            timing(kept,frames)
