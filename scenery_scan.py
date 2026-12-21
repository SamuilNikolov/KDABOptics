"""Measure distant roof envelopes and inspect low-density point samples."""
from sitegeo import ROOT,np,read_json,save_json
import cv2
from audit_tiles import inspect,out as original
from ground import Ground
from functools import lru_cache

out=ROOT/'Results/Scenery'
out.mkdir(exist_ok=True)
@lru_cache(None)
def cloud():return np.load(ROOT/'Data/Lidar/district.npy',mmap_mode='r')
@lru_cache(None)
def model():return inspect(original/'district.glb')
@lru_cache(None)
def roofs():
    p,f,uv,tex,sub=model()
    assert sub==1
    ix=np.flatnonzero(uv[:,1]<.800001)
    # In the original mesh each roof polygon precedes its own vertical faces.
    regions=np.split(ix,np.flatnonzero(np.diff(ix)>1)+1)
    stats=np.array(read_json('Results/envelopes.json')['items'])
    assert len(regions)==len(stats)
    objs={}
    for i,group in enumerate(regions):
        start=group[0];end=regions[i+1][0] if i+1<len(regions) else len(p)
        top=p[group]
        assert abs(top.mean(0)-stats[i,:3]).max()<.01
        objs[i]=(start,end,top)
    return objs
def profiles():
    targets=[((-1490,764),'stand'),((-259,507),'terminal'),((235.7,-104.2),'annex')]
    return {key:min(roofs(),key=lambda k:np.linalg.norm(roofs()[k][2].mean(0)[:2]-xy)) for xy,key in targets}
def points(key,outer=5):
    contour=roofs()[profiles()[key]][2]
    p=cloud()
    lo=contour.min(0)[:2]-outer;hi=contour.max(0)[:2]+outer
    q=p[(lo[0]<p[:,0])&(p[:,0]<hi[0])&(lo[1]<p[:,1])&(p[:,1]<hi[1])]
    return contour,q
def run():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,2,figsize=(16,11),dpi=110)
    for i,key in enumerate(['stand','terminal','annex']):
        c,p=points(key,[66,28,19][i])
        alpha=[48,15,7][i]
        print(key,'vertices',len(c),'min/max',c.min(0).round(1),c.max(0).round(1),'returns',len(p))
        a=axes.ravel()[i]
        a.set_aspect('equal')
        q=p[(p[:,2]>[5,1,1][i])]
        m=a.scatter(q[:,0],q[:,1],s=[2,5,14][i],c=q[:,2],cmap='viridis',vmin=0,vmax=alpha,lw=0)
        a.plot(*np.vstack((c,c[0]))[:,:2].T,lw=.7,color='orangered')
        fig.colorbar(m,ax=a,shrink=.74)
        a.set_title(key)
        if key=='stand':
            elevated=p[p[:,2]>20]
            a0=axes[1,1];q=elevated[:,:2]
            mean=q.mean(0);v=np.linalg.svd(q-mean,full_matrices=False)[2][0]
            if v[0]<0:v*=-1
            rot=np.stack([v,[-v[1],v[0]]])
            print('axis',rot,'center',mean)
            plane=(q-mean)@rot.T
            a0.scatter(*plane.T,s=2,c=elevated[:,2],cmap='viridis',vmin=15,vmax=50,lw=0)
            a0.set_aspect('equal')
            a0.set_title('Above 20 m    /    rotated to principal axis')
    for a in axes.ravel():a.grid(alpha=.2)
    fig.tight_layout()
    fig.savefig(out/'Survey.png')
if __name__=='__main__':run()
