"""One candidate per sampled frame for clips with a single primary subject."""
import cv2

from .pan_motion import PanMotion
from .sky_proposal import components,from_edges


def select(width,clear,treeline,moving):
    # A large intact outline is more informative than a small moving
    # fragment of a structure. Fall back to strongest motion on clutter.
    large = [r for r in clear if r['width_px']>=.045*width]
    large.extend(r for r in treeline if r['width_px']>=.12*width)
    if large:
        return [max(large,key=lambda r:r['width_px']*r['height_px'])]
    return moving[:1]


class Primary:
    name = 'Large sky outline or strongest pan residual'

    def __init__(self):
        self.pan = PanMotion()

    @property
    def epochs(self):
        return self.pan.epochs

    def step(self,meta,image):
        gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        # Always advance, even when static evidence wins this frame.
        moving = self.pan.gray_step(meta,gray)
        edges = components(gray)
        clear = from_edges(*edges,strict=True)
        treeline = from_edges(*edges,treeline=True)
        return select(gray.shape[1],clear,treeline,moving)
