"""Render five matched aircraft in each local-only exposure. Windows capture workstation."""
import argparse
from time import monotonic
from types import SimpleNamespace

import cv2
import numpy as np

from optics import axes, lens_from_record
from sitegeo import llh
from .recordings import MODELS, SPAN, WORK


def pose(lens,hull,kind,center,width,aspect,pitch,roll):
    from .geometry import direction
    ray,valid = lens.rays(center)
    if not valid:
        raise ValueError('invalid slot')
    heading = (direction(ray)[0]+180+aspect)%360
    body = hull@axes(heading,pitch,roll)
    depth = lens.f*SPAN[MODELS.index(kind)]/width
    pixel = np.array(center,float)
    for _ in range(5):
        pos = lens.eye+lens.rays(pixel)[0]*depth
        points,visible = lens.project(body+pos)
        mid = (points.min(0)+points.max(0))*.5
        span = np.ptp(points[:,0])
        pixel += center-mid
        depth *= span/width
    if not visible.all() or abs(span-width)>.3 or np.linalg.norm(center-mid)>.3:
        raise ValueError('projection did not converge')
    lon,lat,h = llh(pos)
    return dict(kind='truth',id=kind,lon=float(lon),lat=float(lat),h=float(h),
                heading=float(heading),pitch=float(pitch),roll=float(roll))


def flags(args):
    return ['-OpticsActive=1','-OpticsPlates=1','-OpticsFinish','-OpticsContact','-OpticsDense',
            '-OpticsFleetAA','-OpticsFanFinish','-OpticsSolar','-OpticsIntegratedSun','-OpticsCropTransfer']


def capture(sub,args):
    from overnight import port, replay
    from passage_fit import envelope
    import weather_studio as studio
    import bridge
    bridge.limits['fov'] = (4,240)  # same narrow lens mode as overnight.capture
    hulls = {name:envelope(name) for name in MODELS}
    rng = np.random.default_rng(427)
    replay(470,0)
    port('camera','cam0',forward=.12,right=0,up=4.5,heading=0,pitch=4.,roll=0)
    # Same weather, angular width, bank, relative heading and pitch within each exposure.
    samples = []
    for block,(preset,hour) in enumerate([('scattered',16.),('clear',20.5),('overcast',18.)]):
        stamp = studio.submit(studio.config(preset=preset,hour=hour,sky_factor=2.2))
        port('format','cam0',projection=1,fit=1,aspect=16/9,fov=8.)
        port('noise','cam0',electrons=27000,read_e=2.,seed=7400+block)
        for _ in range(360):
            f = sub.read(20)
            m = f.meta
            if m['rejected'] or 'google_progress' in m or 'aircraft' in m:
                raise RuntimeError('expected offline frames and accepted control inputs')
            c = m['cameras']['cam0']
            if m['weather']['t']>=stamp-.001 and m['settled'] and c['fov']==8 and c['height']==720:
                break
        else:
            raise TimeoutError('lens did not settle')
        lens = lens_from_record(m,0,True)
        if not .055<lens.R[0,2]<.09:
            raise ValueError('unexpected elevation')
        for i in range(args.count):
            order = rng.permutation(5)
            width = rng.uniform(84,152)
            aspect,pitch,roll = rng.uniform([-15,-1,-11],[15,10,11])
            y = rng.integers(170,550)
            centers = [np.array([127.5+slot*256,y]) for slot in order]
            items = [pose(lens,hulls[k],k,c,width,aspect,pitch,roll) for k,c in zip(MODELS,centers)]
            tag = port('poses','scene',items=items)
            deadline = monotonic()+8.
            while monotonic()<deadline:
                f = sub.read(10)
                if f.meta['rejected']:
                    raise RuntimeError('rejected pose')
                if f.meta.get('pose_time_s',-1)>=tag-.00001:
                    break
            else:
                raise TimeoutError('no coherent aircraft timestamp')
            sensor = f.bgr[280:1000,:1280]
            if i in (0,1,10):
                cv2.imencode('.png',sensor)[1].tofile(args.folder/f'{block}_{i}.png')
            gray = cv2.cvtColor(sensor,cv2.COLOR_BGR2GRAY)
            for j,(x,y) in enumerate(centers):
                scale = width/64.
                mat = np.array([[scale,0,x-47.5*scale],[0,scale,y-27.5*scale]],'f')
                roi = cv2.warpAffine(gray,mat,(96,56),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
                samples.append((roi,j,block,i,order[j],width,aspect,pitch,roll))
            if i%25==0:
                print(preset,i,flush=True)
        np.savez(args.folder/'partial.npz',**{k:np.array(v) for k,v in zip(
            ('gray','y','block','frame','slot','width','aspect','pitch','roll'),zip(*samples))})
    (args.folder/'partial.npz').replace(args.folder/'paired.npz')
    # Drain the last asynchronous readbacks with a static sky before shutdown.
    replay(470,0)
    for _ in range(80):
        sub.read(10)


if __name__=='__main__':
    import sys
    import weather_studio
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count',type=int,default=180)
    parser.add_argument('--name',default='pairs')
    opts = parser.parse_args()
    if not 1<=opts.count<=400 or not opts.name.isidentifier():
        parser.error('choose 1 to 400 frames and a simple output name')
    folder = WORK/opts.name
    folder.mkdir(exist_ok=False,parents=True)
    args = SimpleNamespace(folder=folder,count=opts.count,hybrid=False,edge=1280,cube=1024,grid=2,
                           start=470,seconds=760,hz=40,cap=60,low_lag=True,detail=True,mode='trials',
                           subject='B739',field=135)
    weather_studio.run(args,sys.modules[__name__])
