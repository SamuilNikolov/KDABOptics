"""Camera-only rolling readout. The recorded world is frozen at the frame midpoint."""
import numpy as np
import cv2

from .fixed_views import matrix,homography
from .mount_motion import SENSOR,BORDER


def orientation(t):
    """Local rotation of mount_motion.movement, continued before the first midpoint."""
    a = np.asarray(t,float)*2*np.pi
    yaw = np.radians(.032*np.sin(1.7*a)+.013*np.sin(4.1*a))
    pitch = np.radians(.022*np.sin(2.3*a)+.008*np.sin(5.3*a))
    c,s = np.cos(yaw),np.sin(yaw)
    b,d = np.cos(pitch),np.sin(pitch)
    return np.stack([b*c,b*s,d,-s,c,np.zeros_like(a),-d*c,-d*s,b],axis=-1).reshape(a.shape+(3,3))


def offsets(y,ms):
    if not np.isfinite(ms) or not 0<=ms<=1000/30:
        raise ValueError('expected a top-to-bottom scan of up to one frame')
    return ms*.001*(np.asarray(y)/(SENSOR[1]-1)-.5)


class Scan:
    """Exact pinhole inverse mapping at every row, with one interpolation into the source."""
    def __init__(self,source,lens,ms):
        homography(source,lens)
        self.left = matrix(source)@np.linalg.inv(lens.R)
        k = matrix(lens)@np.linalg.inv(lens.R)
        k[:2,0] += BORDER
        self.right = np.linalg.inv(k)
        self.rows = np.arange(SENSOR[1])
        self.cols = np.arange(SENSOR[0],dtype=np.float32)
        self.dt = offsets(self.rows,ms)
        self.size = source.w,source.h

    def mapping(self,elapsed):
        if not np.isfinite(elapsed) or elapsed<0:
            raise ValueError('invalid frame midpoint')
        rot = orientation(elapsed+self.dt)
        h = self.left@rot.transpose(0,2,1)@self.right
        slope = h[:,:,0].astype('f')
        bias = (h[:,:,1]*self.rows[:,None]+h[:,:,2]).astype('f')
        def line(i):
            return slope[:,i,None]*self.cols+bias[:,i,None]
        z = line(2)
        if not np.all(z>0):
            raise ValueError('invalid ray depth')
        x,y = line(0)/z,line(1)/z
        # A positive projective denominator makes each component monotonic along a row.
        for axis,length in zip((x,y),self.size,strict=True):
            ends = axis[:,[0,-1]]
            if not np.all((ends>=0)&(ends<=length-1)):
                raise ValueError('sensor row outside recorded pixels')
        return x,y

    def expose(self,image,elapsed):
        if image.shape!=(self.size[1],self.size[0],3) or image.dtype!=np.uint8:
            raise ValueError('expected an active BGR sensor frame')
        x,y = self.mapping(elapsed)
        return cv2.remap(image,x,y,cv2.INTER_LINEAR)
