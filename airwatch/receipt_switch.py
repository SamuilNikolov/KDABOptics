"""Detect a change in receiver cadence independently of the position residual."""
import numpy as np

PERIOD = .5
FIELDS = ('split','contrast','tight','gaps','unusual','narrow','joint','phase')


def cadence(receipts):
    """Compare constant phase against a phase step in a nominal 2 Hz stream.

    Only the capture times of receipts already delivered are needed. An
    integer-period phase change can be indistinguishable from packet loss.
    """
    t = np.asarray(receipts,float)
    if t.ndim!=1 or not np.isfinite(t).all() or len(t)>128 or np.any(np.diff(t)<=0.):
        raise ValueError('expected distinct ordered finite receipts')
    t = t[-32:]
    if len(t)<8:
        return dict.fromkeys(FIELDS,0.)
    # De-mean before wrapping so a common clock origin is immaterial.
    phase = 2.*np.pi*(t-t[0])/PERIOD
    c = np.cumsum(np.exp(1j*phase))
    cuts = np.arange(4,len(t)-3)
    a,b = c[cuts-1],c[-1]-c[cuts-1]
    left,right = abs(a)/cuts,abs(b)/(len(t)-cuts)
    split = abs(a)+abs(b)-abs(c[-1])
    tight = np.minimum(left,right)
    contrast = abs(a/cuts-b/(len(t)-cuts))
    dt = np.diff(t)
    diff = dt-np.maximum(1.,np.rint(dt/PERIOD))*PERIOD
    delta = abs(diff[cuts-1])
    # A broad high-jitter stream should not be mistaken for two stable
    # clocks based solely on one abnormal interval.
    unusual = delta/np.maximum(.035,1.4826*np.median(abs(diff)))
    joint = np.maximum(split,0.)*tight**3
    phase_change = np.angle(b*a.conj())*(PERIOD/(2.*np.pi))
    return dict(split=float(split.max()),contrast=float(contrast.max()),tight=float(tight.max()),
                gaps=float(delta.max()),unusual=float(unusual.max()),narrow=float(dt.min()),
                joint=float(joint.max()),phase=float(phase_change[joint.argmax()]))


def delivered(history,now):
    """Each tuple is (local delivery time, receiver capture time)."""
    if not np.isfinite(now):
        raise ValueError('bad delivery time')
    recent = sorted(set(t for release,t in history if release<=now and now-18.<=t<=now))
    return cadence(recent)
