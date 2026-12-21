"""Build evidence sheets from actual rendered frames and independently scored windows."""
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
from fisheye_run import out,angles
from sitegeo import read_json,np
from study_images import image,lens_image
from score_motion import project_hull
from optics import lens_from_record
from flight import Fleet
from airframe_pose import animation,posed_hull
import zlib,sys

ink='#f2f5f6'
pale='#b2c3d1'
teal='#75e2cc'
gold='#ffbf74'
base='#0e1a27'
rail='#263849'
@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf',size)
class Plate:
    def __init__(self,w,h):
        self.im=Image.new('RGB',(w,h),base)
        self.d=ImageDraw.Draw(self.im)
    def word(self,x,y,text,size=18,color=pale,bold=False,anchor='lt'):
        self.d.text((x,y),str(text),fill=color,font=font(size,bold),anchor=anchor)
    def head(self,title,desc):
        self.word(32,24,title,33,ink,True)
        self.word(33,80,desc,20)
        self.word(self.im.width-28,32,'KDAB     /     M I C A P L E X',16,teal,True,'rt')
    def photo(self,im,x,y,w,h,nearest=False):
        self.im.paste(im.resize((w,h),Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS),(x,y))
    def bar(self,x,y,w,fraction,color):
        self.d.rectangle((x,y,x+w,y+9),rail)
        if fraction>0:self.d.rectangle((x,y,x+round(w*fraction),y+9),color)
    def save(self,name):self.im.save(out/(name+'.png'))

def crop(fleet,folder,idx,cam):
    entry=read_json(folder/f'{idx:02d}.json')
    cal=entry['calibration']
    lens=lens_from_record(cal,cam)
    k=entry['plan']['subject']
    row=entry['rows'][19]
    state=fleet.at(row['t'])[k]
    spec=fleet.info[k]
    pose=animation(k,spec,row['t']+spec['offset'])
    hull=posed_hull(k,pose['gear'],pose['shaft_deg'])
    target=project_hull(lens,dict(enu=state[:3],heading_pitch_roll=state[3:]),hull)
    raw,_=image(folder/f'{idx:02d}.png')
    assert zlib.crc32(raw)==row['crc']
    picture=Image.fromarray(lens_image(raw,cam)[:,:,::-1])
    if not target or target['partial']:return picture,None,None
    x,y=np.rint(target['center']).astype(int)
    return picture,picture.crop((x-34,y-18,x+34,y+18)),target

def gallery(fields,tag):
    if len(fields)>5:fields=[90,120,160,190,220]
    n=len(fields)
    board=Plate(max(1120,346*n+56),1375)
    board.head('What each fisheye sees','Six synchronized sensors at 1024 px. The camera positions, aim and simulated aircraft times stay fixed.')
    fleet=Fleet()
    for i,fov in enumerate(fields):
        x=30+346*i
        folder=out/str(fov)
        board.word(x,129,f'{fov}°',30,teal,True)
        board.word(x+89,139,f'{1024/fov:.2f} px per degree',17)
        for j,(idx,cam) in enumerate([(23,0),(19,0),(8,3)]):
            picture,p,target=crop(fleet,folder,idx,cam)
            if not j:
                board.photo(picture,x,179,325,325)
                if target:
                    cx,cy=(np.asarray(target['center'])+.5)/1024*325+[x,179]
                    board.d.ellipse((cx-14,cy-14,cx+14,cy+14),outline=gold,width=2)
            top=571+260*j
            if p is not None:
                board.photo(p,x,top,323,171,True)
                board.word(x,top+183,f'{target["size"]:.1f} px projected',17,ink,True)
            else:board.word(x,top+76,'Outside this lens',17)
            score=read_json(folder/'summary.json')['clips'][idx]['counts']['confirmed']
            board.word(x+321,top+183,f'{score} / 15 supported',16,teal,False,'rt')
    for j,text in enumerate(('A320neo    /    Taxi    /    Camera 0    •    Circled above','A320neo    /    Climb    /    Camera 0','DA42    /    Outbound    /    Camera 3')):
        board.word(31,537+260*j,text,19,ink,True)
    board.word(31,1334,'Each inset shows 68 × 36 source pixels. Sizes use the projected 3D hull. Support counts require matching observations from two cameras.',17)
    board.save(tag+'Views')

