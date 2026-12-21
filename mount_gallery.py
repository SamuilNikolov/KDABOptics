"""Render the measured image-registration curves and camera comparisons."""
from mount_run import out,read_json
from fisheye_gallery import Plate,teal,gold,ink,pale,Image,rail,crop,Fleet
from study_images import lens_image,image
from sitegeo import np

def camera_photo(name,j,cam):
    a=image(out/name/f'{j:02d}.png')[0]
    return Image.fromarray(lens_image(a,cam)[:,:,::-1])

def placement():
    data=read_json(out/'base_cached_radius.json')
    counts=data['summary']['count']
    plate=Plate(1600,1230)
    plate.head('Measuring the ring radius from images','A common-center reference and six separated views of the same scene. Both runs use 135° sensors tilted up 25° with moderate optical losses.')
    for i,(key,caption) in enumerate([('base','Common center'),('cached','12 cm from center')]):
        x=31+i*778
        plate.word(x,134,caption,22,teal,True)
        im=camera_photo(key,0,3)
        plate.photo(im.crop((153,776,529,936)),x,176,752,320,True)
    plate.word(31,514,'Cam 3   /   Matching 376 × 160 px crops from the Unreal renders, shown at 2×. Near roof seams shift as the lens moves.',19)
    x0,x1,y0,y1=99,1020,653,1053
    xx=np.array(data['search_m'])*1000
    use=(xx>-.01)&(xx<240.01)
    rows=np.array(data['aggregate'])
    ymax=np.ceil(rows[use].max()/4)*4
    def x(v):return round(x0+(x1-x0)*v/240)
    def y(v):return round(y1-(y1-y0)*v/ymax)
    plate.word(33,577,'Mean absolute gray-level difference',23,ink,True)
    for level in np.linspace(0,ymax,5):
        plate.d.line((x0,y(level),x1,y(level)),rail,width=2)
        plate.word(x0-17,y(level),int(level),18,pale,False,'rm')
    for tick in range(0,241,40):
        plate.d.line((x(tick),y1+6,x(tick),y1+11),pale)
        plate.word(x(tick),y1+22,tick,17,pale,False,'mt')
    plate.word((x0+x1)//2,y1+60,'Assumed radius in millimeters',19,pale,False,'mt')
    for j in range(y0,y1,12):plate.d.line((x(120),j,x(120),j+6),pale)
    for i,(c,legend) in enumerate([(teal,'All close surfaces'),(gold,'MicaPlex'),('#94b8fc','Campus ground')]):
        pts=[(x(a),y(b)) for a,b in zip(xx[use],rows[use,i])]
        plate.d.line(pts,fill=c,width=4,joint='curve')
        cx,cy=pts[int(np.argmin(rows[use,i]))]
        plate.d.ellipse((cx-6,cy-6,cx+6,cy+6),c)
        yy=650+i*102
        plate.d.line((1088,yy+12,1123,yy+12),c,width=5)
        plate.word(1145,yy,legend,21,ink,True)
        plate.word(1145,yy+35,f"{counts[i]:,} sample positions",18)
    plate.word(1090,976,'Best fit across all six eyes',20,pale)
    plate.word(1088,1010,f"{data['summary']['fit_m'][0]*1000:.0f} mm",43,teal,True)
    plate.word(31,1164,'The test searches −40 to 280 mm in 2 mm increments. It checks consistency with the virtual scene. It does not measure a physical mount.',18)
    plate.im.save(out/'Placement.png')

def targets(challenge=False):
    names=['base','offset','planar','larger','cached']
    captions=['Shared cube','Separate cubes','Perspective','Perspective','Cached perspective']
    fleet=Fleet()
    p=Plate(1610,1020)
    p.head('What reaches the tracker','Enlarged aircraft from the same frames, 135° field and moderate losses. Crop selection uses the known target hull after inference.')
    for j,name in enumerate(names):
        x=190+281*j
        p.word(x,134,captions[j],19,teal,True)
        p.word(x,168,('0 cm' if not j else '12 cm')+'   /   '+('2048' if name=='larger' else '1536')+' px',17)
        if not (out/name/'metrics.json').exists():continue
        stats=read_json(out/name/'metrics.json')
        for i,k in enumerate([5,7,14,23,25] if challenge else [1,7,13,19,25]):
            y=211+i*150
            raw=read_json(out/name/f'{k:02d}.json')
            if not j:
                p.word(29,y+12,raw['plan']['subject'],22,ink,True)
                p.word(30,y+51,raw['plan']['phase'].capitalize(),18)
            record=read_json(out/'base/summary.json')['clips'][k]
            if not record['preview']:continue
            cam=record['preview']['camera']
            _,im,target=crop(fleet,out/name,k,cam)
            if im is None:continue
            p.photo(im,x,y,204,108,True)
            p.word(x,y+116,f"Cam {cam}      {stats['support'][k]} of 15",16)
    p.word(30,980,'Unsharpened source pixels at 3×. Counts are supported moments across all six cameras in each clip. Preview shadows can differ.',17)
    p.im.save(out/('Difficult.png' if challenge else 'Details.png'))

if __name__=='__main__':
    placement()
    targets()
    targets(True)
