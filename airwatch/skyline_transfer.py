"""Estimate pointing and zoom from a calibrated, fixed-center skyline template."""
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from .reference_transfer import resized
from .resection import Solution


@dataclass(frozen=True)
class Contour:
    size: tuple
    y: np.ndarray
    contrast: np.ndarray


def extract(image):
    """Strongest downward darkening in the upper static region per column."""
    if image.dtype!=np.uint8 or image.ndim!=2 or min(image.shape)<128:
        raise ValueError('expected a grayscale image')
    h,w=image.shape
    top=round(.12*h)
    crop=image[top:round(.41*h)]
    g=cv2.GaussianBlur(crop.astype('float32'),(5,5),1.1)
    d=g[:-3]-g[3:]
    row=np.argmax(d,axis=0).clip(1,len(d)-2)
    j=np.arange(w)
    a,b,c=d[row-1,j],d[row,j],d[row+1,j]
    sub=.5*(c-a)/np.maximum(2*b-a-c,.01)
    return Contour((w,h),row+1.5+top+sub.clip(-.5,.5),b)


def coarse(u,v,y,cx):
    """Search horizontal shift and scale. Remove offset and tilt per hypothesis."""
    # Evaluate a sparse sample in a single matrix, with no held-out source points.
    n=max(1,len(u)//100)
    x=u[::n]-cx
    h=v[::n]
    scales,dx=np.meshgrid(np.linspace(.88,1.12,25),np.linspace(-.065,.065,53)*len(y))
    scale=scales.ravel()[:,None]
    loc=x*scale+dx.ravel()[:,None]+cx
    d=np.interp(loc,np.arange(len(y)),y)-h*scale
    d-=np.mean(d,axis=1,keepdims=True)
    a=x-x.mean()
    d-=(d@a[:,None])*a/(a@a)
    loss=np.mean(np.minimum(abs(d),8.),axis=1)
    i=int(loss.argmin())
    return dx.ravel()[i],scale[i,0]


def transfer(reference,first,second):
    """The source and target must be from the same optical center.

    Check columns are reserved by reference sector. No aircraft, surveyed
    ranges, timestamps or reported positions enter the motion fit.
    """
    if first.size!=(reference.w,reference.h) or reference.model!=1:
        raise ValueError('expected matching rectified template')
    lens=resized(reference,second.size)
    def unavailable(reason):
        return Solution(None,reason,0,None,None),(np.empty((0,3)),np.empty((0,2)))
    w,h=first.size
    scale=lens.w/w
    x=np.arange(w)
    sector=x*18//w
    usable=(sector>=2)&(sector<16)&(first.contrast>=8.)
    train=usable&(sector%3!=1)
    check=usable&~train
    if (train.sum()<.32*w or check.sum()<.12*w or
            np.median(second.contrast)<8. or np.ptp(x[train])<.55*w):
        return unavailable('sparse')
    start=np.polyfit(x[train],first.y[train],1)
    relief=first.y[train]-np.polyval(start,x[train])
    if np.percentile(relief,90)-np.percentile(relief,10)<.012*h:
        return unavailable('flat')
    uv=np.column_stack((x,first.y))
    # Use direct rectilinear directions, independent of radial lookup resolution.
    local=np.column_stack((np.ones(w),(x-reference.center[0])/reference.f,
                           (reference.center[1]-first.y)/reference.f))
    path=local[train]
    u,v=((uv[train]+.5)*scale-.5).T
    dx,zoom=coarse(u,v,second.y,lens.center[0])
    pixels=np.arange(lens.w)
    yoff=np.median(np.interp((u-lens.center[0])*zoom+lens.center[0]+dx,
                             pixels,second.y)-lens.center[1]-(v-lens.center[1])*zoom)
    def predict(params,rays):
        roll,tx,ty,z=params
        r=Rotation.from_rotvec([roll,-ty/lens.f,tx/lens.f]).as_matrix()
        p=rays@r.T
        f=lens.f*z
        xy=lens.center+p[:,1:]*[f,-f]/p[:,:1]
        return xy,r
    def residual(params):
        xy,_=predict(params,path)
        return xy[:,1]-np.interp(xy[:,0],pixels,second.y)
    initial=[0.,dx/zoom,-yoff/zoom,zoom]
    bounds=np.array([.035,.09*lens.w,.13*lens.h,.16])
    mid=np.array([0.,0.,0.,1.])
    if np.any(abs(initial-mid)>=bounds):
        return unavailable('initial')
    fit=least_squares(residual,initial,loss='soft_l1',f_scale=1.25,x_scale='jac',
                      bounds=(mid-bounds,mid+bounds),max_nfev=45)
    if not fit.success or np.any(abs(fit.x-mid)>=.999*bounds):
        return unavailable('limit')
    pred,r=predict(fit.x,local[check])
    observed=pred.copy()
    observed[:,1]=np.interp(pred[:,0],pixels,second.y)
    quality=np.interp(pred[:,0],pixels,second.contrast,left=0.,right=0.)
    err=abs(observed[:,1]-pred[:,1])
    good=(err<=2.)&(quality>=8.)
    verified=(good.mean()>=.75 and np.median(err)<=1.
              and all(good[sector[check]==j].mean()>=.55 for j in np.unique(sector[check])))
    result=None
    if verified:
        from optics import Lens
        focal=lens.f*fit.x[3]
        result=Lens(None,dict(lens.spec,focal_px=focal,
                              fov=float(np.rad2deg(2.*np.arctan(lens.w/(2.*focal))))))
        result.R=r@reference.R
        result.eye=reference.eye.copy()
    status='accepted' if verified else 'check'
    record=Solution(result,status,int((abs(fit.fun)<=2.).sum()),float(np.mean(err**2)**.5),
                    float(err.max()))
    return record,(reference.eye+1000.*(local[check]@reference.R),observed)
