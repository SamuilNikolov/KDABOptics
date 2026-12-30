"""Attainable warning counts with one timing offset per specified group."""
import numpy as np

from .projection_peak_interval import FIELDS, percent


SCOPES = ('panel', 'passage', 'recording', 'replay')


def group_curves(eligible, warning, passages):
    """Count eligible and warned by scope. Empty groups stay in the private arrays."""
    if (eligible.ndim != 2 or warning.ndim != 3 or eligible.shape != warning.shape[:2]
            or not warning.size or eligible.dtype.kind != 'b' or warning.dtype.kind != 'b'
            or passages.shape != (len(eligible),) or passages.dtype.kind not in 'iu'
            or (warning & ~eligible[..., None]).any()):
        raise ValueError('inconsistent grouped histories')
    n, m = eligible.shape
    # Group order is panel, sorted passage, recording order, then recording-major replay.
    rows = np.concatenate((eligible[..., None], warning), axis=-1).astype(np.int32)
    cameras = rows.sum(axis=1, dtype=np.int32)
    unique, index = np.unique(passages, return_inverse=True)
    by_passage = np.zeros((len(unique), cameras.shape[1]), dtype=np.int32)
    np.add.at(by_passage, index, cameras)
    return dict(panel=cameras.sum(axis=0, keepdims=True), passage=by_passage,
                recording=cameras, replay=rows.reshape(n*m, -1))


def extrema(curves, zero, control):
    """Each group's contribution is separable because eligibility never varies with offset."""
    if (curves.ndim != 2 or not curves.size or not 0 <= zero < curves.shape[1]-1
            or curves.dtype.kind not in 'iu' or (curves < 0).any()
            or np.any(curves[:, 1:] > curves[:, :1])):
        raise ValueError('invalid warning counts')
    n = int(curves[:, 0].sum())
    x = curves[:, 1:]
    low = int(x.min(1).sum())
    high = int(x.max(1).sum())
    nominal = int(x[:, zero].sum())
    criterion = None
    if n and control:
        criterion = 'all' if 20*high <= n else 'none' if 20*low > n else 'some'
    return dict(groups=len(x), contributing=int(np.count_nonzero(curves[:, 0])),
                varying=int(np.count_nonzero(np.ptp(x, axis=1))), eligible=n,
                low=low, nominal=nominal, high=high, low_pct=percent(low, n),
                nominal_pct=percent(nominal, n), high_pct=percent(high, n), meets_limit=criterion)


def compare(code, flags, passages, zero, control):
    """Code is recording by history by offset by window. Flags use the same history order."""
    if (code.ndim != 4 or code.shape[-1] != 3 or flags.shape != (*code.shape[:2], len(FIELDS))
            or code.dtype != np.uint8 or flags.dtype != np.uint8 or flags.max(initial=0) > 1
            or code.max(initial=0) > 2):
        raise ValueError('bad comparison inputs')
    def column(name):
        return flags[..., FIELDS.index(name)].astype(bool)
    eligible = column('eligible_all')
    valid = (code > 0).all(axis=(2, 3))
    if (eligible & ~valid).any() or (control and np.any(eligible != valid)):
        raise ValueError('invalid retained sample')
    warning = eligible[..., None] & (code == 2).any(-1)
    curves = group_curves(eligible, warning, passages)
    result = {key: extrema(value, zero, control) for key, value in curves.items()}
    for name, actual in (('persistent', warning.all(-1)), ('never', eligible & ~warning.any(-1)),
                         ('variable', np.ptp(warning.astype('i1'), axis=-1) != 0),
                         ('nominal_on_eligible', warning[..., zero])):
        if np.any(column(name) != actual):
            raise ValueError('interval summary mismatch')
    low = high = result['panel']['nominal']
    for scope in SCOPES:
        row = result[scope]
        if not (row['low'] <= low <= high <= row['high'] and row['nominal'] == result['panel']['nominal']
                and row['eligible'] == int(eligible.sum())):
            raise ValueError('non-nested bounds')
        low, high = row['low'], row['high']
    return result, curves
