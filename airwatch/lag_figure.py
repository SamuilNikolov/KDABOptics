"""Draw the two timing sensitivity curves directly from audited measurements."""
import argparse
from pathlib import Path
from PIL import Image,ImageDraw

from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,RED,font
from .lag_report import METRICS,audit,rows,assumptions

SERIES = (('nominal','Nominal',ACCENT),('combined','Combined errors','#4863aa'),
          ('all','All nine settings',INK),('reset6','Source change at 6 m',RED))


def paint(data):
    page = Image.new('RGB',(3360,2016),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,text,size=20,col=INK,bold=False,anchor='lm'):
        d.text((2*x,2*y),text,font=font(size,bold),anchor=anchor,fill=col)
    def line(a,b,col,width=1):
        d.line((2*a[0],2*a[1],2*b[0],2*b[1]),fill=col,width=2*width)
    def dot(x,y,col,r):
        d.ellipse((2*(x-r),2*(y-r),2*(x+r),2*(y+r)),fill=col)
    label(56,47,'KDAB    /    OPTICAL INTEGRITY',19,ACCENT,True)
    label(1624,47,'ANALYTICAL DEVELOPMENT    /    LAG 918',19,MUTED,True,'rm')
    label(54,109,'Timing can change the size of an apparent position error',45,INK,True)
    label(56,166,'Share of first estimates with the correct direction and ≤5 m error by 2 s, including all misses in the denominator.',24,MUTED)
    for x,(_,title,col) in zip([58,342,720,1109],SERIES):
        line((x,229),(x+37,229),col,4)
        dot(x+18,229,col,6)
        label(x+52,229,title,22,col,True)
    line((56,271),(1624,271),FAINT,2)
    for i,h in enumerate((0,200)):
        left = 127+828*i
        first = h//2-100
        def point(ms,y):
            return left+(ms-first)*2.14,745-3.6*y
        label(left-71,322,('No change in report age','Report becomes 200 ms older')[i],29,INK,True)
        tick = point(h,0)[0]
        d.rectangle((2*tick-5,762,2*tick+5,1490),fill='#dbbb67')
        label(tick,361,'True change',17,'#755015',True,'mm')
        for v in range(0,101,20):
            a,b = point(first,v),point(first+300,v)
            line(a,b,FAINT,1 if v else 2)
            label(a[0]-15,a[1],str(v)+'%',19,MUTED,False,'rm')
        for x in range(first,first+301,50):
            label(point(x,0)[0],775,str(x),20,INK if x==h else MUTED,x==h,'mm')
        label(left+321,822,'Assumed increase in report age (ms)',21,MUTED,False,'mm')
        for p,_,col in SERIES:
            pts = []
            for ms in assumptions(h):
                subset = [r for r in data if int(r['assumed_ms'])==ms and int(r['delay_ms'])==h
                          and (p=='all' or p==r['profile'])]
                n = sum(int(r['stations']) for r in subset)
                if n!=(24480 if p=='all' else 2720):
                    raise ValueError('missing stations')
                y = sum(int(r['accurate']) for r in subset)*100/n
                pts.append((*point(ms,y),y,ms))
            for a,b in zip(pts,pts[1:]):
                line(a[:2],b[:2],col,4 if p=='all' else 3)
            for x,y,v,ms in pts:
                dot(x,y,PAPER,7)
                dot(x,y,col,5)
                if p=='all' and ms in (0,200):
                    label(x,y+28,f'{v:.1f}%',20,col,True,'mm')
    line((56,864),(1624,864),FAINT,2)
    label(56,904,'Each point combines 25 m and 50 m lateral and vertical changes across 680 simulated stations.',22,INK,True)
    label(56,944,'The same stations recur across settings. The adjustment needs independent timing information. It leaves every alert time unchanged.',20,MUTED)
    label(56,977,'Only the plotted points were tested. Lines connect them for readability. The simulation assumes a continuous optical track.',20,MUTED)
    return page.resize((1680,1008),Image.Resampling.LANCZOS)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    a = p.parse_args()
    folder = METRICS/'lag_918'
    audit(folder)
    image = paint(rows(folder/'summary.csv'))
    with a.path.open('xb') as f:
        image.save(f,'PNG')
