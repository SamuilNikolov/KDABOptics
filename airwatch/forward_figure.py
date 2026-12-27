"""Draw the three predeclared velocity comparisons from the public CSV using Pillow."""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import forward_check as check

NAMES = dict(large_bias='Persistent speed error',step='New API delay',drift='Growing speed error')
PALETTE = (('raw','Raw','#596e86'),('combined','Always combine','#287ba0'),
           ('cautious','Cautious','#02745a'))


def font(size,bold):
    files = ('segoeuib.ttf','DejaVuSans-Bold.ttf','Arial Bold.ttf') if bold else (
        'segoeui.ttf','DejaVuSans.ttf','Arial.ttf')
    for file in files:
        try:
            return ImageFont.truetype(file,2*size)
        except OSError:
            pass
    raise RuntimeError('install Segoe UI, DejaVu Sans or Arial for this figure')


def figure(data,start=check.CONFIRM):
    if not any(k[0]==start for k in data):
        raise ValueError('requested window not present')
    bg,ink,muted,rule = '#ffffff','#132e43','#516979','#d9e4ea'
    canvas = Image.new('RGB',(2400,1500),bg)
    draw = ImageDraw.Draw(canvas)
    fonts = {}
    def label(x,y,string,size=16,color=ink,bold=False,anchor='lm'):
        if (size,bold) not in fonts:
            fonts[size,bold] = font(size,bold)
        box = draw.textbbox((2*x,2*y),string,font=fonts[size,bold],anchor=anchor)
        if min(box[:2])<0 or box[2]>canvas.width or box[3]>canvas.height:
            raise ValueError('figure overflow')
        draw.text((2*x,2*y),string,font=fonts[size,bold],fill=color,anchor=anchor)
    def line(x,y,x2,y2,color=rule):
        draw.line((2*x,2*y,2*x2,2*y2),fill=color,width=2)
    def row(case,method):
        return data[start,case,'all',method,3.5]
    def rate(v):
        return 100*v['accurate']/v['n']
    limit = max(10,10*math.ceil(max(rate(row(c,m)) for c in NAMES for m,_,_ in PALETTE)/10))
    ref = row('step','raw')
    phase = 'CONFIRMATION' if start else 'EXPLORATORY'
    label(36,35,'KDAB    /    1 Hz    /    '+phase,16,'#02745a',True)
    label(36,79,'How often was the displacement within 5 m?',34,ink,True)
    label(36,121,f"At +3.5 s after the first response  ·  {ref['n']:,} shifted histories per condition  ·  Misses included",19,muted)
    line(36,155,1164,155)
    left,width = 420,365
    for j in range(5):
        x = left+width*j/4
        label(x,184,f'{limit*j/4:g}%',15,muted,anchor='mm')
        line(x,207,x,630)
    label(36,184,'Condition',16,ink,True)
    label(245,184,'Estimate',16,ink,True)
    label(914,184,'Cautious gain ± SE (pp)',16,ink,True)
    for i,(c,name) in enumerate(NAMES.items()):
        y = 271+149*i
        v = row(c,'cautious')
        label(36,y-13,name,17,ink,True)
        label(36,y+15,f"{v['false']:,} / {v['controls']:,} false",15,muted)
        for j,(m,desc,color) in enumerate(PALETTE):
            py = y+35*(j-1)
            label(245,py,desc,17,color,m=='cautious')
            value = rate(row(c,m))
            end = left+width*value/limit
            if value:
                draw.rectangle((2*left,2*py-17,2*end,2*py+17),fill=color)
            label(881,py,f'{value:.2f}%',17,color,True,'rm')
        for j,(prefix,desc) in enumerate((('','vs raw'),('combined_','vs combined'))):
            label(914,y+31*j-16,desc,15,muted)
            text = f"{v[prefix+'pp']:+.2f} ± {v[prefix+'se_pp']:.2f}"
            label(1164,y+31*j-16,text,16,ink,True,'rm')
        line(36,y+74,1164,y+74)
    label(36,678,'A success requires correct timing, association and direction, plus a quiet paired control.',17,ink)
    label(36,712,'False counts are unshifted responses shared by all methods. SE uses complete timing blocks on ten synthetic views.',16,muted)
    return canvas


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('table',type=Path)
    p.add_argument('image',type=Path)
    p.add_argument('--exploratory',action='store_true')
    a = p.parse_args()
    plot = figure(check.read(a.table),0 if a.exploratory else check.CONFIRM)
    with a.image.open('xb') as f:
        plot.save(f,format='PNG')
