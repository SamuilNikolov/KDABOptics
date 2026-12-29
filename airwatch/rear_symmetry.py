"""Score rear-view engine pairs by appearance symmetry and local ring contrast."""
import cv2
import numpy as np

# Number considered and bonuses for row-centered symmetry, local texture and dark cores.
RULES = {'original': (1, 0., 0., 0.), 'mirror': (12, .15, 0., 0.),
         'texture': (12, 0., .15, 0.), 'cores': (12, 0., 0., .15),
         'mixed': (12, .05, .05, .05), 'strong': (12, .10, .10, .10),
         'four': (4, .05, .05, .05)}
X, Y = np.meshgrid(np.arange(-40, 41, dtype='f')/48., np.arange(-24, 17, dtype='f')/48.)
R = (X-.5)**2 + Y**2
CORE = R <= .045**2
SURROUND = (R >= .10**2) & (R <= .15**2)


def symmetry(a, b, valid):
    """Remove the common level per row so a single horizon cannot guarantee a match."""
    def centered(data):
        mean = (data*valid).sum(2, keepdims=True)/np.maximum(valid.sum(2, keepdims=True), 1)
        return (data-mean)*valid
    x, y = centered(a), centered(b)
    return (x*y).sum((1, 2))/np.sqrt(((x*x).sum((1, 2))+1.)*((y*y).sum((1, 2))+1.))


def features(gray, pairs):
    """Canonical coordinates set by both current endpoints, independent of sky or paint."""
    if (gray.ndim != 2 or gray.dtype != np.uint8 or pairs.ndim != 2 or pairs.shape[1] != 4
            or not len(pairs) or not np.isfinite(pairs).all() or (pairs[:, 0] >= pairs[:, 2]).any()):
        raise ValueError('invalid grayscale observations')
    a, b, c, d = pairs.astype('f').T[:, :, None, None]
    u = (a+c)*.5+X*(c-a)-Y*(d-b)
    v = (b+d)*.5+X*(d-b)+Y*(c-a)
    valid = (u >= 0.) & (u < gray.shape[1]-1) & (v >= 0.) & (v < gray.shape[0]-1)
    def sample(img):
        return cv2.remap(img, u.reshape(-1, X.shape[1]), v.reshape(-1, X.shape[1]),
                         cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(u.shape).astype('f')
    light = sample(gray)
    # Keep candidate edges isolated by filtering each canonical patch independently.
    blur = np.stack([cv2.GaussianBlur(r, (9, 9), 2.) for r in light])
    def score(values):
        ok = valid[:, :, :40] & valid[:, :, :40:-1]
        return np.where(ok.mean((1, 2)) >= .75,
                        symmetry(values[:, :, :40], values[:, :, :40:-1], ok), 0.)
    def dark(patch, ok):
        diff = patch[:, SURROUND].mean(1)-patch[:, CORE].mean(1)
        return np.where(ok[:, CORE | SURROUND].all(1), np.maximum(diff, 0.), 0.)
    weak = np.minimum(dark(light, valid), dark(light[:, :, ::-1], valid[:, :, ::-1]))
    return np.column_stack((score(light), score(light-blur), weak/(weak+15.)))


def select(scores, values, method):
    n, *weights = RULES[method]
    if (scores.ndim != 1 or not len(scores) or values.shape != (len(scores), 3)
            or not np.isfinite(scores).all() or not np.isfinite(values).all()):
        raise ValueError('incomplete ranking')
    combined = scores[:n]+values[:n]@np.asarray(weights)
    return int(np.argmax(combined))+1
