"""Sequential, offscreen Unreal replays from two calibrated optical stations.

No ion streaming. Poses are fixed before each trial. Render elapsed time is
independent of the deterministic 30 Hz simulation timeline.
"""
import argparse
import json
from pathlib import Path
import shutil
from time import perf_counter
from types import SimpleNamespace

import cv2
import numpy as np

from sitegeo import ROOT, llh, runways

# Camera placement and scene cues are only for the director. Neither the
# aircraft type nor the circuit is sent to the image analyzer.
SHOTS = {
    'arrival': (333.33, ((251.,-.30,5.),(256.,-.30,7.))),
    'raised': (333.33, ((251.,-.30,5.),(256.,-1.15,7.))),
    'climb': (183.90, ((233.35,-.85,9.),(246.85,-.85,6.))),
    'departure': (933.18, ((252.85,-.15,7.),(259.35,-.15,10.))),
    'elevated': (933.18, ((252.85,-.15,7.),(259.35,-1.95,10.))),
    'twin42': (55.65, ((235.7,-.65,7.),(246.5,-.65,5.))),
    'twin62': (468.35, ((235.7,-.65,7.),(246.5,-.65,5.))),
    'jet739': (454.55, ((253.2,-.45,7.),(260.,-2.05,11.))),
    'trainer': (259.22, ((236.1,-.65,6.),(246.45,-.65,5.))),
    'roll42': (381.53, ((234.3,-.85,8.),(246.7,-.85,5.))),
    'crossing': (837., ((252.6,-.5,6.),(259.,-2.,9.))),
}
SKIES = ('high-noon','cold-front','backlight','three-decks','sunset')
STORE = ROOT/'Results/PixelPair'
FPS=30
N=480


def stations(shot='arrival'):
    start=np.array([1416.29117115,413.61331189,17.80937818])
    x,y=runways['07L'][1][:2]
    height={'raised':45.,'elevated':60.,'jet739':60.,'crossing':60.}.get(shot,0.)
    return [start,start+np.array([250.*y,-250.*x,height])]


def stopping(store):
    return any((x/'STOP').exists() for x in (store,store.parent,store/'clock12'))


def aperture(image,m):
    camera=m['cameras']['cam0']
    n,h=m['edge'],camera['height']
    if image.shape!=(n,n,3) or not 0<h<=n:
        raise ValueError('unexpected first optical tile')
    y=(n-h)//2
    return image[y:y+h]


def validate_frame(m,eye,width):
    if 'aircraft' in m or 'poses' in m or m.get('rejected',0):
        raise ValueError('control failure or truth present')
    c=m['cameras']['cam0']
    return (m.get('step_hz')==FPS and m['settled'] and m.get('site_settled',True)
            and c.get('projection')==1 and abs(c['fov']-width)<1.e-5
            and np.linalg.norm(np.subtract(c['enu'],eye))<.025)


