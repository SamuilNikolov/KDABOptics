"""Render the checked first camera responses as nested proportions of all trials."""
import argparse
from pathlib import Path

from PIL import Image,ImageDraw

from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,font
from .side_components import audit,rows,OUT


def panels():
    yield 'Lateral shift   /   all settings', [('all','all',size,f'{size} m') for size in (10,15,25,50)]
    yield '25 m   /   report noise', [('all',name,25,title) for name,title in (
        ('nominal','Nominal'),('quick','Fast noise'),('middle6','Moderate, 6 m'),
        ('slow','Slow, 6 m'),('switch','Scale doubles'),('reset_switch','Source + scale change'))]
    yield '25 m   /   DA42 and DA62 only', [(name+'_diamonds','all',25,title) for name,title in (
        ('WX_ReserveLight','Light rain'),('WX_Heavy','Heavy rain'),('WX_ReserveSquall','Squall'))]


def paint(data):
    index = {(r['scope'],r['profile'],int(r['size'])):r for r in data if r['association']=='ordinary'}
    page = Image.new('RGB',(3200,2300),PAPER)
    pen = ImageDraw.Draw(page)

    def label(x,y,text,px=20,color=INK,strong=False,anchor='lm',limit=None):
        face = font(px,strong)
        if limit and pen.textlength(text,font=face)>2*limit:
            raise ValueError('wide label '+text)
        pen.text((2*x,2*y),text,fill=color,font=face,anchor=anchor)

    def rect(x,y,w,h,fill):
        if w>0:
            pen.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=fill)

    label(54,39,'KDAB    /    OPTICAL INTEGRITY',18,ACCENT,True)
    label(1546,39,'SYNTHETIC CAMERA REPLAY    /    DEVELOPMENT',18,MUTED,True,'rm')
    label(52,99,'How often did the camera measure the shift?',43,INK,True,limit=1490)
    label(54,157,'Each bar includes all scheduled comparisons. The darker segments meet stricter criteria.',24,MUTED)
    colors = (ACCENT,'#5fb6bb','#efb365','#dbe2e1')
    for x,c,title in zip((54,428,810,1178),colors,('Prompt and within 5 m','Prompt, error over 5 m','Other indication','No indication')):
        rect(x,199,22,22,c)
        label(x+34,210,title,20,INK,True,limit=320)

    y = 254
    for title,group in panels():
        rect(54,y,1492,2,FAINT)
        y += 32
        label(54,y,title,21,INK,True,limit=365)
        label(498,y,'Trials',17,MUTED,True,'rm')
        for x,s in zip((540,862,1184),('0%','50%','100%')):
            label(x,y,s,17,MUTED,False,'mm')
        for x,s in zip((1360,1545),('Prompt','Within 5 m')):
            label(x,y,s,18,MUTED,True,'rm')
        for scope,profile,size,name in group:
            y += 42
            r = index[scope,profile,size]
            n,raw,prompt,accurate = (int(r[k]) for k in ('stations','raw','prompt','accurate'))
            if not 0<=accurate<=prompt<=raw<=n or not n:
                raise ValueError('inconsistent counts')
            label(54,y,name,21,limit=360)
            label(498,y,f'{n:,}',19,MUTED,False,'rm')
            edge = 540
            for q,col in zip((accurate,prompt,raw,n),colors):
                end = 540+round(644*q/n)
                rect(edge,y-12,end-edge,24,col)
                edge = end
            label(1360,y,f'{prompt/n:.1%}',21,INK,False,'rm')
            label(1545,y,f'{accurate/n:.1%}',21,ACCENT,True,'rm')
        y += 35
    rect(54,y,1492,2,FAINT)
    label(54,y+34,'Prompt requires a verified track, clean history and control, and the correct direction within two seconds.',21,limit=1492)
    label(54,y+70,'The gate uses ordinary association. A prior link can support a match. Timing excludes transport and processing.',19,MUTED,limit=1492)
    label(54,y+104,'The same 24 clips recur across conditions. Each Diamond weather row uses just four clips and multiple noise draws.',19,MUTED,limit=1492)
    return page.resize((1600,1150),Image.Resampling.LANCZOS)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    args = p.parse_args()
    audit()
    image = paint(rows(OUT/'summary.csv'))
    with args.path.open('xb') as f:
        image.save(f,'PNG')
