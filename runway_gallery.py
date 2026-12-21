"""Label the virtual aircraft with the known simulator flight ID, after rendering."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json,sys,math,zipfile,hashlib
from sitegeo import ROOT
base=ROOT/'Results'/'Hybrid'
labels={'B739':'Boeing 737-900ER','A320neo':'Airbus A320neo','C172P':'Cessna 172P','DA42':'Diamond DA42','DA62':'Diamond DA62'}
def font(n,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf',n)
def sheet(name,indices,filename,view='Detail'):
    folder=base/name
    records=json.loads((folder/'Shots.json').read_text())
    W=1920;cw=916
    cells=[]
    for i in indices:
        r=records[i];assert r['index']==i and r['camera']['direct']
        if name=='Google':assert r['meshes']>0 and r['progress']>=99.99
        src=Image.open(folder/f"{i:02d}_{r['subject']}_{view}.png")
        h=round(src.height*cw/src.width)
        cells.append((r,src.resize((cw,h),Image.Resampling.LANCZOS)))
    height=max(im.height for _,im in cells)+113
    board=Image.new('RGB',(W,158+height*math.ceil(len(cells)/2)+66),'#0a131b')
    d=ImageDraw.Draw(board)
    for i,(r,im) in enumerate(cells):
        x=32+(i%2)*(cw+24);y=148+i//2*height
        k=r['subject']
        d.text((x,y),labels[k],font=font(30,True),fill='#f3f8fd',anchor='lt')
        f=r['field'] if view=='Detail' else 24
        note=f"{r['range_m']/1000:.2f} km   /   {f:g}°   /   +{r['after_liftoff']:.1f} s"
        d.text((x+cw,y+5),note,font=font(22),fill='#96ccbd',anchor='rt')
        board.paste(im,(x,y+54))
    d.text((32,23),'MicaPlex   /   Departures at KDAB',font=font(42,True),fill='white')
    d.text((32,85),'Virtual rooftop mast 6 m above the roof. Captions show simulator model, slant range, lens field and seconds since liftoff.',font=font(23),fill='#afc7d8')
    d.text((32,board.height-56),'Center crops of individually aimed inspection cameras. The aircraft names come from the replay timeline. Each image preserves its source attribution.',font=font(21),fill='#afc7d8')
    board.save(folder/filename)
def compose(name):
    sheet(name,[6,0,2,3,4,1],'Departures.png')
    sheet(name,[5,7,2,3,4,8],'Runway.png','Context')
if __name__=='__main__':compose(sys.argv[1])
