"""Check foliage coverage against known, calibrated camera rays using local geometry."""
from crown_lab import *
from hybrid_grove import signed
def groups():
    p=inspect(base/'groves.glb')[0].reshape(2,-1,4,3)[0]
    root=p[:,:2].mean(1)
    r=np.linalg.norm(p[:,0]-p[:,1],axis=1)*.465
    h=p[:,2,2]-root[:,2]
    mask=(signed(root[:,:2])>9)&(h>1.6)&(r>.5)
    return root[mask],h[mask],r[mask]
def covering(root,h,r,c,pad):
    top=root+np.c_[np.zeros((len(h),2)),h]
    v=top-c['enu']
    d=np.maximum(1,v@c['forward'])
    dx=(v@c['right'])*c['f_px']/d
    dy=-(v@c['up'])*c['f_px']/d
    rad=r*c['f_px']/d
    contains=(d>1)&(abs(dx)<640+pad*rad)&(dy<360+pad*rad)&(dy+h*c['f_px']/d>-360)
    return np.flatnonzero(contains),np.round(np.c_[root,d,dx,dy,rad],1)
if __name__=='__main__':
    for case in ['00_B739_rotate','01_DA42_rotate','02_A320neo_land']:
        c=read_json('Results/Overnight/T_shadow/'+case+'/trial.json')['lenses']['cam0']
        ids,points=covering(*groups(),c,.85)
        print(case,len(ids),points[ids][:4])
    def pixels(tag):
        p=Path('Results/Overnight')/tag/'00_B739_rotate/Camera0.png'
        return cv2.imdecode(np.fromfile(p,np.uint8),1)[:720].astype('i')
    diff=(pixels('T_canopy')-pixels('T_shadow')).mean(-1)
    for region in [diff[345:445,550:730],diff[420:,740:]]:
        print('Shadow A/B',region.min(),region.max(),(region>3).sum())
