"""Directional lower limits on a detected along-track shift at either horizon."""
import numpy as np

from .forward_report import OBSERVABLE
from .speed_gate import estimates,load

RULES = ('sigma','constant','clock','age','adaptive')


def components(evidence,gate):
    """Return the estimate, fixed budget and residual scale in physical units."""
    if set(evidence)!=set(OBSERVABLE):
        raise ValueError('provide only observable report and image evidence')
    d = evidence['raw']
    sigma = np.maximum(.5,evidence['sigma'])
    speed = np.maximum(8.,evidence['speed'])
    if not all(np.isfinite(x).all() for x in evidence.values()):
        raise ValueError('nonfinite observations')
    corrected = estimates(evidence,gate)['cautious']
    # A correction cannot reverse the direction of a raw indication.
    corrected = np.where(corrected*d>0.,corrected,0.)
    return dict(sigma=(d,0.,sigma),constant=(d,0.,np.ones_like(d)),clock=(d,0.,speed),
                age=(d,.75*speed,sigma),adaptive=(corrected,.75*speed,sigma))


def excess(d,budget,scale,truth,active):
    # A positive limit in the wrong direction is always too large.
    support = np.maximum(0.,np.sign(d)*truth)
    return np.where(active,(abs(d)-budget-support)/scale,-np.inf)


def lower(d,budget,scale,cut):
    if not np.isfinite(cut) or cut<0.:
        raise ValueError('invalid allowance')
    return np.sign(d)*np.maximum(0.,abs(d)-budget-cut*scale)


def limits(evidence,config,gate=None):
    values = components(evidence,load() if gate is None else gate)
    return {m:lower(*values[m],config[m]) for m in RULES}
