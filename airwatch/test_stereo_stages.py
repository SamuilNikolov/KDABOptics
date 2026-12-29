import csv
from pathlib import Path
import unittest

import numpy as np

from . import stereo_stages as pipeline
from .stage_report import verify


class PipelineTests(unittest.TestCase):
    def test_capacity_and_stage_order(self):
        data=[(s,.019,.037,.004,.013) for s in range(8)]
        cols='slot first_s second_s group_s service finish_s admitted first_done prep_done second_done join_start prep_s'
        for mode in pipeline.QUEUES:
            trace=[dict(zip(cols.split(),r,strict=True)) for r in pipeline.schedule(data,mode)]
            verify(trace,mode)
            trace[3]['second_done']-=.002
            with self.assertRaises(ValueError):
                verify(trace,mode)
        serial=list(pipeline.schedule(data,'parallel_extra8'))
        two=list(pipeline.schedule(data,'two_extra8'))
        split=list(pipeline.schedule(data,'split_extra8'))
        self.assertLess(split[-1][5],two[-1][5])
        self.assertLess(two[-1][5],serial[-1][5])
        with self.assertRaises(ValueError):
            list(pipeline.schedule([(4,.01,.01,.01,.02)],'two'))

    def test_failure_versus_latency(self):
        n=len(pipeline.Q)
        x=np.ones((n,2,3))
        x[4]=np.nan
        obs=x,np.zeros(n,bool),np.full(n,'A',object)
        done={s:s/30.+.021 for s in range(480)}
        s=round(pipeline.Q[4]*30)
        # An explicit miss ends eligibility for the next projection as well.
        done[s+3]+=.04
        for rule in ['stop33','history33']:
            out,src,why=pipeline.select(obs,done,rule)
            self.assertEqual(why[4:6],['failed_fit','failed_fit'])
            self.assertTrue(np.isnan(out[0][4:6]).all())
            self.assertEqual(list(src[4:6]),[-1,-1])
        delayed=dict(done)
        delayed[s]=s/30.+.15
        for arrival in [delayed,{k:v for k,v in done.items() if k!=s}]:
            _,src,_=pipeline.select(obs,arrival,'stop33')
            self.assertEqual(list(src[4:6]),[3,3])
        self.assertEqual(pipeline.select(obs,done,'stop0')[1][4],3)
        self.assertEqual(pipeline.select(obs,done,'stop0')[1][5],-1)

    def test_unfinished_values_cannot_change_projection(self):
        done={s:s/30.+.060 for s in range(480)}
        n=len(pipeline.Q)
        def trial(value):
            x=np.ones((n,2,3))
            x[3:]=value
            return pipeline.select((x,np.zeros(n,bool),np.full(n,None)),done,'history33')
        earlier,src,why=trial(2.)
        later,ids,_=trial(np.nan)
        self.assertEqual(why[1],'short_run')
        self.assertEqual(src[3],2)
        self.assertEqual(ids[3],2)
        np.testing.assert_array_equal(earlier[0][:4],later[0][:4])

    def test_published_accounting(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'stage_recovery.csv').open() as f:
            rows={(r['queue'],r['sky'],r['rule']):r for r in csv.DictReader(f)}
        self.assertEqual(len(rows),252)
        for (q,s,p),r in rows.items():
            base=rows[q,s,'offline']
            def get(k):
                return int(r[k])
            self.assertEqual(get('far'),int(base['far'])+get('far_added')+
                             get('far_crossed')-get('far_no_longer'))
            self.assertEqual(get('available'),int(base['available'])+get('gained')-get('lost'))
            self.assertEqual(get('ticks'),sum(map(get,['positions','unsupported','failed_fit',
                                                        'short_run','late','unprocessed','no_fix'])))
            if p in ('stop33','history33'):
                self.assertLessEqual(get('positions'),int(rows[q,s,'project33']['positions']))
        with (root/'stage_costs.csv').open() as f:
            self.assertEqual({r['queue'] for r in csv.DictReader(f)},set(pipeline.QUEUES))
