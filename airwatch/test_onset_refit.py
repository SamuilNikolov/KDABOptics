import unittest
import numpy as np

from .onset_refit import LENGTH,SPLITS,RHO,bank,estimate


def examples():
    rng = np.random.default_rng(1298)
    t = np.arange(LENGTH)*.2+rng.uniform(-.009,.009,(10,LENGTH))
    u = np.zeros((*t.shape,3))
    u[:,:,1] = 1.
    p = np.zeros_like(u)
    p[:,:,1] = 2000.+30.*t+t*t
    p += (np.arange(LENGTH)>=SPLITS[:,None])[:,:,None]*[25.,10.,-12.]
    return t,u,p


class RefitTests(unittest.TestCase):
    def test_exact_step_and_separate_velocity(self):
        t,u,p = examples()
        result = estimate(t,u,p)
        stamps = t[np.arange(len(t)),SPLITS]
        for name,r in result.items():
            np.testing.assert_array_equal(r['when'],stamps)
            self.assertTrue((r['scale']>0.).all())
            if name=='enu':
                np.testing.assert_allclose(r['velocity'][:,1],30.+2.*stamps,atol=1.e-7)
                np.testing.assert_allclose(r['value'],np.tile([25.,10.,-12.],(10,1)))
            else:
                np.testing.assert_allclose(r['value'],np.tile([25.,-12.],(10,1)))
                np.testing.assert_allclose(r['velocity'],0.,atol=1.e-8)
                np.testing.assert_allclose(r['nearest'],np.hypot(25.,12.))

    def test_dense_correlated_reference(self):
        t,_,p = examples()
        noisy = p+np.random.default_rng(6).normal(0.,4.,p.shape)
        nuisance = np.stack((np.ones_like(t),t,t*t),axis=2)
        best,select = bank(t,noisy,nuisance,RHO)
        values,scales,_ = select(best)
        for i,x in enumerate(t):
            precision = np.linalg.inv(RHO**(abs(x[:,None]-x)/.2))
            choices = []
            for k in SPLITS:
                a = np.column_stack((nuisance[i],x>=x[k]))
                cov = np.linalg.inv(a.T@precision@a)
                fitted = cov@a.T@precision@noisy[i]
                errors = noisy[i]-a@fitted
                dev = np.trace(errors.T@precision@errors)
                scale = np.sqrt(cov[-1,-1])*max(1.,np.sqrt(dev/(3*(LENGTH-4))))
                choices.append((dev,k,fitted[-1],scale))
            _,k,value,scale = min(choices,key=lambda v:v[0])
            self.assertEqual(SPLITS[best[i]],k)
            np.testing.assert_allclose(values[i],value,atol=1.e-7)
            self.assertAlmostEqual(scales[i],scale,places=7)

    def test_time_origin_translation_and_motion(self):
        t,u,p = examples()
        moving = p.copy()
        moving[:,:,0] += t*45.
        ray = moving-(np.arange(LENGTH)>=SPLITS[:,None])[:,:,None]*[25.,10.,-12.]
        ray /= np.linalg.norm(ray,axis=-1)[:,:,None]
        a,b = estimate(t,ray,moving),estimate(t+2.e6,ray,moving)
        for k,row in a.items():
            np.testing.assert_allclose(row['value'],b[k]['value'],atol=1.e-5)
            np.testing.assert_allclose(row['velocity'],b[k]['velocity'],atol=1.e-5)
            self.assertTrue((row['width']>10.).all())
            self.assertTrue((row['nearest']<20.).all())

    def test_missing_link_and_invalid_geometry(self):
        t,u,p = examples()
        for args in ((t[:,:-1],u,p),(t*2.,u,p),(t,u,-p),(t,u*0.,p),
                     (t,u[:,:,::-1]*np.nan,p),(t,np.roll(u,1,axis=2),np.roll(p,1,axis=2))):
            with self.assertRaises(ValueError):
                estimate(*args)
