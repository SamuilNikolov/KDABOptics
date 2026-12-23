"""A size-by-condition figure of all scheduled station outcomes for a selected set of contrasts."""
import argparse
from functools import lru_cache
from pathlib import Path

from PIL import Image,ImageDraw,ImageFont

from .response_levels import METRICS,SIZES,load,archive

PAPER = '#f8f9f6'
INK = '#102d38'
MUTED = '#455e67'
FAINT = '#cbd5d4'
ACCENT = '#006854'
RED = '#9b4129'
PANELS = (
    ('nominal',0,'original','Original, nominal'),
    ('nominal',0,'selected','Selected, nominal'),
    ('quick',0,'selected','Fast noise'),
    ('switch',0,'selected','Scale doubles'),
    ('reset_switch',0,'selected','Source + scale change'),
    ('nominal',200,'selected','200 ms delay'),
)


@lru_cache(None)
def font(size,bold):
    for name in (('segoeuib.ttf','DejaVuSans-Bold.ttf','Arial Bold.ttf') if bold else
                 ('segoeui.ttf','DejaVuSans.ttf','Arial.ttf')):
        try:
            return ImageFont.truetype(name,size*2)
        except OSError:
            pass
    raise RuntimeError('no suitable typeface')


def paint(data,preview=False):
    page = Image.new('RGB',(3440,2232),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,value,size=20,col=INK,bold=False,anchor='lm',width=None):
        f = font(size,bold)
        if width and d.textlength(value,font=f)>2*width:
            raise ValueError('label too wide '+value)
        d.text((2*x,2*y),value,font=f,anchor=anchor,fill=col)
    def rect(x,y,w,h,col):
        d.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=col)
    lookup = {(r['family'],r['axis'],r['profile'],r['delay_ms'],
               'original' if r['method']=='angle60' else 'selected'):r for r in data}
    if len(lookup)!=144:
        raise ValueError('expected the full secondary grid')
    label(52,43,'KDAB    /    OPTICAL INTEGRITY',19,ACCENT,True)
    label(1668,43,'DEVELOPMENT PREVIEW' if preview else 'ANALYTICAL SIMULATION    /    CONFIRM 904',
          19,MUTED,True,'rm')
    label(50,106,'How often was the first measurement accurate?',46,INK,True)
    label(52,169,'Quiet controls, correct direction, ≤5 m transverse error and release within 2 s. Every scheduled station counts.',
          25,MUTED,width=1600)
    rect(52,210,1616,2,FAINT)
    for i,f in enumerate(('circuit','maneuver')):
        for j,a in enumerate(('lateral','vertical')):
            x,y = 52+838*j,251+374*i
            name = ('Airport circuits','Turning passes')[i]
            label(x,y,name+'   /   '+a+' shift',27,INK,True)
            n = lookup[f,a,'nominal',0,'selected']['stations']
            label(x+773,y,f'{n:,} stations per cell',19,MUTED,False,'rm')
            for q,size in enumerate(SIZES):
                label(x+300+105*q,y+48,str(size)+' m',19,MUTED,True,'mm')
            for v,(p,h,m,title) in enumerate(PANELS):
                row = lookup[f,a,p,h,m]
                yy = y+90+42*v
                label(x,yy,title,20,MUTED if not v else INK,v==1,width=241)
                for z,size in enumerate(SIZES):
                    xp = x+300+105*z
                    value = row[f'accurate_{size}']/n
                    high = row[f'accurate_{size}_lower']
                    tone = value*.81 if value<.60 else .69+(value-.60)*.775
                    color = tuple(round(u+tone*(w-u)) for u,w in zip((235,240,239),(0,79,74)))
                    rect(xp-50,yy-19,101,38,color)
                    dark = value>=.60
                    string = f'{value*100:.1f}'
                    if string=='100.0' and value<1.:
                        string='>99.9'
                    if string=='0.0' and value>0.:
                        string='<0.1'
                    label(xp,yy,string,20,'white' if dark else INK,True,'mm',width=86)
                    if not preview and float(high)>=.90:
                        rect(xp-34,yy+14,68,3,'#f7c557')
    rect(52,973,1616,2,FAINT)
    label(52,1009,'Cells show success percentages. Gold underlines mark a simultaneous lower bound of at least 90%.',21,INK,True,width=1600)
    label(52,1050,'Rows 2–6 use the selected policy. The first row uses Angle60. All rely on an established optical track.',20,MUTED,width=1600)
    label(52,1084,'The same stations recur across settings. A single bearing cannot measure displacement along the line of sight.',20,MUTED,width=1600)
    if preview:
        rect(52,992,1616,37,PAPER)
        label(52,1009,'Development data only. The selected rule was chosen using these stations.',21,RED,True)
    return page.resize((1720,1116),Image.Resampling.LANCZOS)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    p.add_argument('--preview',action='store_true')
    args = p.parse_args()
    data = load(True) if args.preview else archive(METRICS/'response_913.csv')
    image = paint(data,args.preview)
    with args.path.open('xb') as f:
        image.save(f,'PNG')
