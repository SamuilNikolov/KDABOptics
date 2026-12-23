import unittest

import numpy as np

from .adaptive_controls import Fleet,ALL,packets,replay,summarize,validate


class CombinedControls(unittest.TestCase):
    def test_valid_support_and_chunk_boundaries(self):
        fleet = Fleet()
        for profile in ('both','tail6','sudden6'):
            s = dict(actor='C172P',repeat=0,profile=profile)
            data = list(packets(fleet,**s))
            a = replay(data)
            b = replay(data,chunk=173)
            for k in ALL:
                np.testing.assert_array_equal(a[2][k],b[2][k])
            summary = summarize(data,*a)
            validate(s,summary)
            summary['methods']['dual5']['only'] += 1
            with self.assertRaises(ValueError):
                validate(s,summary)

    def test_peak_can_join_existing_level_episodes(self):
        from .gap_evidence import Packet
        seq = [Packet(i/5,i/5,None) for i in range(30)]
        ready = np.ones(30,bool)
        flags = {m:np.zeros(30,bool) for m in ALL}
        flags['angle60'][[17,19]] = True
        flags['robust45'][[18,25]] = True
        rows = summarize(seq,ready,ready,flags)['methods']
        self.assertEqual(rows['angle60']['starts'],2)
        self.assertEqual(rows['robust45']['starts'],2)
        self.assertEqual(rows['robust45']['extra'],1)
        self.assertEqual(rows['robust45']['active'],4)
