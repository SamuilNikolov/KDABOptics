"""Additional target-specific age after external common clock calibration."""
import numpy as np

from .lag_motion import RECEIPTS,TICKS,TRAIN
from .lag_simulation import DRAWS

SEED=493308
METHODS=('common','fallback','tag_only','known_extra')
SHIFTS={'control':0,'tied_forward':25,'tied_back':-25}
STATUS=('used','parent_missing','no_calibration','no_tag','out_of_grid')


def schedules(group):
    rng=np.random.default_rng(SEED+group)
    shape=(DRAWS,len(RECEIPTS)-TRAIN)
    tag=rng.random(shape)>=.4
    error=rng.uniform(-.05,.05,shape)
    late=np.zeros(shape,bool)
    for i in range(shape[1]):
        late[:,i]=rng.random(DRAWS)<(np.where(late[:,i-1],.75,.3) if i else .3)
    cases={k:np.full(shape,t) for k,t in [('same',0.),('early100',-.1),('late100',.1),
                                               ('late250',.25),('late500',.5)]}
    cases['pulse']=np.broadcast_to([.5,0.,0.,0.],shape)
    cases['ramp']=np.broadcast_to([.125,.25,.375,.5],shape)
    cases['bursty']=.5*late
    return {k:(v,np.where(tag,v+error,np.nan)) for k,v in cases.items()}


def simulate(truth,extra,jitter,error,shift):
    """Sample the simulated path at the new epoch. Shift follows changing course."""
    grid=RECEIPTS[TRAIN:]-5.+10.*(jitter-extra)
    if (truth.shape!=(161,2,3) or not np.isfinite(grid).all() or
            np.any((grid<0)|(grid>=160)) or grid.shape!=(DRAWS,4)
            or error.shape!=(DRAWS,4,2) or shift not in SHIFTS):
        raise ValueError('invalid radio positions')
    i=np.floor(grid).astype(int)
    f=(grid-i)[...,None]
    def sample(track):
        return track[i]+f*(track[i+1]-track[i])
    v=truth[:,1,:2].astype(float)
    change=sample(SHIFTS[shift]*v/np.linalg.norm(v,axis=1,keepdims=True))
    return sample(truth[:,0,:2].astype(float))+change+error,change


def measure(x,radio,present,common,adjust):
    """Only supply the correction readings allowed in the current arm."""
    n=len(x)
    if (x.shape!=(n,161,2) or radio.shape!=(n,4,2) or common.shape!=(n,)
            or present.shape!=(n,4) or present.dtype.kind!='b' or adjust.shape!=present.shape
            or np.isinf(common).any() or np.isinf(adjust).any()):
        raise ValueError('invalid timing panel')
    lag=common[:,None]+adjust*10.
    status=np.select([~present,~np.isfinite(common[:,None]),~np.isfinite(adjust),
                      (lag<TICKS[0])|(lag>TICKS[-1])],[1,2,3,4],default=0).astype('u1')
    valid=status==0
    when=RECEIPTS[TRAIN:]-np.where(valid,lag,0.)
    lo=np.floor(when).astype(int)
    hi=np.ceil(when).astype(int)
    w=(when-lo)[...,None]
    rows=np.arange(n)[:,None]
    prediction=x[rows,lo]*(1-w)+x[rows,hi]*w
    residual=radio-prediction
    residual[~valid]=np.nan
    if not np.isfinite(residual[valid]).all():
        raise ValueError('lost parent support')
    return residual,status
