"""Identify the first unmet requirement for a scheduled report or four-report window."""
import numpy as np

from .report_projection import CODES, LOCK, match

REASONS = ('empty', 'short', 'ambiguous', 'lost_report', 'no_clock', 'before_lock',
           'no_exposure', 'no_track', 'outside_image', 'usable')
OUTSIDE, USABLE = REASONS.index('outside_image'), REASONS.index('usable')


def before_projection(lock, recorded, chosen, age, kept, slots, parent):
    """Distinguish a missing scheduled image from an absent selected track."""
    if (recorded.shape != (480,) or recorded.dtype.kind != 'b' or chosen.ndim != 1
            or (chosen < LOCK).any() or (chosen >= len(recorded)).any() or not recorded[chosen].all()
            or (lock.track is None) != (lock.status != 'used') or (lock.track is None and len(chosen))):
        raise ValueError('incompatible recording')
    index, code = match(lock, chosen, age, kept)
    selected = np.full(index.shape, -1, int)
    selected[index >= 0] = chosen[index[index >= 0]]
    if not np.array_equal(selected, slots) or not np.array_equal(parent, code):
        raise ValueError('different parent exposure match')
    if lock.track is None:
        return np.full(code.shape, REASONS.index(lock.status), 'u1')
    captured = np.flatnonzero(recorded)
    _, all_codes = match(lock, captured[captured >= LOCK], age, kept)
    if ((code == 0) & (all_codes != 0)).any():
        raise ValueError('selected observation without eligible exposure')
    stages = np.full(code.shape, USABLE, 'u1')
    for key in ('lost_report', 'no_clock', 'before_lock'):
        stages[code == CODES.index(key)] = REASONS.index(key)
    missing = code == CODES.index('no_match')
    stages[missing] = np.where(all_codes[missing] == 0, REASONS.index('no_track'),
                               REASONS.index('no_exposure'))
    return stages


def partition(initial, outside):
    """The second-longest surviving report determines the first failed window stage."""
    if (initial.shape != outside.shape or initial.ndim != 2 or initial.shape[-1] != 12
            or outside.dtype.kind != 'b' or (initial < 0).any() or (initial > USABLE).any()
            or (initial == OUTSIDE).any()):
        raise ValueError('invalid report stages')
    reports = np.where((initial == USABLE) & outside, OUTSIDE, initial).astype('u1')
    windows = reports.reshape(-1, 3, 4)
    cause = np.sort(windows, axis=-1)[..., -2]
    mask = ((windows == USABLE)*np.array([1, 2, 4, 8])).sum(-1).astype('u1')
    return reports, cause, mask


def summarize(reports, windows, mask, warnings, control, control_mask, previous, passages):
    if (windows.ndim != 2 or reports.shape != (len(windows), windows.shape[1]*4)
            or passages.shape != (len(windows),)
            or any(x.shape != windows.shape for x in (mask, warnings, control, control_mask, previous))
            or warnings.dtype.kind != 'b' or previous.dtype.kind != 'b'):
        raise ValueError('incompatible control')
    use, before = windows == USABLE, control == USABLE
    if (warnings & ~use).any() or (previous & ~before).any():
        raise ValueError('warning without support')
    changed = use & before & (mask != control_mask)
    same = use & before & ~changed
    lost, recovered = before & ~use, use & ~before
    if ((lost & (windows != OUTSIDE)) | (recovered & (control != OUTSIDE))).any():
        raise ValueError('non-geometric support change')
    out = dict(reports=reports.size, scheduled=windows.size)
    for name, x in [('report', reports), ('window', windows)]:
        counts = np.bincount(x.ravel(), minlength=len(REASONS))
        out.update({name+'_'+k: int(n) for k, n in zip(REASONS, counts, strict=True)})
    conditions = dict(lost=lost, recovered=recovered, changed_mask=changed, same_mask=same,
                      warnings=warnings, same_warnings=same & warnings,
                      new_warnings=same & warnings & ~previous, continued=same & warnings & previous,
                      changed_warnings=warnings & changed, recovered_warnings=warnings & recovered,
                      lost_control_warnings=lost & previous)
    out.update({k: int(x.sum()) for k, x in conditions.items()})
    out['passages_losing_support'] = len(set(passages[lost.any(1)]))
    out['passages_no_support'] = len(set(passages))-len(set(passages[use.any(1)]))
    out['balanced_coverage'] = float(np.mean([use[passages == p].mean() for p in set(passages)]))
    return out
