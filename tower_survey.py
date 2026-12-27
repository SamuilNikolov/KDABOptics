"""Capture matched offline tower plates with no editor window, streaming or live reports."""
import argparse
from pathlib import Path
import json
import time
import shutil

import cv2
import numpy as np

import bridge
from tower import Director,Tower,passes
import tower_weather as sky
import weather_studio as studio


class Survey:
    def __init__(self,args):
        self.args = args

    def flags(self,args):
        return Tower.flags(self,args)

    def capture(self,sub,args):
        director = Director(bridge.hub,'clear',False)
        director.select(0)
        shot = director.shot
        director.replay(shot['start']+8.,0.)
        director.fov = 66.
        director.point([director.pose(1,shot['heading'],13.)])
        records = []
        for index,name in enumerate(args.profiles):
            director.profile = None if name=='stock' else sky.recipe(name)
            director.weather = 'scattered'
            director.environment()
            started = time.monotonic()
            good = 0
            while time.monotonic()-started<100:
                if ((args.dest.parent/'STOP').exists() or (args.dest.parent/'coherence'/'STOP').exists()
                        or shutil.disk_usage(args.dest).free<12*1024**3):
                    raise InterruptedError('requested stop or low disk space')
                try:
                    frame = sub.read(4)
                except TimeoutError:
                    continue
                m = frame.meta
                if m.get('rejected'):
                    raise RuntimeError('rejected environment update')
                weather = m.get('weather',{})
                if (not m.get('settled') or not m.get('site_settled',True)
                        or abs(m.get('seek_stamp',-1)-director.seek)>.000004
                        or abs(weather.get('t',-1)-director.stamps[0])>.000004
                        or abs(weather.get('clouds',{}).get('t',-1)-director.stamps[1])>.000004
                        or abs(m['cameras']['cam1']['fov']-director.fov)>.01):
                    continue
                if director.profile and not sky.acknowledged(director.profile,m,director.stamps):
                    continue
                if name=='stock' and 'layers' in weather['clouds']:
                    raise RuntimeError('failed to restore stock clouds')
                good += 1
                if good<4:
                    continue
                stats = dict(profile=name,time_s=m['time_s'],weather=weather,
                             precipitation=m.get('precipitation'),settings=director.profile,
                             elapsed_s=time.monotonic()-started)
                for i,view in enumerate(('detail','wide'),1):
                    raw = studio.image_gate(frame,i)
                    image = sky.apply_response(raw,director.lut)
                    path = args.dest/f'{index:02d}-{name}-{view}.png'
                    with path.open('xb') as out:
                        out.write(cv2.imencode('.png',image)[1].tobytes())
                    stats[view] = dict(mean_bgr=image.mean(axis=(0,1)).round(3).tolist(),
                                       clipped_fraction=float((image.max(axis=2)==255).mean()))
                records.append(stats)
                print('Captured',name,m['time_s'],round(stats['elapsed_s'],2),flush=True)
                break
            else:
                raise TimeoutError('no confirmed capture for '+name)
        if np.ptp([s['time_s'] for s in records])>.005:
            raise RuntimeError('fleet moved across control images')
        with (args.dest/'settings.json').open('x',encoding='utf8') as f:
            json.dump(records,f,allow_nan=False,indent=2)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dest',type=Path)
    p.add_argument('--profiles',nargs='+',choices=[*sky.SKIES,'stock'],default=[*sky.SKIES,'stock'])
    args = p.parse_args()
    args.dest.mkdir(parents=True,exist_ok=False)
    studio.output = args.dest
    bridge.limits['fov'] = (4,240)
    vars(args).update(mode='view',edge=1280,cube=1024,grid=2,hz=20,cap=40,field=24.,
                      low_lag=True,detail=True,subject=None,active=2,refined=False,hybrid=False,
                      horizon=False,light_check=False,city_error=16.,warmup=0,
                      start=passes()[0]['start'],seconds=300)
    cv2.setNumThreads(1)
    studio.run(args,Survey(args))
