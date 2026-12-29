"""Synthetic 1 Hz report sequences and straight controls for the turn-delay diagnostic."""
import numpy as np

from .lag_motion import RECEIPTS,SIGMA_M,SIGMA_V
from .turn_fit import fit
from .turn_study import N,SLOTS,T,exposures

SEED=489331
DRAWS=16
OFFSETS=(-5,0,5,10)
SHIFTS={'control':0,'fixed_forward':25,'fixed_back':-25,
        'along_forward':25,'along_back':-25,'tied_forward':25,'tied_back':-25}
FITS=('curve4','line2')
VIEW='tele_uhd'
CASES=(('turn','pixel'),('turn','age20'),('straight','pixel'))


def randomize(index):
    rng=np.random.default_rng(SEED+index)
    shape=(DRAWS,len(RECEIPTS))
    jitter=rng.uniform(-.05,.05,shape)
    kept=rng.random(shape)>=.15
    error=rng.normal(size=(*shape,2,2))*np.array([SIGMA_M,SIGMA_V])[:,None]
    rho=.9**5
    for j in range(1,len(RECEIPTS)):
        error[:,j,0]=rho*error[:,j-1,0]+np.sqrt(1.-rho*rho)*error[:,j,0]
    return jitter,kept,error


def straight(truth,cameras,seed):
    """Constant 3D velocity through the original turn midpoint, same optical noise."""
    origin,v=truth[len(truth)//2].astype(float)
    pos=origin+T[:,None]*v
    line=np.stack((pos[SLOTS],np.broadcast_to(v,pos[SLOTS].shape)),1)
    rng=np.random.default_rng(seed)
    errors=rng.normal(size=(2,N,len(T),2))
    loss=rng.random((N,len(T)))
    points,reasons=exposures(np.asarray(cameras['eyes']),cameras['poses'],VIEW,'pixel',
                             {0.:pos},errors,loss)
    return line,points,reasons,{k:fit(points,SLOTS,k) for k in FITS}


def reports(truth,offset,kind,jitter,error):
    """Fixed shift, shift following heading, or heading shift with matching velocity."""
    if (truth.shape!=(161,2,3) or offset not in OFFSETS or kind not in SHIFTS
            or jitter.shape!=(DRAWS,len(RECEIPTS)) or error.shape!=(*jitter.shape,2,2)
            or not np.isfinite(truth).all() or np.any(np.abs(jitter)>.05)):
        raise ValueError('invalid radio simulation')
    data=truth[:,:,:2].astype(float)
    tangent=data[:,1]/np.linalg.norm(data[:,1],axis=1,keepdims=True)
    shift=np.zeros_like(data)
    if kind.startswith('fixed'):
        shift[:,0]=SHIFTS[kind]*tangent[len(data)//2]
    else:
        shift[:,0]=SHIFTS[kind]*tangent
    if kind.startswith('tied'):
        shift[:,1]=np.gradient(shift[:,0],.1,axis=0)
    tick=RECEIPTS-offset+10.*jitter
    j=np.floor(tick).astype(int)
    def interp(track):
        return track[j]+(tick-j)[...,None,None]*(track[j+1]-track[j])
    perturbed=interp(shift)
    return interp(data)+perturbed+error,perturbed
