"""Independent float-precision and footprint checks of the experimental aircraft layer."""
import numpy as np
from night_report import export
def test():
    rng=np.random.default_rng(51024)
    rows=[]
    for cube in (768,1024,1280,1536):
        n=14000
        direction=rng.normal(size=(n,3))
        direction/=np.linalg.norm(direction,axis=1)[:,None]
        # Challenge the rejection boundary with all six face orientations.
        dmin=.2402+1.225*.1201*cube/.48
        point=direction*rng.uniform(dmin,dmin+120,size=n)[:,None]*100
        delta=rng.normal(size=(n,3))
        delta*=12.01/np.linalg.norm(delta,axis=1)[:,None]
        major=np.argmax(np.abs(direction),axis=1)
        axis=np.eye(3)[major]*np.sign(direction)
        def chart(p):
            return p/np.sum(p*axis,axis=1)[:,None]
        depth=np.abs(point).max(1)
        tap=chart(point)
        expected=chart(point-delta)
        reconstructed=tap.astype('f')*depth[:,None].astype('f')-delta.astype('f')
        result=reconstructed/(reconstructed*axis.astype('f')).sum(1)[:,None]
        err=np.abs(expected-result).max(1)*cube*.5
        shift=np.abs(expected-tap).max(1)*cube*.5
        assert shift.max()<.48 and err.max()<.0003
        # Probe the gather extent for all subpixel phases including rounding ties.
        phase=rng.uniform(-.5,.5,size=n)
        weight=np.maximum(0,1-np.abs(phase[:,None]+np.arange(-1,2)[None,:]-shift[:,None]))
        assert np.max(abs(weight.sum(1)-1))<1e-9
        # This checks point arithmetic only. Surface visibility needs separate UE tests.
        rows.append(dict(cube=cube,n=n,nearest_accepted_m=round(dmin,3),
                         max_abs_shift_texels=round(float(shift.max()),6),max_error_texels=round(float(err.max()),7)))
    export('projection_precision.csv',rows)
    return rows
if __name__=='__main__':print(test())