def comparison(fields,tag=''):
    geom=read_json(out/'geometry.json')
    data=[read_json(out/str(k)/'summary.json') for k in fields]
    cols=[35,167,452,741,1044,1232,1401]
    board=Plate(1600,334+len(fields)*76)
    board.head('How much field of view is useful?','One fixed ring at +12° elevation. All cameras use the same field in each trial. Full circular angles are shown.')
    for left,h,sub in zip(cols,['Field','Two-view sky','Aircraft ≥6 px','Two-view support','Residual','Nominal','Shift only'],
        ['degrees','upper hemisphere','two lenses  /  1,546','scored frames  /  450','median  /  p95','clips  /  30','clips  /  30']):
        board.word(left,137,h,20,ink,True)
        board.word(left,166,sub,16,pale)
    for i,(a,item) in enumerate(zip(fields,data)):
        y=211+i*76
        g=geom[str(a)];size=g['totals']['aloft']
        t=item['totals'];res=item['measured_residual_deg']
        if a==190:board.d.rectangle((19,y-13,1580,y+51),'#1b3043')
        board.word(35,y+2,f'{a}°',25,ink,True)
        for x,ratio,label,color in [(167,g['sky'][1],f"{g['sky'][1]*100:.1f}%",'#87bafa'),
                 (452,size['two_6px']/size['samples'],str(size['two_6px']),'#87bafa'),
                 (741,t['confirmed']/450,str(t['confirmed']),teal)]:
            board.bar(x,y+12,155,ratio,color)
            board.word(x+171,y+3,label,20,color,True)
        board.word(1044,y+4,(f'{res[0]:.2f}°  /  {res[1]:.2f}°' if res else 'No angle'),18,ink)
        board.word(1234,y+3,len(item['alarm_nominal']),20,gold if item['alarm_nominal'] else pale,True)
        board.word(1404,y+3,len(item['alarm_shift_only']),20,gold,True)
    y=220+76*len(fields)
    board.word(34,y,'Blue measures geometric coverage before occlusion. Six pixels refers to the larger projected hull dimension, sampled once per airborne second.',17)
    board.word(34,y+30,'Green counts geometrically supported two-camera measurements on actual rendered images. Residuals use available measurements only.',17)
    board.word(34,y+60,'Nominal counts clips with any alert. Shift only counts clips with an alert after a 40 m eastward report change and no nominal alert.',17)
    board.save(tag+'Tradeoff')

def matrix(fields,tag=''):
    board=Plate(1610,261+89*len(fields))
    board.head('Where the camera pair holds the track','Geometrically supported measurements per 15 scored frames. Within each group the flight phase runs left to right.')
    for j,name in enumerate(('C172P','DA42','DA62','A320neo','B739')):
        x=148+289*j
        board.word(x,132,name,20,ink,True)
        for k,v in enumerate(('Rot','Clb','Out','Bnk','App','Taxi')):board.word(x+22+46*k,168,v,15,pale,True,'mt')
    for i,k in enumerate(fields):
        row=read_json(out/str(k)/'summary.json')['clips']
        y=202+i*89
        board.word(36,y+21,f'{k}°',24,ink,True)
        for j,v in enumerate(row):
            x=148+(j//6)*289+46*(j%6)
            n=v['counts']['confirmed']
            color=tuple(np.rint(np.array([31,49,67])+np.array([82,176,132])*n/15).astype(int))
            board.d.rectangle((x,y,x+42,y+64),color)
            board.word(x+21,y+31,n,17,'#0c1b29' if n>=7 else (ink if n else '#91a9c0'),True,'mm')
    board.word(35,207+89*len(fields),'Rot    Rotation         Clb    Climb         Out    Outbound         Bnk    Bank         App    Approach         Taxi    After runway exit          •          Zeros include blocked sightlines.',17)
    board.save(tag+'Phases')

if __name__=='__main__':
    fields=[a for a in angles if (out/str(a)/'summary.json').exists()]
    tag='' if len(fields)==len(angles) else 'Interim'
    gallery(fields if len(fields)<=5 or not tag else fields[:5],tag)
    comparison(fields,tag)
    matrix(fields,tag)
    print(tag,fields)
