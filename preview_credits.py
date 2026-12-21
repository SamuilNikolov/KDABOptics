"""Fast live preview credit composition. The camera pixels remain at native resolution."""
import cv2,numpy as np
from runway_views import credited

class Footer:
    def __init__(self):
        self.key=None
        self.strip=None
    def apply(self,pixels,meta):
        width=pixels.shape[1]
        key=(width,'google_progress' in meta,meta.get('map_credits',''))
        if key!=self.key:
            # Rendering one blank row through the original compositor preserves
            # its wrapping, type, all provider attributions and the exact colours.
            blank=np.zeros((1,width,3),np.uint8)
            self.strip=credited(blank,meta)[1:].copy()
            self.key=key
        return cv2.vconcat([pixels,self.strip])

def verify():
    cv2.setNumThreads(1)
    rng=np.random.default_rng(612)
    footer=Footer()
    count=0
    for width in [512,768,1024,1280,1536,2304,3072]:
        h=width//3
        atlas=rng.integers(0,256,(h,width+12,3),dtype=np.uint8)
        pixels=atlas[:,3:width+3]
        for google,info in [(True,'Aerial provider <img alt="Atlas">'),(True,'Aerial provider <img alt="Atlas">'),
                            (True,'Aerial provider <b>Survey</b>'),(False,'Aerial provider <b>Survey</b>')]:
            meta=dict(map_credits=info)
            if google:meta['google_progress']=100
            expected=credited(pixels,meta)
            got=footer.apply(pixels,meta)
            assert np.array_equal(expected,got)
            count+=1
    print(count,'full-frame and footer comparisons identical')
if __name__=='__main__':verify()
