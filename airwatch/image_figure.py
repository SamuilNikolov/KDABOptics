"""Recreate the 25 m optical evidence figure from the public aggregate table."""
import csv

from PIL import Image,ImageDraw

from .check_archive import METRICS
from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,RED,font

ROOT = METRICS/'latency936'
LABELS = [('original','No independent timestamp'),('precise','Independent, 20 ms noise'),
          ('moderate','Independent, 75 ms noise'),('sparse','Half of matches removed'),
          ('shared','Same compromised cache')]


def table():
    with (ROOT/'validation16.csv').open(encoding='utf8') as src:
        data = list(csv.DictReader(src))
    lookup = {(r['profile'],r['method'],int(r['size'])):r for r in data}
    if len(lookup)!=len(data) or len(data)!=60:
        raise ValueError('expected 60 unique cells')
    for (p,m,s),r in lookup.items():
        if (int(r['controls'])!=384 or int(r['shifted'])!=768 or
                not 0<=int(r['control'])<=384 or not 0<=int(r['matched'])<=768 or
                not 0<=int(r['selective5'])<=int(r['within5'])<=int(r['correct'])<=768 or
                not int(r['selective5'])<=int(r['selective'])<=768-int(r['matched'])):
            raise ValueError('invalid trial counts')
        gain = int(r['selective5'])-int(lookup[p,'level',s]['selective5'])
        if abs(float(r['delta_vs_level_pp'])-100.*gain/768.)>.000051:
            raise ValueError('wrong paired difference')
    return lookup


def render():
    data = table()
    page = Image.new('RGB',(2720,2000),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,value,size=20,col=INK,bold=False,align='lm'):
        d.text((2*x,2*y),str(value),font=font(size,bold),anchor=align,fill=col)
    def bar(x,y,w,h,col):
        if w>0:
            d.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=col)
    label(52,40,'KDAB    /    CAMERA CORROBORATION     •     1 Hz     •     SIMULATED TRACKS',17,ACCENT,True)
    label(52,98,'Does the camera distinguish a 25 m displacement?',39,INK,True)
    label(52,155,'Keep the feed fixed. Move the optical bearings to follow the reported shift and test whether the alert disappears.',20,MUTED)
    bar(52,192,1256,1,FAINT)
    label(52,230,'Position timing',19,MUTED,True)
    label(408,230,'Camera rule',19,MUTED,True)
    for x,s in [(917,'Within 5 m'),(1110,'Selective'),(1308,'False alerts')]:
        label(x,230,s,19,MUTED,True,'rm')
    for j,(key,name) in enumerate(LABELS):
        top = 289+112*j
        label(52,top+22,name,21,INK,True)
        for i,(rule,title) in enumerate([('level','Level'),('scaled','Scaled')]):
            row = data[key,rule,25]
            y = top+i*44
            label(408,y,title,20)
            a,b,c = (int(row[k]) for k in ('within5','selective5','control'))
            bar(515,y-8,245,16,'#E2E7E6')
            bar(515,y-8,round(245*a/768),16,'#8DC6B8')
            bar(515,y-8,round(245*b/768),16,ACCENT)
            for x,n,total,col in [(917,a,768,INK),(1110,b,768,ACCENT),(1308,c,384,RED if c else INK)]:
                label(x,y,f'{n} / {total}',21,col,True,'rm')
        bar(52,top+78,1256,1,FAINT)
    label(52,858,'Selective estimates',22,ACCENT,True)
    label(52,902,'Dark green counts estimates within 5 m that went quiet when the camera bearings moved with the feed.',20,MUTED)
    label(52,938,'False alerts use separate zero-shift controls. A hidden timing error can persist in both camera replays.',20,MUTED)
    page.resize((1360,1000),Image.Resampling.LANCZOS).save(ROOT/'optical.png')


if __name__=='__main__':
    render()
