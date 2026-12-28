"""Balance registered camera tests across weather while keeping each view configuration fixed."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from itertools import combinations,product
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

from .pixel_capture import SHOTS,SKIES,N,stations
from .pixel_audit import ACTORS


def order(existing):
    """Greedy design with no detection, classification or timing outcomes as inputs."""
    cells=set(product(SHOTS,SKIES))
    have=set(existing)
    if not have<=cells:
        raise ValueError('unknown configuration')
    schedule=[]
    while have!=cells:
        family=Counter((ACTORS[shot],sky) for shot,sky in have)
        skies=Counter(sky for _,sky in have)
        shots=Counter(shot for shot,_ in have)
        shared=Counter((a,b) for shot in SHOTS for a,b in combinations(sorted(SKIES),2)
                       if (shot,a) in have and (shot,b) in have)
        def priority(cell):
            shot,sky=cell
            added=[tuple(sorted((sky,v))) for v in SKIES if (shot,v) in have]
            new=sum(shared[k]==0 for k in added)
            # Connect currently incomparable weather contrasts first. Then improve
            # family representation, coverage of sparse skies and sparse views.
            return -new,family[ACTORS[shot],sky],skies[sky],shots[shot],shot,sky
        cell=min(cells-have,key=priority)
        schedule.append(cell)
        have.add(cell)
    return schedule


def layout(existing):
    if len(set(existing))!=len(existing):
        raise ValueError('expected one source per configuration')
    ranking={cell:i+1 for i,cell in enumerate(order(existing))}
    for shot,sky in product(sorted(SHOTS),sorted(SKIES)):
        a,b=SHOTS[shot][1]
        length=np.linalg.norm(np.subtract(*stations(shot)))
        yield dict(trajectory=shot,aircraft=ACTORS[shot],weather=sky,first_fov_deg=a[2],
                   second_fov_deg=b[2],baseline_m=round(float(length),3),
                   recorded=int((shot,sky) in existing),plan_rank=ranking.get((shot,sky),0))


def check(folder,shot,sky):
    import tower_weather as weather
    if not (folder/'complete').is_file():
        raise ValueError('incomplete recording')
    profile=weather.recipe(sky)
    packets=weather.packets(profile)
    seen=[]
    for i,(eye,view) in enumerate(zip(stations(shot),SHOTS[shot][1],strict=True)):
        sub=folder/str(i)
        data=json.loads((sub/'capture.json').read_text())
        if (not weather.acknowledged(profile,data,[101,102,103])
                or any(not np.isclose(data['weather'][k],packets[0][2][k],atol=1.e-5)
                       for k in ('sun_elevation','sun_azimuth','fog_density'))
                or any(not np.isclose(data['precipitation'][k],v,atol=1.e-5)
                       for k,v in packets[2][2].items())):
            raise ValueError('weather does not match the declared preset')
        camera=data['cameras']['cam0']
        heading,pitch,fov=np.deg2rad(view)
        forward=[np.sin(heading)*np.cos(pitch),np.cos(heading)*np.cos(pitch),np.sin(pitch)]
        if (data['edge']!=1280 or camera['height']!=720 or camera['projection']!=1
                or not np.isclose(camera['fov'],np.rad2deg(fov),atol=1.e-5)
                or not np.linalg.norm(np.subtract(eye,camera['enu']))<.025
                or not np.linalg.norm(np.subtract(forward,camera['forward']))<.003):
            raise ValueError('unexpected pose or field of view')
        rows=data['frames']
        end=0
        slots=[]
        for slot,offset,length,_ in rows:
            if (type(slot)!=int or not 0<=slot<N or (slots and slot<=slots[-1])
                    or offset!=end or length<=0):
                raise ValueError('invalid image index')
            end+=length
            slots.append(slot)
        if len(rows)<.90*N or (sub/'frames.mjpg').stat().st_size!=end:
            raise ValueError('incomplete image data')
        seen.append(set(slots))
    if 0 not in seen[0]&seen[1]:
        raise ValueError('missing opening reference')
    return len(seen[0]&seen[1])


def inventory(root):
    rows={}
    for out in sorted(root.glob('*_*_*')):
        if not out.is_dir():
            continue
        shot,sky,_=out.name.split('_')
        if shot not in SHOTS or sky not in SKIES or (shot,sky) in rows:
            raise ValueError('unexpected or duplicate capture')
        rows[shot,sky]=check(out,shot,sky)
    if not rows:
        raise ValueError('empty input')
    return rows


def save(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def pin(plan,root):
    """Record the controller and compiled local modules once. No source filenames from the host."""
    base=Path(__file__).resolve().parents[1]
    files=('airwatch/coverage_grid.py','airwatch/pixel_capture.py','weather_studio.py',
           'studio_profile.py','tower_weather.py','Sim/KDABOptics.uproject',
           'Sim/Binaries/Win64/UnrealEditor-KDABOptics.dll',
           'Sim/Binaries/Win64/UnrealEditor-OpticsImaging.dll')
    content=dict(protocol='weather_grid_v1',planned=[list(cell) for cell in plan],
                 sha256={k:sha256((base/k).read_bytes()).hexdigest() for k in files})
    path=root/'manifest.json'
    if path.exists():
        if json.loads(path.read_text())!=content:
            raise ValueError('changed plan or renderer')
    else:
        root.mkdir(parents=True,exist_ok=True)
        with path.open('x') as file:
            json.dump(content,file,indent=2,sort_keys=True)


def collect(plan,root,until,stop_dirs,limit):
    """Serial local player. The capture itself checks STOP at both eyes and per frame."""
    if until is None or until.tzinfo is None or limit<1:
        raise ValueError('need a bounded number of runs and a deadline with UTC offset')
    completed=0
    pinned=False
    for rank,(shot,sky) in enumerate(plan,1):
        if any((p/'STOP').exists() for p in [*stop_dirs,root,root.parent,root/'clock12']):
            raise InterruptedError('stop requested')
        if completed==limit or datetime.now(timezone.utc)+timedelta(minutes=14)>=until:
            break
        if not pinned:
            pin(plan,root)
            pinned=True
        dest=root/'pair'/f'{shot}_{sky}_1'
        if dest.exists():
            check(dest,shot,sky)
            continue
        if shutil.disk_usage(root.parent).free<17*1024**3:
            raise OSError('insufficient free space for capture')
        print('Starting',rank,'/',len(plan),shot,sky,flush=True)
        subprocess.run([sys.executable,'-B','-m','airwatch.pixel_capture',shot,sky,'1',
                        '--root',str(root)],check=True)
        print('Paired exposures',check(dest,shot,sky),flush=True)
        completed+=1
    return completed


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path)
    p.add_argument('--plan',type=Path)
    p.add_argument('--collect',type=Path,help='separate local results root for missing combinations')
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--limit',type=int,default=1)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    start=inventory(a.original)
    plan=order(start)
    print('Existing',len(start),'paired slots',sum(start.values()),'missing',len(plan),flush=True)
    if a.plan is not None:
        save(a.plan,list(layout(start)))
    if a.collect is not None:
        if a.original.resolve()==(a.collect/'pair').resolve():
            p.error('keep the original cohort separate')
        print('New pairs',collect(plan,a.collect,a.until,a.stop_dir,a.limit))


if __name__=='__main__':
    main()
