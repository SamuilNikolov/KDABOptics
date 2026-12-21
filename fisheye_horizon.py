"""Rooftop mask visual. Angular display, weighted statistics."""
from fisheye_gallery import Plate,out,pale,teal,ink,gold,base
from sitegeo import np,read_json
from PIL import Image
import cv2

def overview():
    grid=np.load(out/'mask.npz')
    gates=np.load(out/'multiplicity.npz')
    stats=read_json(out/'occlusion.json')
    plate=Plate(1672,1388)
    plate.head('Which directions stay in two views?','Six cameras on a common mount. Each ray stops at the first modeled obstruction within 1 km. Bearings increase clockwise from true north.')
    entries=[('90_12',190),('120_12',458),('135_25',726),('190_12',994)]
    colors=np.array([[69,57,83],[202,122,64],[34,126,141],[63,185,174],[129,230,202],[185,246,219],[218,255,235]],np.uint8)
    blind=(29,38,48)
    for j,(c,text) in enumerate([(blind,'Blocked'),(colors[0],'No lens'),(colors[1],'One lens'),(colors[2],'Two'),(colors[3],'Three'),(colors[4],'Four'),(colors[5],'Five'),(colors[6],'Six')]):
        x=137+171*j
        plate.d.rectangle((x,126,x+31,147),tuple(c))
        plate.word(x+41,128,text,17)
    yaxis=np.linspace(90,-4,211)
    k=np.abs(yaxis[:,None]-grid['elevation']).argmin(1)
    def label(text,x,y):plate.word(x,y,text,15,pale,False,'mt')
    for key,y in entries:
        fov,pitch=key.split('_')
        data=stats[key]
        plate.word(24,y+32,fov+'°',25,teal,True)
        plate.word(25,y+66,'+'+pitch+'° tilt',16)
        plate.word(25,y+112,f'{data["sky"]["1000"]["two"]*100:.1f}%',21,ink,True)
        plate.word(25,y+143,'of sky',16)
        n=gates[key]
        arr=colors[n]
        arr[grid['distance']<1000]=blind
        # Use equal angular spacing, never total coloured area for solid angle.
        img=Image.fromarray(arr[k])
        plate.im.paste(img,(177,y))
        for e in [90,60,30,0]:
            top=y+round((90-e)/94*210)
            plate.word(167,top,f'{e}°',15,pale,False,'rm')
            for i in range(178,1617,10):
                plate.d.line((i,top,i+1,top),fill='#96b4bd')
        for i in range(9):
            x=177+i*180
            for off in range(0,211,9):
                plate.d.line((x,y+off,x,y+off+1),fill='#627e89')
            label(['N','NE','E','SE','S','SW','W','NW','N'][i],x,y+217)
    plate.word(25,1258,'Percentages measure the solid angle above the horizon with at least two unblocked views. The plots extend to −4° to show nearby obstacles.',18)
    plate.word(25,1296,'Two views do not imply two independent locations. An obstruction can block every lens at the same time. The airfield-facing sector lies toward the west.',18)
    plate.word(25,1334,'Ray test    /    489,600 directions    •    41 local GLBs    •    Nearest vegetation alpha sample    •    Static geometry only',17,teal)
    plate.save('Overlap')

def low():
    grid=np.load(out/'mask.npz')
    stats=read_json(out/'occlusion.json')
    gates=np.load(out/'multiplicity.npz')
    names=grid['sources']
    plate=Plate(1672,1116)
    plate.head('Obstruction at the roofline','Same sightlines for all fields. The upper chart identifies the first obstruction in the local 3D Tiles. The lower plots show unobstructed lens counts.')
    near=grid['elevation']<8
    source=grid['hit'][near]
    clipped=grid['distance'][near]<1000
    colors={'open':(42,73,95),'roof':(196,176,149),'campus':(176,112,81),'trees':(103,176,127),'ground':(73,79,87),'other':(160,135,194)}
    def kind(name):
        if name=='open':return name
        if name=='micaplex.glb':return 'roof'
        if name in ('park.glb','forecourt.glb'):return 'campus'
        if name in ('groves.glb','canopy.glb','branches.glb'):return 'trees'
        if name.startswith(('ground_','surface_')):return 'ground'
        return 'other'
    def legend(items,y):
        for i,(txt,col) in enumerate(items):
            x=178+i*227
            plate.d.rectangle((x,y,x+24,y+19),tuple(col))
            plate.word(x+34,y,txt,17)
    def strip(arr,y,label,sub,h=181):
        plate.word(22,y+37,label,20,teal,True)
        plate.word(22,y+71,sub,16)
        plate.photo(Image.fromarray(arr[::-1]),178,y,1440,h,True)
        for e in (8,4,0,-4):
            b=y+round((8-e)*h/12)
            plate.word(163,b,f'{e}°',15,pale,False,'rm')
            for x in range(178,1617,10):
                plate.d.line((x,b,x+1,b),fill='#8da0aa')
        for i in range(9):
            x=178+i*180
            plate.word(x,y+h+11,['N','NE','E','SE','S','SW','W','NW','N'][i],15,pale,False,'mt')
    legend([(k.capitalize(),v) for k,v in colors.items()],126)
    strip(np.array([colors[kind(k)] for k in names],np.uint8)[np.where(clipped,source,0)],166,'First hit','≤ 1 km',220)
    inks=np.array([[106,73,119],[222,134,68],[36,134,151],[102,217,192]],np.uint8)
    legend([('Blocked',(30,41,54)),('None',inks[0]),('One',inks[1]),('Two',inks[2]),('Three or more',inks[3])],440)
    for key,y in [('90_12',485),('120_12',668),('135_25',851)]:
        n=gates[key][near]
        arr=inks[np.minimum(n,3)]
        arr[clipped]=[30,41,54]
        fov,pitch=key.split('_')
        strip(arr,y,fov+'°','+'+pitch+'° tilt',129)
    plate.word(30,1037,'Lower directions can intersect the ground before 1 km. Real targets closer than the first hit may remain visible. Do not interpret these plots as aircraft recall.',18)
    plate.word(30,1074,'Geometric sampling    /    0.25° azimuth    •    0.10° elevation in this band    •    no moving objects or atmospheric attenuation',17,teal)
    plate.save('Horizon')
if __name__=='__main__':overview();low()
