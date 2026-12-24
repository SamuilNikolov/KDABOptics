"""Check public aggregate identities without the camera cache or Torch."""
import unittest

from .check_archive import rows
from .sequence_data import PRIMARY,STRESS
from .sequence_stream import ROOT
from .sequence_witness import CASES,METHODS


class TestSequenceTables(unittest.TestCase):
    def test_frozen_thresholds(self):
        calibration = rows(ROOT/'calibration.csv')
        self.assertEqual(len(calibration),13*len(PRIMARY))
        for name in set(r['rule'] for r in calibration):
            group = [r for r in calibration if r['rule']==name]
            self.assertEqual({r['profile'] for r in group},set(PRIMARY))
            self.assertEqual(len({r['cut'] for r in group}),1)
            for r in group:
                self.assertEqual(int(r['n']),672)
                self.assertLessEqual(int(r['false']),6)

    def test_dense_trials(self):
        for trial,profiles,sizes,n in [('test',PRIMARY,(25,50),480),('stress',STRESS,(18,42),240)]:
            table = rows(ROOT/(trial+'.csv'))
            index = {(r['profile'],int(r['size']),r['rule']):r for r in table}
            self.assertEqual(len(table),len(profiles)*len(sizes)*15)
            self.assertEqual(len(index),len(table))
            for (p,d,name),r in index.items():
                self.assertIn(p,profiles)
                self.assertIn(d,sizes)
                self.assertEqual(int(r['controls']),n)
                self.assertEqual(int(r['n']),2*n)
                self.assertEqual(r['false'],index[p,sizes[0],name]['false'])
                self.assertEqual(int(r['corrected']),int(r['ahead'])+int(r['behind']))
                self.assertTrue(int(r['one_fix'])<=int(r['mixed'])<=int(r['signed'])<=int(r['responded']))
                self.assertLessEqual(int(r['signed'])+2*int(r['false']),2*n)
                self.assertAlmostEqual(100*(int(r['corrected'])-int(index[p,d,'first']['corrected']))/(2*n),
                                       float(r['vs_first_pp']),delta=.00001)
                if name.endswith('_revision'):
                    orig = index[p,d,name.removesuffix('_revision')]
                    for key in ('false','responded','signed','within5','delay_p50'):
                        self.assertEqual(r[key],orig[key])

    def test_reference_pairing(self):
        table = rows(ROOT/'witness.csv')
        self.assertEqual(len(table),len(CASES)*len(METHODS)*8)
        index = {(r['profile'],r['method'],r['clock'],r['offset']):r for r in table}
        self.assertEqual(len(index),len(table))
        for (p,m,c,t),r in index.items():
            self.assertEqual(int(r['n']),720 if t=='all' else 240)
            self.assertEqual(int(r['corrected']),int(r['ahead'])+int(r['behind']))
            if t=='all':
                for key in ('false','signed','corrected','ahead','behind'):
                    self.assertEqual(sum(int(index[p,m,c,j][key]) for j in ('0.0','-2.0','2.0')),int(r[key]))
            if c=='declared':
                self.assertEqual(float(r['corrected_pp']),0.)
                if p in ('shared','mispaired','sparse','noisy'):
                    for key in ('false','corrected','signed','within5'):
                        self.assertEqual(index['step',m,c,t][key],r[key])

    def test_repeat(self):
        table = rows(ROOT/'repeat.csv')
        index = {(r['profile'],r['method']):r for r in table}
        self.assertEqual(len(index),80)
        for (p,m),r in index.items():
            self.assertEqual(int(r['controls']),360)
            self.assertEqual(int(r['corrected']),int(r['ahead'])+int(r['behind']))
            if '_and_' in m:
                left,right = m.split('_and_')
                for other in ('declared_'+left,'eager_'+right):
                    self.assertLessEqual(int(r['false']),int(index[p,other]['false']))
