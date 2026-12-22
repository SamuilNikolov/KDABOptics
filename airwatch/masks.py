"""Projection labels from the local OBJ triangles, without materials, UVs or liveries."""
from functools import lru_cache

import cv2
from numba import njit
import numpy as np

from optics import axes
from .recordings import WORK, STORE, Recording, MODELS, evaluation_labels, read


@lru_cache(maxsize=5)
def mesh(name):
    from mesh_audit import parts
    vertices,faces,_,_ = parts(name)
    triangles = []
    for row in faces:
        ids = [int(v.split('/')[0])-1 for v in row.split()[1:]]
        triangles.extend((ids[0],a,b) for a,b in zip(ids[1:],ids[2:]))
    return vertices*[-.01,.01,.01],np.array(triangles,'i')


@njit(cache=True)
def raster(points,faces,tail):
    # Four samples along each axis. The nearest visible triangle owns the pixel.
    depth = np.full((224,384),1.e10)
    image = np.zeros((2,224,384),np.uint8)
    for i,j,k in faces:
        x0,y0,z0 = points[i]
        a,b,c = points[j]
        d,e,f = points[k]
        x1,y1 = max(0,int(np.ceil(min(x0,a,d)))),max(0,int(np.ceil(min(y0,b,e))))
        x2,y2 = min(383,int(np.floor(max(x0,a,d)))),min(223,int(np.floor(max(y0,b,e))))
        a,b,d,e = a-x0,b-y0,d-x0,e-y0
        det = a*e-b*d
        if abs(det)<1.e-7:
            continue
        for y in range(y1,y2+1):
            for x in range(x1,x2+1):
                u = ((x-x0)*e-(y-y0)*d)/det
                v = ((y-y0)*a-(x-x0)*b)/det
                if u<0 or v<0 or u+v>1:
                    continue
                z = z0+(c-z0)*u+(f-z0)*v
                if z<depth[y,x]:
                    depth[y,x] = z
                    image[0,y,x] = 255
                    image[1,y,x] = 255 if tail[i]+tail[j]+tail[k]>=2 else 0
    return image


def masks(name,lens,state,center,width):
    vertices,faces = mesh(name)
    # Aft upper surfaces only, including the vertical stabilizer. No material names.
    tail = ((vertices[:,0]<.50*vertices[:,0].min())&
            (vertices[:,2]>.45*vertices[:,2].max())).astype('i')
    cam = vertices@(axes(*state[3:])@lens.R.T)+(state[:3]-lens.eye)@lens.R.T
    px = cam[:,1:]*[lens.f,-lens.f]/cam[:,0:1]+lens.center
    uv = (px-center)*(256/width)+[191.5,111.5]
    array = raster(np.column_stack([uv,cam[:,0]]),faces,tail)
    return np.stack([cv2.resize(im,(96,56),interpolation=cv2.INTER_AREA) for im in array])


def build():
    with np.load(WORK/'study.npz',allow_pickle=False) as source:
        data = dict(source)
    output = np.empty((len(data['x']),2,56,96),'u1')
    for clip in np.unique(data['clip']):
        rec = Recording(STORE/clip)
        if read(rec.path.parent/'request.json')['offline'] is not True:
            raise ValueError('require local-only samples')
        gt = evaluation_labels(rec)
        lens = rec.lenses[0]
        assert lens.model==1 and not np.any(lens.k)
        ids = np.flatnonzero(data['clip']==clip)
        indices = np.searchsorted(rec.times,data['time'][ids])
        assert np.all(rec.times[indices]==data['time'][ids])
        for j,i in zip(ids,indices):
            assert MODELS[data['y'][j]]==gt['model']
            output[j] = masks(gt['model'],lens,gt['state'][i],gt['center'][i],gt['size'][i,0])
        print(clip,len(ids),flush=True)
    np.savez(WORK/'masks.npz',mask=output,clip=data['clip'],time=data['time'])


if __name__=='__main__':
    cv2.setNumThreads(1)
    build()
