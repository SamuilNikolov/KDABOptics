"""Compare correlated estimates without treating a second fit as a second report."""
import numpy as np

from .rolling_evidence import WINDOW
from .transition_clock import MISSING, classify

MODES = ('project', 'path', 'fallback', 'average', 'envelope')


def combine(project, path, mode):
    """Keep a single interval per packet. Missing endpoints occur in pairs."""
    if mode not in MODES or project.shape != path.shape or project.ndim != 3 or project.shape[-1] != 2:
        raise ValueError('expected matched history, opportunity and endpoint')
    for data in (project, path):
        classify(data[..., 0], data[..., 1])
    if mode in ('project', 'path'):
        return project if mode == 'project' else path
    use = np.isfinite(project[..., :1])
    base = np.where(use, project, path)
    if mode == 'fallback':
        return base
    other = np.where(np.isfinite(path[..., :1]), path, project)
    if mode == 'average':
        return (base + other) / 2.
    return np.stack((np.minimum(base[..., 0], other[..., 0]),
                     np.maximum(base[..., 1], other[..., 1])), axis=-1)


def vote(interval, delta):
    """Use only the current packet after a trailing coverage gate."""
    if (interval.ndim != 3 or interval.shape[2] != 2 or interval.shape[1] < WINDOW
            or delta.shape != (interval.shape[1],) or not np.isfinite(delta).all()):
        raise ValueError('invalid timeline')
    labels = classify(interval[..., 0] + delta, interval[..., 1] + delta)
    usable = np.lib.stride_tricks.sliding_window_view(labels != MISSING, WINDOW, axis=1)
    return np.where(usable.sum(-1) >= 3, labels[:, WINDOW-1:], MISSING).astype(np.int8)
