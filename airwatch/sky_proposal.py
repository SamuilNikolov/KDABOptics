"""Experimental single-frame grayscale proposals on smooth sky. No type or identity."""
import cv2
import numpy as np


def propose(image,strict=False):
    h,w = image.shape[:2]
    scale = min(1.,960/w)
    gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    if scale<1:
        gray = cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(gray,(3,3),.65)
    edges = cv2.Canny(gray,18,46,L2gradient=True)
    H,W = gray.shape
    mask = cv2.dilate(edges,np.ones((5,9),np.uint8))
    _,_,stats,_ = cv2.connectedComponentsWithStats(mask,connectivity=8)
    sums = cv2.integral(edges)
    def total(x,y,r,b):
        return (int(sums[b,r])+int(sums[y,x])-int(sums[b,x])-int(sums[y,r]))/255
    boxes = []
    for left,top,width,height,area in stats[1:].tolist():
        if left==0 or top==0 or left+width>=W or top+height>=H:
            continue
        x,y,a,b = left+4,top+2,width-8,height-4
        if a<16 or b<5 or not 1.6<=a/b<=7.5 or area<.07*width*height:
            continue
        r,s = x+a,y+b
        margin = max(10,round(.22*a))
        l,t,u,v = max(0,x-margin),max(0,y-margin),min(W,r+margin),min(H,s+margin)
        interior = total(x,y,r,s)
        if interior<a or (total(l,t,u,v)-interior)>.005*((u-l)*(v-t)-a*b):
            continue
        if strict:
            # Reject signage and runway features embedded in a textured strip.
            # Test the whole band, excluding the candidate itself.
            extent = max(12,b//2)
            top,bottom = max(0,y-extent),min(H,s+extent)
            clutter = total(0,top,W,bottom)-interior
            if clutter>.002*(W*(bottom-top)-a*b):
                continue
        # Prefer broad structures with clear extremities over thin skyline fragments.
        if min(total(x,y,x+a//4,s),total(r-a//4,y,r,s))<.1*a:
            continue
        boxes.append((a*b,dict(center_px=((x+a/2)/scale,(y+b/2)/scale),
                               width_px=a/scale,height_px=b/scale,model=None,track=-1)))
    return [row for _,row in sorted(boxes,key=lambda item:-item[0])[:3]]


class Sky:
    name = 'Grayscale sky proposals'
    epochs = 0

    def __init__(self,profile):
        if profile not in ('sky','clear'):
            raise ValueError('invalid proposal mode')
        self.strict = profile=='clear'
        if self.strict:
            self.name = 'Grayscale with clutter rejection'

    def step(self,meta,image):
        return propose(image,self.strict)
