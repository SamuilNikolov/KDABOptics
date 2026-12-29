"""Pairwise logistic ranking across recordings, with one unit of weight per training frame."""
import numpy as np

# Inputs are template score, mirrored light and texture, weaker core contrast and log spacing.
METHODS = dict(appearance=(0, 1, 2, 3), contrast=(0, 3), spacing=(0, 1, 2, 3, 4))
PENALTY = .10


def standardize(values):
    """Per-exposure normalization never looks ahead to another frame or recording."""
    if (values.ndim != 2 or values.shape[1] != 5 or len(values) < 2
            or not np.isfinite(values).all()):
        raise ValueError('need multiple finite options')
    return (values-values.mean(0))/np.maximum(values.std(0), 1.e-6)


def learn(records, train, test, name):
    """Training samples contain only the other recording and explicitly reviewed errors."""
    if train == test:
        raise ValueError('no same-recording labels')
    columns = METHODS[name]
    blocks, ids, seen = [], [], set()
    for source, frame, x, correct in records:
        if source != train or frame in seen or correct.shape != (len(x),) or correct.dtype.kind != 'b':
            raise ValueError('wrong fold, repeated frame or labels')
        seen.add(frame)
        if not correct.any() or correct.all():
            continue
        z = standardize(x)[:, columns]
        blocks.append((z[correct, None]-z[None, ~correct]).reshape(-1, len(columns)))
        ids.append(frame)
    if not blocks:
        raise ValueError('no informative training contrasts')
    rows = np.concatenate(blocks)
    weights = np.concatenate([np.full(len(b), 1./(len(blocks)*len(b))) for b in blocks])
    coef = np.zeros(len(columns))
    for _ in range(25):
        loss = 1./(1.+np.exp(np.clip(rows@coef, -50., 50.)))
        grad = PENALTY*coef-rows.T@(weights*loss)
        h = PENALTY*np.eye(len(columns))+rows.T@((weights*loss*(1.-loss))[:, None]*rows)
        update = np.linalg.solve(h, grad)
        coef -= update
        if np.linalg.norm(update) < 1.e-10:
            break
    if np.linalg.norm(update) >= 1.e-8:
        raise ValueError('optimizer did not converge')
    result = np.zeros(5)
    result[list(columns)] = coef
    return result, ids


def choose(options, weights):
    if weights.shape != (5,) or not np.isfinite(weights).all():
        raise ValueError('invalid fit')
    return int(np.argmax(standardize(options)@weights))+1
