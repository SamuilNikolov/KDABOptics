"""In-memory checks for six separated optical centers."""
import numpy as np
from parallax import chord,_one_way
from optics import axes,lens_from_record
from scipy.optimize import minimize_scalar
from check_stream import test_frame
from corroborate import pairs
import fisheye_layout as layout
import unittest,math

def unit(v):return v/np.linalg.norm(v,axis=-1,keepdims=True)
class TestMount(unittest.TestCase):
    def test_geometric_minimum(self):
        gen=np.random.default_rng(3187)
        for _ in range(10):
            a=unit(gen.normal(size=(6,3)))
            b=np.vstack([unit(a+.001*gen.normal(size=(6,3))),-a,unit(gen.normal(size=(4,3)))])
            delta=gen.normal(size=3)
            delta*=.24/np.linalg.norm(delta)
            actual=_one_way(a,b,delta,75)
            for i,u in enumerate(a):
                for j,v in enumerate(b):
                    def cost(q):return np.linalg.norm(unit(u+delta*q)-v)
                    check=minimize_scalar(cost,method='bounded',bounds=(0,1/75),options={'xatol':1.e-13})
                    self.assertAlmostEqual(actual[i,j],min(cost(0),cost(1/75),check.fun),places=10)
            np.testing.assert_allclose(chord(a,b,delta),chord(b,a,-delta).T)
    def test_gate(self):
        u=np.array([[1.,0,0]])
        delta=np.array([0.,.24,0])
        self.assertLess(chord(u,unit(u*120+delta),delta).item(),1.e-12)
        self.assertGreater(chord(u,unit(u*10+delta),delta).item(),.02)
        self.assertGreater(chord(u,unit(u*120-delta),delta).item(),.00199)
        self.assertGreater(chord(u,unit(u*120+[0,0,.24]),delta).item(),.00199)
        self.assertEqual(chord(u,u,np.array([.13,0,0])).item(),0.)
        with self.assertRaises(ValueError):chord(u,u,delta*3)
    def test_mount(self):
        for radius in [0,.055,.12,.25]:
            for phase in [-180,-13,0,60,179]:
                cams=list(layout.commands(pitch=25,yaw=phase,radius=radius))
                self.assertEqual([q[1] for q in cams],[f'cam{k}' for k in range(6)])
                def p(q):return [q['forward'],q['right'],q['up']]
                offsets=np.array([p(q[2]) for q in cams])
                expected=np.array([axes(90+phase+j*60)[0]*[1,-1,1] for j in range(6)])*radius
                np.testing.assert_allclose(offsets,expected,atol=1.e-12)
                np.testing.assert_allclose(offsets.sum(0),0,atol=1.e-12)
                self.assertTrue(all(q[2]['pitch']==25 for q in cams))
        self.assertEqual(list(layout.commands()),[])
        for r in [-.01,.26,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):list(layout.commands(radius=r))
    def test_association(self):
        cams=[lens_from_record(test_frame().meta,i) for i in range(6)]
        for k,c in enumerate(cams):
            c.f=1500
            c.rgrid=c.f*c.tgrid
            c.R=axes(90.)
            c.eye=np.array([0.,.24*k,0.])
        def sample(k,x=100):
            uv,ok=cams[k].project([x,0,0])
            assert ok
            return dict(camera=k,hits=2,center=uv,bbox=[127,127,130,130])
        self.assertEqual(pairs([sample(0),sample(1)],cams),[set(),set()])
        self.assertEqual(pairs([sample(0),sample(1)],cams,compact=True),[{1},{0}])
        for obs in ([sample(0),sample(1,20)],[sample(0),sample(3)]):
            self.assertEqual(pairs(obs,cams,compact=True),[set(),set()])
        self.assertEqual(pairs([sample(0),sample(1),sample(1,43)],cams,compact=True),[{1},{0},set()])
if __name__=='__main__':unittest.main()
