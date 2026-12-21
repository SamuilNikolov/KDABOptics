"""Ground queries on the actual triangulated terrain sent to Cesium.

XY is local east/north in metres. Z is local up relative to sitegeo.origin. These
queries exclude vegetation and buildings and are intended for runway/taxi use.
"""
from sitegeo import *
from registration import extent
import struct
def tile_vertices(path):
    data=path.read_bytes()
    magic,version,total,n,chunk=struct.unpack_from('<4sIIII',data)
    if magic!=b'glTF' or version!=2 or len(data)!=total:raise ValueError(path)
    info=json.loads(data[20:20+n])
    acc=info['accessors'][info['meshes'][0]['primitives'][0]['attributes']['POSITION']]
    assert acc['type']=='VEC3' and acc['componentType']==5126 and acc['count']==129**2
    view=info['bufferViews'][acc['bufferView']]
    start=28+n+view.get('byteOffset',0)+acc.get('byteOffset',0)
    a=np.frombuffer(data,dtype='<f4',offset=start,count=129*129*3).reshape(129,129,3)
    return a[:,:,[0,2,1]]*[1,-1,1]
class Ground:
    def __init__(self):
        self.grid=g=np.full((513,513,3),np.nan)
        for j in range(4):
            for i in range(4):
                patch=tile_vertices(ROOT/f'Sim/Content/KDABTiles/ground_{j}_{i}.glb')
                dest=g[j*128:j*128+129,i*128:i*128+129]
                shared=np.isfinite(dest[:,:,0])
                if shared.any():assert np.max(abs(dest[shared]-patch[shared]))<.001
                dest[:]=patch
        assert np.isfinite(g).all()
    def sample(self,xy):
        a=np.asarray(xy,dtype=float)
        if a.shape[-1]!=2 or not np.isfinite(a).all():raise ValueError('expected finite ENU horizontal coordinates')
        pos=a.reshape(-1,2)
        w,s,e,n=extent
        lon,lat,_=llh(np.column_stack([pos,np.zeros(len(pos))])).T
        ii=np.clip(np.floor((lon-w)*512/(e-w)),0,511).astype(int)
        jj=np.clip(np.floor((n-lat)*512/(n-s)),0,511).astype(int)
        for _ in range(3):
            aa=self.grid[jj,ii]
            bb=self.grid[jj,ii+1]
            cc=self.grid[jj+1,ii]
            dd=self.grid[jj+1,ii+1]
            def weights(origin,x,y):
                p=pos-origin[:,:2]
                det=x[:,0]*y[:,1]-x[:,1]*y[:,0]
                return (p[:,0]*y[:,1]-p[:,1]*y[:,0])/det,(x[:,0]*p[:,1]-x[:,1]*p[:,0])/det
            u,v=weights(aa,bb-aa,cc-aa)
            q,r=weights(dd,cc-dd,bb-dd)
            lower=u+v>1
            eps=1.e-8
            left=(u < -eps)&~lower;right=(q < -eps)&lower
            top=(v < -eps)&~lower;bottom=(r < -eps)&lower
            if not (left|right|top|bottom).any():break
            ii+=right.astype(int)-left.astype(int);jj+=bottom.astype(int)-top.astype(int)
            if np.any((ii<0)|(ii>511)|(jj<0)|(jj>511)):raise ValueError('outside surveyed terrain')
        else:raise ValueError('triangle lookup did not converge')
        z=np.where(lower,dd[:,2]+q*(cc[:,2]-dd[:,2])+r*(bb[:,2]-dd[:,2]),
                   aa[:,2]+u*(bb[:,2]-aa[:,2])+v*(cc[:,2]-aa[:,2]))
        normal=np.where(lower[:,None],np.cross(bb-dd,cc-dd),np.cross(cc-aa,bb-aa))
        normal/=np.linalg.norm(normal,axis=1)[:,None]
        return z.reshape(a.shape[:-1]),normal.reshape(a.shape[:-1]+(3,))
    def z(self,xy):return self.sample(xy)[0]

def test():
    g=Ground()
    rng=np.random.default_rng(1776)
    ii,jj=rng.integers(0,512,size=(2,24000))
    verts=g.grid[jj[:,None]+[0,0,1,1],ii[:,None]+[0,1,0,1]]
    idx=rng.integers(0,2,size=len(ii))
    weights=rng.dirichlet(np.ones(3),size=len(ii))
    p=(weights[:,:,None]*verts[np.arange(len(ii))[:,None],idx[:,None]+[0,1,2]]).sum(axis=1)
    z,normal=g.sample(p[:,:2])
    assert np.all(normal[:,2]>0)
    err=float(np.max(abs(z-p[:,2])))
    assert err<1.e-6
    try:g.z([0,6000])
    except ValueError:pass
    else:raise AssertionError('off-tile ground was accepted')
    report=dict(points=len(ii),max_abs_interpolation_error_m=err,runways={})
    for name,(start,vec,length) in runways.items():
        d=np.linspace(0,length,int(length)+1)
        p=start+d[:,None]*vec
        surface,up=g.sample(p[:,:2])
        delta=surface-p[:,2]
        slope=np.degrees(np.arctan2(-(up[:,:2]@vec[:2]),up[:,2]))
        report['runways'][name]=dict(length_m=length,endpoint_dem_minus_published_m=delta[[0,-1]].tolist(),
            p95_abs_difference_from_linear_profile_m=float(np.percentile(abs(delta),95)),
            max_abs_local_slope_deg=float(np.max(abs(slope))))
    save_json('Results/ground.json',report)
    print(json.dumps(report,indent=2))
if __name__=='__main__':test()
