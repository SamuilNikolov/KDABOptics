import json
import unittest

import numpy as np

from . import image_epoch_stream as stream
from . import image_geometry_results as original
from . import image_geometry_trials as panels
from . import image_sparse as model
from .image_sparse_stream import Reader,demo,verify


def fixture():
    frames,rows = [],[]
    for event in demo(0.):
        if 't' in event:
            row = np.zeros(model.epoch.study.CAMERA)
            row[:7] = event['t'],event['arrival'],*event['objects'][0],1.
            frames.append(row)
        else:
            t = event['api']
            r = np.zeros(19)
            r[:8] = event['release'],t,*event['point'],*event['velocity']
            r[9] = t-(2.8 if t>=6 else 0.)
            r[14] = event['sample'] is None
            r[15:17] = 70.*(t>=6)
            rows.append(r)
    return np.array([len(frames)]),np.array([len(rows)]),np.array(frames),np.array(rows)


class SparseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))

    def test_new_seeds(self):
        role,start,n = panels.SPLITS[panels.SPARSE]
        self.assertEqual((role,n%40),('test',0))
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.SPARSE:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_scopes_and_prior_age(self):
        ns = np.array([3,0,3])
        release = np.array([1.,2.,6.,1.,2.,3.])
        api = release-.1
        tags = np.array([.4,np.nan,np.nan,np.nan,2.5,2.6])
        _,v,idx = model.select(ns,release,api,tags,'carry')
        np.testing.assert_allclose(v,[.4,1.4,np.nan,np.nan,np.nan,2.6])
        np.testing.assert_array_equal(idx,[0,0,0,2,2,2])
        _,v,idx = model.select(ns,release,api,tags,'bridge')
        np.testing.assert_allclose(v,[.4,2.6])
        np.testing.assert_array_equal(idx,[0,2])
        with self.assertRaises(ValueError):
            model.select(ns,release,api,tags,'unknown')

    def test_no_later_values(self):
        ds = fixture()
        tags = model.channel(ds,'loss')
        for policy in model.POLICIES:
            _,v,i = model.select(ds[1],*ds[3][:,:2].T,tags,policy)
            for n in range(1,len(tags)):
                _,q,j = model.select(np.array([n]),*ds[3][:n,:2].T,tags[:n],policy)
                np.testing.assert_allclose(v[:len(q)],q)
                np.testing.assert_array_equal(i[:len(q)],j)

    def test_unmodified_baseline(self):
        ds = fixture()
        for source,old in [('complete','ms50'),('loss','loss')]:
            previous = original.predictions(ds,self.spec,old)
            observed = model.predict(ds,model.channel(ds,source),'adjacent',self.spec)
            for method,policy in model.METHODS.items():
                a,b = previous[method,policy],observed[method]
                np.testing.assert_equal(a['control'],b['control'])
                for sign in ('forward','backward'):
                    for key in a[sign]:
                        np.testing.assert_equal(a[sign][key],b[sign][key])

    def test_decisions_independent_of_truth(self):
        ds = fixture()
        tag = model.channel(ds,'loss')
        orig = model.decisions(ds,tag,'bridge',self.spec)
        ds[2][:,6] = 0.
        ds[3][:,8:16] = -50.
        ds[2][:,5] = 725.
        other = model.decisions(ds,tag,'bridge',self.spec)
        for k in model.METHODS:
            for a,b in zip(orig[k],other[k],strict=True):
                for q in ('time','issued','point','eligible'):
                    np.testing.assert_equal(a[q],b[q])
            self.assertTrue(orig[k][1]['verified'][0])
            self.assertFalse(other[k][1]['verified'][0])

    def test_delivered_replay(self):
        for method in model.METHODS:
            for source in model.SCENARIOS:
                stats = verify(fixture(),self.spec,source,method)
                if source=='loss':
                    self.assertEqual(stats['issued'],[0,1,1])
                if source=='absent':
                    self.assertEqual(stats['issued'],[0,0,0])

    def test_tie_and_future(self):
        reader = Reader(self.spec)
        reader.report(.3,0.,0.,[0.,500.,0.],[40.,0.,0.])
        held = reader.previous
        for i,stamp in [(1,None),(2,3.)]:
            reader.report(i+.3,i,stamp,[40.*i,500.,0.],[40.,0.,0.])
            self.assertIs(held,reader.previous)
            with self.assertRaises(ValueError):
                reader.frame(i+.3,i,[])
            with self.assertRaises(ValueError):
                reader.report(i+.4,i-.1,None,[0.,500.,0.],[40.,0.,0.])
        reader.reset()
        self.assertIsNone(reader.last_report)
        self.assertIsNone(reader.previous)
        with self.assertRaises(ValueError):
            reader.report(.2,0.,None,[np.nan,0.,0.],[1.,0.,0.])

    def test_demo_and_gap_limit(self):
        for sign in (-1.,1.):
            for method in model.METHODS:
                x = stream.replay(Reader(self.spec,method),demo(70.*sign))
                self.assertAlmostEqual(x['release_s'],7.6)
                self.assertAlmostEqual(x['exposure_s'],4.2)
                self.assertAlmostEqual(x['displacement_m'],70.*sign)
                data = list(demo(70.*sign))
                for e in data:
                    if e.get('api') in (3,4):
                        e['sample'] = None
                self.assertIsNone(stream.replay(Reader(self.spec,method),data))
        self.assertIsNone(stream.replay(Reader(self.spec),demo(0.)))
        with self.assertRaises(ValueError):
            Reader(self.spec,'unknown')