class Trial:
    def __init__(self,path,shot,weather):
        self.path,self.shot,self.weather=path,shot,weather
        self.stamp=100

    def flags(self,args):
        return ['-OpticsActive=1','-OpticsPlates=1','-OpticsDense','-OpticsFleetAA',
                '-OpticsFinish','-OpticsContact','-OpticsFanFinish','-OpticsIntegratedSun',
                '-OpticsDiffuse','-OpticsDropMS=2',f'-OpticsStepHz={FPS}','-OpticsMatchNoise']

    def send(self,kind,key,**payload):
        import bridge
        self.stamp+=1
        bridge.hub.push(kind,key,dict(t=self.stamp,**payload))
        return self.stamp

    def capture(self,sub,args):
        import tower_weather as weather
        import studio_profile
        profile=weather.recipe(self.weather)
        packets=weather.packets(profile)
        stamps=[self.send(kind,key,**data) for kind,key,data in packets[:3]]
        self.send('response','cam0',**studio_profile.camera_response(True))
        start,views=SHOTS[self.shot]
        for i,(eye,view) in enumerate(zip(stations(self.shot),views,strict=True)):
            heading,pitch,field=view
            lon,lat,h=llh(eye)
            self.send('replay','fleet',seconds=start,rate=0.)
            self.send('rig','rig',lon=float(lon),lat=float(lat),h=float(h),
                      heading=heading,pitch=0.,roll=0.)
            self.send('camera','cam0',forward=0.,right=0.,up=0.,
                      heading=0.,pitch=pitch,roll=0.)
            self.send('lens','cam0',ev=packets[3][2]['ev'],fov=field)
            self.send('format','cam0',projection=1,fit=1,aspect=16./9.,fov=field)
            until=perf_counter()+30
            stable=0
            while stable<12:
                if stopping(self.path.parent.parent):
                    raise InterruptedError('stop requested')
                frame=sub.read(12,first_eye_only=True)
                m=frame.meta
                if perf_counter()>until:
                    print('Last calibration',m.get('cameras',{}).get('cam0'),flush=True)
                    raise TimeoutError('camera did not settle')
                if validate_frame(m,eye,field) and weather.acknowledged(profile,m,stamps):
                    stable+=1
                else:
                    stable=0
            c=m['cameras']['cam0']
            expected=np.array([np.sin(np.deg2rad(heading)),np.cos(np.deg2rad(heading))])
            if np.linalg.norm(np.subtract(c['forward'][:2],expected))>.003:
                raise ValueError('camera heading did not apply')
            print('Station',i,'ready',c['enu'],c['fov'],c['height'],flush=True)
            lut=weather.response(profile)
            base=self.path/str(i)
            base.mkdir()
            rows=[]
            t0=perf_counter()
            seek=self.send('replay','fleet',seconds=start,rate=1.)
            with (base/'frames.mjpg').open('xb') as out:
                while True:
                    if stopping(self.path.parent.parent) or perf_counter()-t0>85:
                        raise InterruptedError('capture deadline or stop')
                    frame=sub.read(10,first_eye_only=True)
                    meta=frame.meta
                    if meta['seek_stamp']!=seek:
                        continue
                    if not validate_frame(meta,eye,field) or not weather.acknowledged(profile,meta,stamps):
                        raise ValueError('exposure outside configured controls')
                    dt=meta['time_s']-start
                    slot=round(dt*FPS)
                    if slot>=N:
                        break
                    if (abs(dt*FPS-slot)>.001 or slot<0 or (rows and slot<=rows[-1][0])
                            or not np.allclose(meta['cameras']['cam0']['forward'],c['forward'],atol=1e-7)):
                        raise ValueError('non-monotone replay or moving camera')
                    image=weather.apply_response(aperture(frame.bgr,meta),lut)
                    ok,jpg=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,96])
                    if not ok:
                        raise RuntimeError('frame encoding failed')
                    rows.append([slot,out.tell(),len(jpg),frame.serial])
                    out.write(jpg)
                    if slot==N-1:
                        break
            summary=dict(edge=m['edge'],cameras={'cam0':c},weather=m['weather'],
                         precipitation=m['precipitation'],frames=rows,seconds=perf_counter()-t0)
            (base/'capture.json').write_text(json.dumps(summary,allow_nan=False))
            print('Recorded',len(rows),'frames in',round(summary['seconds'],2),'seconds',flush=True)
            if len(rows)<N*.9:
                raise ValueError('insufficient frame coverage')


def main():
    import bridge
    import weather_studio as studio
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shot',choices=SHOTS)
    parser.add_argument('sky',choices=SKIES)
    parser.add_argument('take',type=int,choices=range(1,100))
    parser.add_argument('--root',type=Path,default=STORE)
    args=parser.parse_args()
    if stopping(args.root) or shutil.disk_usage(ROOT).free<15*1024**3:
        raise InterruptedError('stop requested or inadequate free space')
    cv2.setNumThreads(1)
    path=args.root/'pair'/f'{args.shot}_{args.sky}_{args.take}'
    path.mkdir(parents=True,exist_ok=False)
    studio.output=path
    bridge.limits['fov']=(4,240)
    trial=Trial(path,args.shot,args.sky)
    opts=SimpleNamespace(mode='view',edge=1280,cube=1024,grid=2,hz=30,cap=30,field=8.,
                         low_lag=True,detail=True,subject=None,active=1,light_check=False,
                         hybrid=False,seconds=220,start=SHOTS[args.shot][0])
    studio.run(opts,trial)
    (path/'complete').touch(exist_ok=False)


if __name__=='__main__':
    main()
