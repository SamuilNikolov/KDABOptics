"""Inspect captured 1024-pixel images from the uniform and runway-facing layouts."""
from fisheye_gallery import Plate,teal,gold,ink,pale,crop,np,Fleet
from mast_capture import out,reference,read_json,save_json

def show(name,title,caption,columns,clips):
    p=Plate(1670,732+len(clips)*202)
    p.head(title,caption)
    fleet=Fleet()
    data=[]
    for i,(folder,c,label,angle) in enumerate(columns):
        x=268+i*348
        p.word(x,146,label,22,teal,True)
        p.word(x,182,angle,17,pale)
        for j,idx in enumerate(clips):
            row=read_json(folder/f'{idx:02d}.json')
            score=read_json(folder/f'{idx:02d}.score.json')
            archive=row['rows'][19]
            raw,patch,target=crop(fleet,folder,idx,c)
            assert patch is not None,(idx,folder,c)
            if j==0:
                p.photo(raw,x,220,312,312)
                cx,cy=(np.array(target['center'])+.5)/1024*312+[x,220]
                p.d.ellipse((cx-12,cy-12,cx+12,cy+12),outline=gold,width=2)
                if i==0:
                    p.word(32,282,'Full sensor',23,ink,True)
                    p.word(32,330,row['plan']['subject'],20,teal)
                    p.word(32,364,row['plan']['phase'].capitalize(),19)
                    p.word(32,405,f"{archive['t']:.3f} s",17,pale)
            y=577+j*202
            if i==0:
                p.word(32,y+9,row['plan']['subject'],22,ink,True)
                p.word(32,y+47,row['plan']['phase'].capitalize(),20,pale)
                p.word(32,y+87,f"{archive['t']:.3f} s",17,pale)
            matched=score['matching'][12]
            assert matched['frame']==19
            associated=score['nominal'][4]
            assert associated['n']==19
            used={(q['camera'],q['track']) for q in associated['per_lens']}
            paired=any(cam==c and (cam,t) in used for cam,t in matched['pairs'])
            p.photo(patch.crop((8,6,60,30)),x,y,312,144,True)
            p.word(x,y+155,f"{target['size']:.1f} px",17,pale)
            p.word(x+114,y+155,'Track associated' if paired else 'No associated track',17,teal if paired else gold)
            data.append(dict(group=label,filename=folder.name,camera=c,subject=row['plan']['subject'],phase=row['plan']['phase'],
                t=archive['t'],center=target['center'],size_px=float(target['size']),associated=paired))
    y=590+len(clips)*202
    p.word(32,y,'The 52 × 24 pixel crops use 6× nearest pixels. The projected size includes any hidden parts. Truth selects these crops for review only after image analysis.',18)
    p.word(32,y+47,'Association requires the displayed sensor track to agree with the geometry after matching. These single instants do not measure sustained tracking.',18)
    p.im.save(out/(name+'.png'))
    save_json(out/(name+'.json'),data)

def approach():
    show('Approach','Aircraft on final approach','Same estimated 1.5 m mast height, aircraft, lighting, lens losses and frame times. Narrow views change pointing and use dedicated source renders.',
         [(reference/'190',0,'190° ring','Cam 0    /    258.1° azimuth'),
          (reference/'135',0,'135° ring','Cam 0    /    258.1° azimuth'),
          (out/'pair',0,'30° runway view','Cam 0    /    241.0° azimuth'),
          (out/'pair',5,'30° runway view','Cam 5    /    246.0° azimuth')],[3,9,15,21,27])
def height():
    show('Runway','What changes with a higher mast?','Camera 0 at two simulated heights above the estimated roof. All exposures are 1024 px at the same instant within each row.',
         [(reference/'135',0,'135° ring','1.5 m above roof'),(out/'raised',0,'135° ring','6.0 m above roof'),
          (out/'pair',0,'30° approach','1.5 m above roof'),(out/'pair_raised',0,'30° approach','6.0 m above roof')],[6,0,12,5,24,21])

def haze():
    show('Haze','Distant aircraft under two haze settings','Camera 0 at 6 m above the estimated roof. Unreal fog density changes between columns. The setting has no calibrated visibility distance.',
         [(out/'raised',0,'135° ring','Fog density 0.007'),(out/'raised_less_fog',0,'135° ring','Fog density 0.0005'),
          (out/'pair_raised',0,'30° approach','Fog density 0.007'),(out/'pair_less_fog',0,'30° approach','Fog density 0.0005')],[21,27,3,9,12,24])
if __name__=='__main__':
    approach()
    if (out/'pair_raised/metrics.json').exists():height()
    if (out/'raised_less_fog/metrics.json').exists():haze()
