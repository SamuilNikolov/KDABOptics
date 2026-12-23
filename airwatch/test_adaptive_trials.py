from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from . import adaptive_batch as batch,block_trials as earlier,weather_campaign
from .adaptive_trials import (Fleet,assess,design,estimate,inputs,prepare,profiles,spatial,
                              station,tasks,validate)


class StationTests(unittest.TestCase):
    def test_reference_and_optical_evidence_match(self):
        fleet = Fleet()
        spec = next(tasks())
        _,data = prepare(fleet,spec,design()['namespace'],'development')
        cases = profiles(data)
        for k in ('switch','sudden6'):
            a = cases[k]
            ref = cases['nominal' if k=='switch' else 'quick']
            np.testing.assert_array_equal(a.noise[a.t<0],ref.noise[ref.t<0])
            np.testing.assert_array_equal(a.observed,ref.observed)
        for k in ('combined','quick','switch'):
            scene = cases[k]
            d = spatial(scene,1)
            x = inputs(scene,d,200)
            old = earlier.assess(scene,d,*earlier.predict(x))
            result = assess(scene,d,*estimate(x))
            for m in ('angle60','robust45','robust5'):
                self.assertEqual({a:v for a,v in old[m].items() if a!='block'},
                                 {a:result[m][a] for a in ('early','time','aligned','error','split')})

    def test_timing_envelope(self):
        spec = list(tasks())[-1]
        r = station(Fleet(),spec,design())
        validate(spec,r)
        row = r['profiles']['quick']['0']['best14']
        i = next(i for i,v in enumerate(row['split']) if v is not None)
        row['required'][i] = row['error'][i]+1.
        with self.assertRaises(ValueError):
            validate(spec,r)

    def test_refuse_existing_or_incomplete_work(self):
        with TemporaryDirectory() as temp,patch.object(weather_campaign,'LOGS',Path(temp)/'locks'), \
                patch.object(batch,'ready',return_value=True),patch.object(batch,'sequential') as launch:
            root = Path(temp)
            until = batch.now()+timedelta(minutes=2)
            with patch.object(batch.block_camera,'design',return_value=({},[])), \
                    patch.object(batch,'read',return_value={'invalid':True}):
                with self.assertRaises(ValueError):
                    batch.batch(root,until)
            (root/'Adaptive892.err').touch()
            with self.assertRaises(FileExistsError):
                batch.batch(root,until)
            launch.assert_not_called()
