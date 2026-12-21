"""Experimental image-only thresholding for noisy stationary sensors.

Preserve the original clean path. On busy masks, choose the smallest smoothed
difference threshold with a bounded number of connected candidate regions.
Do not use the simulation's noise level, labels, pose or reported positions.
"""
import cv2
from detect import Motion
from guarded_motion import GuardedMotion

class SparseMotion(Motion):
    def __init__(self):
        super().__init__(threshold=2,min_area=1,adaptive=True)
        self.kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7))

    def denoise(self,gray,old,delta,binary,edge):
        limit=max(128,int(.0015*edge*edge))
        trigger=max(64,int(.0008*edge*edge))
        for i in range(6):
            u,v=i%3*edge,i//3*edge
            tile=(slice(v,v+edge),slice(u,u+edge))
            pixels=cv2.countNonZero(binary[tile])
            # Only sparse masks are safe without smoothing. Single-pixel noise
            # counts as an entire contour in the downstream assignment budget.
            if pixels<=64:continue
            if pixels<=trigger:
                merged=cv2.dilate(binary[tile],self.kernel)
                if len(cv2.findContours(merged,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0])<=64:continue
            now,near,far=[cv2.blur(g[tile],(3,3)) for g in (gray,old[-2],old[0])]
            response=cv2.min(cv2.absdiff(now,near),cv2.absdiff(now,far))
            delta[tile]=response
            for k in (2,3,4,5,6,7,8,10,12,15,18,22,26,32,40):
                mask=cv2.threshold(response,k,255,cv2.THRESH_BINARY)[1]
                count=cv2.countNonZero(mask)
                if count>limit:continue
                if count>64:
                    merged=cv2.dilate(mask,self.kernel)
                    if len(cv2.findContours(merged,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0])>64:continue
                self.filtered.append((i,k))
                binary[tile]=mask
                break
            else:
                self.overload.append(i)
                binary[tile]=0

class AdaptiveGuard(GuardedMotion):
    def __init__(self,model,lenses,compact=False):
        super().__init__(model,lenses,compact)
        self.propose.detector.original=SparseMotion()
