"""Review rate and fidelity separately. The live samples have different timestamps."""
from fisheye_gallery import Plate,ink,pale,gold,teal,rail,Image
from sitegeo import read_json,save_json,ROOT,np
import re
out=ROOT/'Results/Scenery'
runs=dict(Standard='One origin',Separated='Six uncached backgrounds',Compact='Six perspective plates',
          PacedPlanes='Six paced perspective plates',Cube1024='Six cached cubes',Cube1280='Six cached cubes',
          Cube1536='Six cached cubes',Wide1024='Six cached cubes')
def timing():
    rows=[]
    for tag,label in runs.items():
        obj=read_json(out/(tag+'.json'))
        cmd=obj['settings']
        metrics=obj['summary']
        events=(out/(tag+'.log')).read_text(errors='replace')
        assert obj['status']=='ended' and not obj['error'] and obj['calibration']['loaded_percent']==100
        assert cmd['seconds']==18 and cmd['grid']==2 and cmd['edge']==1024 and cmd['start']==449
        assert cmd['hz']==12 and cmd['paired_motion'] and cmd['scenic'] and cmd['airline'] and cmd['layered']
        assert 'Optics enhanced scenery parked=42' in events and 'Optics bounded lab ending' in events
        idle=re.search(r'Optics imaging ticks=(\d+) idle=(\d+)',events)
        cubes=re.search(r'Optics cube renders background=(\d+) fleet=(\d+)',events)
        pub=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',events)
        if tag.startswith('Cube') or tag=='Wide1024':
            assert cmd['multi_cube'] and int(cubes[1])<36
        rows.append(dict(tag=tag,label=label,source=cmd['cube'],field=cmd['fisheye_fov'][0],
               tilt=cmd['fisheye_pitch'],radius=cmd.get('ring_radius',0),samples=obj['observed_frames'],
               idle=int(idle[2]),published=int(pub[1]),producer_drop=int(pub[2]),**metrics))
    save_json(out/'Timing.json',rows)
    b=Plate(1580,1092)
    b.head('Throughput of six live fisheyes','A 12 Hz request on the same workstation. Each 18 second trial includes the detailed airfield, five active aircraft and 42 parked models.')
    xs=[30,406,521,675,818,945,1083,1214,1334]
    for x,h in zip(xs,['Source','Edge','FOV / tilt','Received','Gaps','Hz','Age p50','Age p95','Rate vs target']):
        b.word(x,147,h,19,pale,True)
    for i,q in enumerate(rows):
        y=209+i*77
        if i%2==0:b.d.rectangle((18,y-19,1560,y+48),'#182d42')
        latency=q['latency_ms']
        items=[q['label'],q['source'],f"{q['field']:g}° / +{q['tilt']:g}°",q['samples'],q['serial_gaps'],
            f"{q['observed_hz']:.2f}",f"{latency[0]:.0f} ms",f"{latency[1]:.0f} ms"]
        for j,s in enumerate(items):
            b.word(xs[j],y,s,21,teal if j==5 else gold if j==7 else ink,j in [0,5])
        b.bar(xs[-1],y+11,186,min(q['observed_hz']/12,1),teal)
    for i,s in enumerate([
        'Age spans exposure timestamp to the completion of image analysis. Gaps count missing serials within received samples. Neither measures display latency.',
        'Each sensor outputs 1024 × 1024 pixels. Edge is the source width before resampling. All rows except the first have 12 cm mounting radius.',
        'Perspective plates sample the center more sparsely. The six-cube cache uses more memory but retains more fine detail for distant planes.',
        'Short trials. Computer load, warm-up and refresh timing can affect these rates. Only the fixed-step study uses exactly matched sample times.']):
        b.word(32,846+i*50,s,18,pale)
    b.im.save(out/'Timing.png')

if __name__=='__main__':timing()
