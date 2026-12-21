"""Use the original verified fisheye sensor pixels to illustrate changing angular sampling."""
from fisheye_gallery import Plate,teal,gold,ink,pale,rail,crop,Fleet,np,Image
from cache_trial import out,save_json,read_json
from fisheye_layout import limits
import sys

def assemble(fields=(105,120,135,160,190,210)):
    fleet=Fleet()
    items=[(25,1,'737-900  /  Climb'),(7,5,'DA42  /  Climb'),(1,0,'C172P  /  Climb'),
           (23,0,'A320neo  /  Taxi'),(24,0,'737-900  /  Takeoff roll')]
    pictures=[]
    width=len(fields)*299+46
    p=Plate(width,1700)
    p.head('One roof, six fields of view','Each column uses the same Unreal Engine scene times and +25° tilt. The top image is camera 1 as the 737 climbs.')
    for i,f in enumerate(fields):
        x=31+i*299
        p.word(x,139,f'{f}°',28,teal,True)
        p.word(x+95,149,f'{1024/f:.2f} px per degree',17)
        for j,(idx,cam,label) in enumerate(items):
            folder=out/str(f)
            raw,patch,target=crop(fleet,folder,idx,cam)
            assert patch is not None
            record=read_json(folder/f'{idx:02d}.json')
            measurement=read_json(folder/f'{idx:02d}.score.json')
            if j==0:
                p.photo(raw,x,190,272,272)
                cx,cy=(np.asarray(target['center'])+.5)/1024*272+[x,190]
                p.d.ellipse((cx-13,cy-13,cx+13,cy+13),outline=gold,width=2)
            y=485+j*216
            if i==0:
                p.word(x,y,label,19,ink,True)
                p.word(x+299,y+2,f"Camera {cam}     ·     {record['rows'][19]['t']:.3f} s",17)
            p.photo(patch,x,y+34,272,144,True)
            matched=measurement['matching'][12]
            assert matched['frame']==19
            paired=any(c==cam for c,v in matched['pairs'])
            p.word(x,y+187,f"{target['size']:.1f} px",16,pale)
            p.word(x+94,y+187,'Matched' if paired else 'No match',16,teal if paired else gold)
            pictures.append(dict(field=f,subject=record['plan']['subject'],phase=record['plan']['phase'],camera=cam,
                      t=record['rows'][19]['t'],long_edge_px=float(target['size']),matched=paired))
    assert all(len({row['t'] for row in pictures[j::len(items)]})==1 for j in range(len(items)))
    p.word(32,1580,'Each 68 × 36 pixel cutout is enlarged 4× using nearest pixels. The size is the larger dimension of the projected aircraft bounds, including any part hidden by the scenery.',18)
    p.word(32,1627,'A match is an image proposal near this aircraft in this one camera. The integrity test also requires a second track, a consistent association and persistence.',18)
    save_json(out/'CropData.json',pictures)
    p.im.save(out/'Samples.png')

def coverage(fields=(105,120,130,135,140,160,190,210)):
    # Display a full turn as six repeating sectors. Compute the coverage fraction
    # on a separate equal-solid-angle grid, not on the displayed lat-long plot.
    def angle(az,el):
        d=np.radians(np.abs((az+30)%60-30))
        p=np.radians(25)
        a=np.radians(el)
        def deviation(delta):
            return np.degrees(np.arccos(np.clip(np.cos(a)*np.cos(p)*np.cos(delta)+np.sin(a)*np.sin(p),-1,1)))
        return deviation(d),deviation(np.pi/3-d),deviation(np.pi/3+d)
    n,m=1200,530
    a,b,c=angle(30+360*(np.arange(n)+.5)/n,90-94*(np.arange(m)[:,None]+.5)/m)
    lo=np.sin(np.radians(-4))
    grid=angle(30*(np.arange(1000)+.5)/1000,np.degrees(np.arcsin(lo+(1-lo)*(np.arange(1000)[:,None]+.5)/1000)))
    rgb=np.array([[10,18,30],[239,157,89],[67,168,168],[154,224,216]],dtype='uint8')
    p=Plate(1670,1390)
    p.head('Where can two cameras see the same target?', 'Direction coverage only, from 4° below the horizon to the zenith. The six axes are 60° apart at +25° elevation. Occlusion and target size are excluded.')
    for i,label in enumerate(['No camera','One camera','Two cameras','Three or more']):
        x=33+255*i
        p.d.rectangle((x,143,x+29,161),tuple(rgb[i]))
        p.word(x+41,141,label,18,ink)
    p.word(1190,141,'Each dot marks an optical axis.',18)
    rows=[]
    for i,f in enumerate(fields):
        w,h=700,177
        x=98+(i%2)*826
        y=233+(i//2)*261
        number=sum(q<=f/2 for q in (a,b,c))
        weights=[float(np.mean(q<=f/2)) for q in grid]
        margin=f/2-max(limits(25,-4))
        rows.append(dict(field=f,min_second_margin_deg=margin,at_least_1_2_3=weights))
        p.word(x,y-33,f'{f}°',21,ink,True)
        p.word(x+101,y-30,f"{weights[1]:.2%} in two or more",18,pale)
        p.word(x+435,y-30,f"{margin:+.3f}° overlap margin",18,gold if margin<0 else teal)
        p.photo(Image.fromarray(rgb[number]),x,y,w,h,True)
        for k in range(6):
            u=x+int((k+.5)*w/6)
            v=y+int(h*65/94)
            p.d.ellipse((u-4,v-4,u+4,v+4),'#102233',ink,1)
        for elev in (90,45,0):
            yp=y+(90-elev)/94*h
            p.word(x-13,yp,f'{elev}°',15,pale,False,'rm')
        for k in range(7):
            p.word(x+w*k/6,y+h+9,str(k*60)+'°',15,pale,False,'mt')
    for j,line in enumerate([
        'Horizontal angle starts halfway between adjacent lenses. Each map uses equal angular steps. The percentages use equal solid angle.',
        'The overlap margin compares each half field with the worst angle to the second nearest axis. A negative margin leaves a geometric gap.',
        'The 130° case misses a tiny region near −4° elevation. Its calculated margin is negative even when the displayed coverage rounds to 100%.']):
        p.word(33,1250+j*42,line,18,pale)
    p.im.save(out/'Coverage.png')
    save_json(out/'Coverage.json',rows)

if __name__=='__main__':
    coverage()
    assemble(tuple(map(int,sys.argv[1:])) if len(sys.argv)>1 else (105,120,135,160,190,210))
