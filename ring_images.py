"""Compare performance and signal at matched scene times after a ring profile."""
from ring_profile import out,designs,np,read_json,save_json
from fisheye_gallery import Plate,ink,teal,pale,gold
from study_images import image,lens_image
from optics import lens_from_record
from flight import Fleet
from score_motion import project_hull
from airframe_pose import animation,posed_hull
import zlib,sys
from PIL import Image

def sample(name):
    pixels=image(out/name/'Climb.png')[0]
    record=read_json(out/name/'Climb.json')
    assert zlib.crc32(pixels)==record['crc']
    return pixels,record['meta']

def compare(names):
    fleet=Fleet()
    ref,base=sample('full')
    regions={}
    key='B739'
    t=base['time_s']
    s=fleet.at(t)[key]
    spec=fleet.info[key]
    pose=animation(key,spec,t+spec['offset'])
    hull=posed_hull(key,pose['gear'],pose['shaft_deg'])
    for i in range(6):
        l=lens_from_record(base,i)
        h=project_hull(l,dict(enu=s[:3],heading_pitch_roll=s[3:]),hull)
        if h and not h['partial']:regions[i]=h
    assert len(regions)>=2
    results={}
    board=Plate(1630,320+149*len(names))
    board.head('Six-lens throughput and image cost','Unreal development build. Same 135° ring, 1024 px per lens. Simulation advances 1/12 s per frame. Rates below use wall time.')
    for x,label in zip([34,258,584,751,910,1038,1188,1314,1462],
        ['Pass','B739 climb','Hz','Missed','GPU','Publish','Age','Image Δ','Crop Δ']):
        board.word(x,139,label,20,ink,True)
    for j,name in enumerate(names):
        raw,meta=sample(name)
        assert meta['time_s']==t and meta['weather']==base['weather']
        assert meta['cameras']==base['cameras']
        run=read_json(out/name/'run.json')
        diff=np.abs(raw.astype('i2')-ref)
        region={}
        for camera,h in regions.items():
            x,y=np.rint(h['center']).astype(int)
            part=lens_image(diff,camera)[y-16:y+16,x-35:x+35]
            region[camera]=dict(mean=float(part.mean()),max=int(part.max()),over10=int((part.max(2)>10).sum()))
        chosen=max(regions,key=lambda k:regions[k]['size'])
        x,y=np.rint(regions[chosen]['center']).astype(int)
        crop=lens_image(raw,chosen)[y-16:y+16,x-35:x+35]
        assert crop.shape==(32,70,3)
        top=187+149*j
        board.photo(Image.fromarray(crop[:,:,::-1]),258,top,280,128,True)
        board.word(35,top+19,name,23,ink,True)
        board.word(35,top+62,f"Cube {meta['cube']}    Grid {meta['grid']}²",17,pale)
        unit=run['unit']['summary']
        stats=run['timing']
        results[name]=dict(mae=float(diff.mean()),over10=int((diff.max(2)>10).sum()),crop=region,
            hz=run['output_hz'],consumed=run['consumed_hz'],missed=run['missed'],unit=unit,ms=stats)
        for left,v in [(584,f"{run['consumed_hz']:.1f}"),(751,str(run['missed'])),(910,f"{unit['GPUTime'][0]:.1f}"),
                       (1038,f"{stats['readback'][0]:.1f}"),(1188,f"{stats['age'][0]:.1f}"),
                       (1314,f'{diff.mean():.3f}'),(1462,f"{region[chosen]['mean']:.2f}")]:
            board.word(left,top+38,v,21,teal if left==584 else gold if left==751 and run['missed'] else ink,True)
    top=203+149*len(names)
    board.word(34,top,'Hz counts consumed frames. Missed counts game frames absent between the first and last timed observations. GPU, publication and final vision age are medians in ms.',17)
    board.word(34,top+31,'Δ is mean absolute channel difference to the full pass over the whole image or 70 × 32 px crop. This single-frame check cannot establish fidelity across the airport.',17)
    board.word(34,top+62,'Layered modes cache static scenery. They omit moving shadows on the ground and freeze the clouds. The full pass renders scenery and aircraft together.',17)
    board.im.save(out/'Comparison.png')
    save_json(out/'comparison.json',results)
if __name__=='__main__':compare(sys.argv[1:] or [name for name in designs if (out/name/'run.json').exists()])
