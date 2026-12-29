"""Lighting-specific correction only when camera-A color supports a single preset."""
import numpy as np

from .sky_choice import SKIES, choose

# Distinct stress family on summary colors. Positive balance raises red and lowers blue.
TEST = {'dim_warm': (.86, .08, 1.), 'dim_cool': (.86, -.08, 1.),
        'bright_warm': (1.12, .08, 1.), 'bright_cool': (1.12, -.08, 1.),
        'green': (1., 0., 1.06), 'magenta': (1., 0., .94),
        'green_warm': (.91, .07, 1.06), 'magenta_cool': (.91, -.07, .94)}
LIMITS = (.20, .11)
FLOOR = .01
METHODS = ('pooled', 'nearest', 'chroma', 'agreement', 'unique', 'both', 'mixture')


def stress(color, name):
    gain, balance, green = TEST[name]
    return np.clip(color*gain*np.array([np.exp(balance), green, np.exp(-balance)]), 0., 1.)


def residual(color, ref):
    """Log RGB distance to a template allowing bounded brightness and color balance."""
    if (np.any(color <= 0.) or np.any(ref <= 0.) or not np.isfinite(color).all()
            or not np.isfinite(ref).all() or color.shape[-1] != 3 or ref.shape[-1] != 3):
        raise ValueError('invalid RGB values')
    delta = np.log(color)-np.log(ref)
    common, red = LIMITS
    intensity = np.clip(delta.mean(-1), -common, common)
    temperature = np.clip((delta[..., 0]-delta[..., 2])*.5, -red, red)
    error = delta-intensity[..., None]-temperature[..., None]*np.array([1., 0., -1.])
    return np.linalg.norm(error, axis=-1)


def radius(bank):
    """Cover the worst held-out training seed within each class."""
    if bank.shape != (len(SKIES), 4, 3):
        raise ValueError('wrong template count')
    other = (bank.sum(1, keepdims=True)-bank)/3.
    return np.maximum(FLOOR, residual(bank, other).max(1))


def decide(color, bank, radii):
    if color.shape != (3,) or radii.shape != (len(SKIES),) or not np.isfinite(radii).all() or (radii < 0.).any():
        raise ValueError('missing color or boundary')
    base = choose(color, bank)
    raw, chroma = (SKIES[base[k].argmax()] for k in ('nearest', 'chroma'))
    d = residual(color, bank.mean(1))
    eligible = np.flatnonzero(d <= radii)
    certain = SKIES[eligible[0]] if len(eligible) == 1 else 'pooled'
    agree = raw if raw == chroma else 'pooled'
    actions = dict(pooled='pooled', nearest=raw, chroma=chroma, agreement=agree,
                   unique=certain, both=agree if agree == certain else 'pooled', mixture='mixture')
    return actions, d, base['mixture']
