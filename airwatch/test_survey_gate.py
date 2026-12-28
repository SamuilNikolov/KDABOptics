import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from optics import Lens,axes
from .resection import calibration,solve,FIELDS
from .survey_gate import verify,decide,surveys,main
from .survey_trials import reports,neighbors,restrict,survey,Q,fingerprint
from .survey_transitions import transitions
from .timing_hints import Evidence


class SurveyGate(unittest.TestCase):
    def setUp(self):
        self.b=Lens(None,dict(size=[1280,720],principal_px=[639.5,359.5],
                              fit=1,k=[0.]*4,projection=1,fov=9.))
        self.b.eye=np.array([14.,-3.,8.])
        self.b.R=axes(120.,-2.)
        from copy import copy
        self.a=copy(self.b)
        self.a.eye=self.b.eye+[0.,-28.,0.]
        self.axis=np.array([0.,1.,0.])
        self.initial=reports((self.a,self.b),self.axis,'mixed')[0]
        self.fit,self.controls=survey(self.b,478,0.,0.)
        self.xyz=self.controls[0]
        self.mark=self.b.project(self.xyz)[0]

    def test_keep_good_initial(self):
        result=decide(self.b,None,(self.xyz,self.mark))
        self.assertEqual(result.action,'keep')
        self.assertIsNone(result.after)
        self.assertAlmostEqual(result.before.rms_px,0.)

    def test_holdout(self):
        proposal=solve(self.initial,*self.fit,move=True).lens
        self.assertIsNotNone(proposal)
        before=fingerprint(proposal)
        result=decide(self.initial,proposal,self.controls)
        self.assertEqual(result.action,'update')
        self.assertEqual(before,fingerprint(proposal))
        self.assertEqual(decide(self.initial,None,self.controls).action,'withhold')

    def test_translation_and_subpixel(self):
        for offset in ([.45,.3],[5.,0.]):
            r=verify(self.b,self.xyz,self.mark+offset)
            self.assertEqual(r.status,'residual')
            self.assertGreater(r.mean_px,.5)
        self.assertTrue(verify(self.b,self.xyz,self.mark+[.2,-.2]).ok)
        self.assertEqual(verify(self.b,self.xyz[:9],self.mark[:9]).status,'sparse')
        self.assertEqual(verify(self.b,self.xyz,self.mark*.01).status,'cluster')

    def test_correlated_labels(self):
        fit,honest=survey(self.b,478,5.,0.)
        _,biased=survey(self.b,478,5.,5.)
        bad=solve(self.initial,*fit,move=True).lens
        self.assertIsNotNone(bad)
        self.assertEqual(decide(self.initial,bad,honest).action,'withhold')
        self.assertEqual(decide(self.initial,bad,biased).action,'update')

    def test_missing_lock(self):
        values=(np.ones((len(Q),2,3)),np.ones(len(Q),bool),np.full(len(Q),'test',object))
        x,bad,labels=restrict(values,True,False)
        self.assertTrue(np.isfinite(x[Q<8.]).all())
        self.assertFalse(np.isfinite(x[Q>=8.]).any())
        self.assertFalse(bad[Q>=8.].any())
        self.assertIsNone(labels[-1])
        self.assertFalse(np.isfinite(restrict(values,False,True)[0]).any())
        self.assertTrue(np.isfinite(values[0]).all())

    def test_overlap(self):
        def point(v):
            x=np.asarray(v,float)
            return Evidence(x,x,np.isfinite(x))
        before=point([20.,-22.,0.,0.,np.nan]),np.zeros(5,bool)
        after=point([0.,21.,8.,0.,33.]),np.array([0,0,1,0,0],bool)
        grid=transitions(before,after,0.)
        self.assertEqual(grid['ahead']['inside'],1)
        self.assertEqual(grid['behind']['ahead'],1)
        self.assertEqual(grid['inside']['unavailable'],1)
        self.assertEqual(grid['unavailable']['ahead'],1)
        self.assertEqual(sum(sum(row.values()) for row in grid.values()),5)

    def test_off_grid(self):
        true=fingerprint(self.b)
        for case in ('mixed','drift','principal'):
            cases=list(neighbors(self.a,reports((self.a,self.b),self.axis,case),self.axis))
            self.assertEqual(len(cases),11)
            self.assertTrue(all(fingerprint(late)!=true for _,late in cases))
        self.assertEqual(true,fingerprint(self.b))

    def test_duplicate(self):
        def row(i,x,v):
            return dict(zip(FIELDS,[str(i),'check',*x,*v]))
        a=row(1,self.xyz[0],self.mark[0])
        for b in (a,row(2,self.xyz[0],self.mark[1]),row(3,self.xyz[1],self.mark[0])):
            with self.assertRaises(ValueError):
                surveys([a],[b])
        with self.assertRaises(ValueError):
            surveys([a],[dict(row(2,self.xyz[1],self.mark[1]),split='fit')])
        with self.assertRaises(ValueError):
            verify(self.b,self.xyz,self.mark+np.nan)

    def test_cli(self):
        with TemporaryDirectory() as folder:
            a,b,c,d=[Path(folder)/s for s in ['field.json','survey.csv','extra.csv','answer.json']]
            a.write_text(json.dumps(calibration(self.initial)))
            def save(file,xyz,uv,mask):
                lines=[','.join(FIELDS)]
                for i,(x,y,m) in enumerate(zip(xyz,uv,mask)):
                    lines.append(','.join(map(str,[file.stem+str(i),'fit' if m else 'check',*x,*y])))
                file.write_text('\n'.join(lines))
            save(b,*self.fit)
            with patch('sys.argv',['camera',str(a),str(b),str(c),str(d)]):
                save(c,self.xyz,self.mark+5.,np.zeros(len(self.mark),bool))
                with self.assertRaises(SystemExit) as err:
                    main()
                self.assertEqual(err.exception.code,2)
                self.assertFalse(d.exists())
                save(c,*self.controls,np.zeros(len(self.mark),bool))
                main()
                self.assertIn('cameras',json.loads(d.read_text()))
                with self.assertRaises(FileExistsError):
                    main()
