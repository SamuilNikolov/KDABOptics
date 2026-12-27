"""Learn metric residuals conditional on a first response. No arm ID at inference."""
import numpy as np

from .joint_fault_fit import GRID,CENTRE
from .joint_fault_trials import SETS
from .revision_trials import clips

SHIFTS = np.arange(-30.,30.01,2.5)
LEARNED = ('ridge','huber','utility','selective','conservative')


def features(batch):
    """No raw displacement, proposed age, trial label, absolute epoch or clip ID."""
    def field(name):
        return np.array([x[name] for x in batch],float)
    speed = field('speed')
    info = field('information')
    velocity,optical = field('velocity'),field('optical')
    diss = field('disagreement')
    link = field('linked')
    cols = [speed,field('sigma'),field('n'),link,diss,velocity,optical,field('joint'),
            velocity-optical,np.abs(velocity-optical),np.log1p(info),field('consensus')]
    for method in ('motion','camera','flexible','profile'):
        cost = np.array([x['curves'][method] for x in batch],float)
        if cost.shape!=(len(batch),len(GRID)) or not np.isfinite(cost).all():
            raise ValueError('invalid score matrix')
        weight = -.5*cost
        weight[:,CENTRE] += np.log(len(GRID)-1)
        post = np.exp(weight-weight.max(axis=1,keepdims=True))
        post /= post.sum(axis=1,keepdims=True)
        mean = post@GRID
        support = post[:,CENTRE]
        signed = post@np.sign(np.arange(len(GRID))-CENTRE)
        right,left = cost[:,CENTRE+6],cost[:,CENTRE-6]
        slope = np.arcsinh((left-right)*.5)
        curvature = np.arcsinh((right+left)*.5)
        cols.extend((mean,mean*speed,support,signed,post@(GRID**2),slope,
                     curvature,mean*diss,slope*diss,mean*velocity,mean*optical))
    a = np.column_stack(cols)
    if not np.isfinite(a).all():
        raise ValueError('invalid evidence')
    return a


def standard(x,centre,scale):
    return np.column_stack((np.ones(len(x)),np.clip((x-centre)/scale,-6.,6.)))


def fit(rows,j):
    """Fit one horizon at a time. Include both signs and every verified response
    after the injected step, regardless of initial sign or control response.
    """
    role,start,n = SETS['fit']
    batch,target = [],[]
    for r in rows:
        if r['name'] not in clips(role) or not start<=r['seed']<start+n:
            raise ValueError('fit partition only')
        for key in ('1','-1'):
            event = r['arms'][key]
            if event and event['verified'] and not event['early']:
                x = event['results'][j]
                batch.append(x)
                target.append(int(key)*r['size']-x['estimates']['raw'])
    a = features(batch)
    centre,scale = a.mean(axis=0),a.std(axis=0).clip(.01)
    x,y = standard(a,centre,scale),np.asarray(target)
    if not np.isfinite(y).all():
        raise ValueError('invalid training target')
    penalty = np.eye(x.shape[1])*len(x)*.025
    penalty[0,0] = 0.
    def solve(out,w):
        xt = x.T*w
        return np.linalg.solve(xt@x+penalty,xt@out)
    ridge = solve(y,1.)
    huber = ridge
    for _ in range(16):
        huber = solve(y,6./np.maximum(6.,np.abs(x@huber-y)))
    # Smooth the 5 m hit indicator over 1 m. Learn improvement over zero.
    payoff = 1./(1.+np.exp(np.clip(abs(y[:,None]-SHIFTS)-5.,-50.,50.)))
    utility = solve(payoff-payoff[:,[len(SHIFTS)//2]],1.)
    return centre,scale,np.column_stack((ridge,huber,utility))


def correct(batch,spec):
    centre,scale,coef = spec
    scores = standard(features(batch),centre,scale)@coef
    if not np.isfinite(scores).all():
        raise ValueError('invalid prediction')
    gain = scores[:,2:]
    choice = SHIFTS[gain.argmax(axis=1)]
    return np.column_stack((scores[:,:2].clip(-30.,30.),
                            *(np.where(gain.max(axis=1)>t,choice,0.) for t in (0.,.05,.15))))


def apply(rows,specs):
    """Reduce Python overhead by batching independent rows. Never pool histories."""
    for j,spec in enumerate(specs):
        batch = [a['results'][j] for r in rows for a in r['arms'].values() if a]
        if batch:
            for x,delta in zip(batch,correct(batch,spec),strict=True):
                x['learned'] = dict(zip(LEARNED,(x['estimates']['raw']+delta).tolist(),strict=True))
    return rows
