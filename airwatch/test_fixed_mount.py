import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from .fixed_mount import check,center_bound,main
from .resection import calibration,FIELDS
from .survey_trials import survey
from .test_reference_transfer import camera


class FixedMount(unittest.TestCase):
    def setUp(self):
        self.lens=camera()
        fit,(xyz,uv)=survey(self.lens,985,0.,0.)
        self.points=xyz,self.lens.project(xyz)[0]
        self.mount=dict(enu=self.lens.eye.tolist(),radius_m=.03)

    def test_bound(self):
        self.assertAlmostEqual(center_bound([0,0,0],[.03,.04,0],.03),.08)
        for v in (-1.,True,np.inf,np.nan):
            with self.assertRaises(ValueError):
                center_bound([0.,0.,0.],[0.,0.,0.],v)
        with self.assertRaises(ValueError):
            center_bound([0.,0.,0.],[0.,0.],0.)

    def test_centers(self):
        def trial(m):
            return check(self.lens,self.points,m,.10)
        self.assertEqual(trial(self.mount).action,'accept')
        self.assertEqual(trial(dict(self.mount,radius_m=.11)).status,'position')
        self.assertEqual(trial(None).status,'unsurveyed')
        self.assertEqual(trial(dict(enu=[0.,0.,0.])).status,'unsurveyed')
        self.assertEqual(check(None,self.points,None,.10).status,'unregistered')
        with self.assertRaises(ValueError):
            check(self.lens,self.points,self.mount,-.05)

    def test_shared_error(self):
        xyz,uv=self.points
        delta=np.array([.9,.1,.0])
        self.lens.eye+=delta
        controls=xyz+delta,uv
        self.assertEqual(check(self.lens,controls,self.mount,.1).action,'withhold')
        shared=dict(self.mount,enu=self.lens.eye.tolist())
        self.assertEqual(check(self.lens,controls,shared,.1).action,'accept')
        self.assertEqual(check(self.lens,(xyz+delta,uv+2.),shared,.1).action,'withhold')

    def test_cli(self):
        with TemporaryDirectory() as folder:
            a,b,c,d=[Path(folder)/s for s in ('field.json','marks.csv','mount.json','new.json')]
            a.write_text(json.dumps(calibration(self.lens)))
            lines=[','.join(FIELDS)]
            for i,(x,y) in enumerate(zip(*self.points)):
                lines.append(','.join(map(str,[i,'check',*x,*y])))
            b.write_text('\n'.join(lines))
            with patch('sys.argv',['fixed',str(a),str(b),str(c),str(d),'--allowance-m','0.10']):
                c.write_text('{}')
                with self.assertRaises(SystemExit) as e:
                    main()
                self.assertEqual(e.exception.code,2)
                self.assertFalse(d.exists())
                c.write_text(json.dumps(self.mount))
                main()
                self.assertIn('cameras',json.loads(d.read_text()))
                with self.assertRaises(FileExistsError):
                    main()
