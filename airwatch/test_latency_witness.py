"""No external data required for the second-clock tests."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from .freshness_trials import draw
from .latency_witness import PositionClock,observe,replay,transform,METHODS
from .witness_run import specification,case,BLOCK,CONDITIONS,SIZES,OFFSETS
from .witness_stream import retime,demo
from .witness_analysis import estimates
from .latency_run import save


class TestClock(unittest.TestCase):
    def test_atomic_retry(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'progress.json'
            save(f,{'n':1})
            replace = Path.replace
            calls = []
            def busy(path,dest):
                calls.append(path)
                if len(calls)==1:
                    raise PermissionError('sharing violation')
                return replace(path,dest)
            with patch.object(Path,'replace',busy):
                save(f,{'n':2})
            self.assertEqual(len(calls),2)
            self.assertEqual(f.read_text().strip(),'{"n": 2}')

    def test_paired_analysis(self):
        def records():
            for i in range(2*BLOCK):
                _,quality,sizes,offset = specification(i)
                data = np.zeros((2,len(METHODS),4,4,5),int)
                data[:,1,::2,:,3:] = int(i<BLOCK)
                yield dict(index=i,quality=quality,sizes=sizes,offset=offset),data
        rows = {x['subset']:x for x in estimates(records())
                if x['clock']=='matched' and x['condition']=='precise'}
        self.assertEqual(rows['all']['within5_delta_pp'],25.)
        self.assertEqual(rows['all']['within5_mcse_pp'],25.)
        self.assertEqual(rows['ahead']['signed_pct'],50.)
        self.assertEqual(rows['behind']['signed_pct'],0.)

    def test_demo(self):
        result = {(r['clip'],r['case'],r['method']):r['image_backed_m'] for r in demo()}
        for label in ('airbus','diamond'):
            self.assertLess(result[label,'hidden','original'],-15.)
            self.assertIsNone(result[label,'hidden','matched'])
            self.assertIsNone(result[label,'cancellation','original'])
            self.assertAlmostEqual(result[label,'cancellation','matched'],25.,delta=3.)
        self.assertIsNone(result['airbus','combined','matched'])
        self.assertAlmostEqual(result['diamond','combined','matched'],-25.,delta=2.)

    def test_stream(self):
        e = dict(kind='report',arrival_s=4.1,data=dict(t=4.,seen_pos=.1,id='A',matched_position_t=3.6))
        dup = dict(e,arrival_s=4.15)
        missing = dict(kind='report',arrival_s=5.2,data=dict(t=5.,seen_pos=.1,id='A'))
        counts = Counter()
        rows = list(retime([e,dup,missing],'A','matched',counts))
        self.assertEqual(counts,dict(duplicate=1,matched=1,no_time=1))
        self.assertEqual(rows[0]['data'],dict(t=4.,position_t=3.6,id='A'))
        self.assertIn('seen_pos',e['data'])
        conflict = dict(dup,data=dict(e['data'],matched_position_t=3.8))
        with self.assertRaises(ValueError):
            list(retime([e,conflict],'A','carry',Counter()))

    def test_missing(self):
        with self.assertRaises(ValueError):
            PositionClock('coast')
        for mode in METHODS:
            c = PositionClock(mode)
            self.assertEqual(c.update(5.,5.,4.9,4.6),4.9 if mode=='original' else 4.6)
            expected = None if mode=='matched' else (5.9 if mode=='original' else 5.6)
            self.assertEqual(c.update(6.,6.,5.9),expected)
            self.assertEqual(c.update(9.,9.,8.9),8.9 if mode=='original' else None)

    def test_order_and_late_match(self):
        c = PositionClock('carry')
        c.update(5.2,5.,4.9,4.6)
        self.assertIsNone(c.update(5.3,4.,3.9))
        with self.assertRaises(ValueError):
            c.update(4.9,4.8,4.7)
        with self.assertRaises(ValueError):
            c.update(7.,7.,float('nan'))
        self.assertIsNone(PositionClock('matched').update(4.,4.,3.9,4.1))

    def test_balance(self):
        self.assertEqual(len(set(specification(i)[1:] for i in range(BLOCK))),
                         len(CONDITIONS)*len(SIZES)*len(OFFSETS))
        self.assertEqual({specification(i)[0] for i in range(len(CONDITIONS))},{500000})

    def test_pairing(self):
        name = 'cross_70_750'
        scene = draw(name,17,Path('.'),None)
        onset,packets,repeat,w = observe(scene,17,name,'precise')
        matches = transform(scene,packets,w,'matched',(10,65),onset)
        self.assertTrue(matches)
        self.assertEqual(set(matches),{i for i in w if packets[i][0].arrival-scene[7][i]<=3.})
        for i,(fix,states) in matches.items():
            self.assertEqual(fix.point,packets[i][0].point)
            self.assertAlmostEqual(fix.t,w[i])
            self.assertAlmostEqual(np.linalg.norm(np.subtract(states[-50],fix.point)),
                                   65. if scene[7][i]>=onset else 0.)
        a = list(replay(name,17,Path('.'),None,'precise',(10,65),0.))
        b = list(replay(name,17,Path('.'),None,'shared',(10,65),0.))
        self.assertEqual(a[0],b[0])
        for r in a:
            flags = case(r,(10,65))
            self.assertTrue(((flags&1)==(flags[:1]&1)).all())
            self.assertTrue(((flags>>4)<=(flags>>3&1)).all())
