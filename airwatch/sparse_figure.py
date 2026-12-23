"""One-hertz timing and displacement outcomes from the archived paired trials."""
from PIL import Image,ImageDraw

from .check_archive import METRICS,rows
from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,RED,font
from .sparse_report import OUT as FIRST,audit as verify_first
from .sparse_boundary_report import OUT as LAST,audit as verify_last


def render():
    verify_first()
    verify_last()
    trial = {(r['profile'],r['case'],r['method']):r for r in rows(FIRST/'summary.csv')
             if r['group']=='kdab' and r['split']=='replay'}
    followup = {(r['profile'],r['case'],r['method']):r for r in rows(LAST/'summary.csv')}
    page = Image.new('RGB',(2800,2050),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,s,size=20,color=INK,bold=False,anchor='lm'):
        d.text((2*x,2*y),s,font=font(size,bold),anchor=anchor,fill=color)
    def bar(x,y,w,h,color):
        if w>0:
            d.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=color)
    def rule(y):
        bar(52,y,1296,1,FAINT)
    def meter(x,y,count,w=270,col=ACCENT):
        bar(x,y-8,w,16,'#e0e7e4')
        bar(x,y-8,round(w*count/192),16,col)
        label(x+w+60,y,str(count),22,col,True,'rm')
    blue = '#235789'
    label(52,40,'KDAB    /    1 Hz     •     SYNTHETIC REPLAYS     •     192 TRIALS PER CONDITION',17,ACCENT,True)
    label(52,99,'Can the camera distinguish a 25 m shift from delayed data?',39,INK,True)
    label(52,151,'Each comparison reuses 24 simulated clips with eight delivery histories. Positions become 0.5 s older at onset.',21,MUTED)
    rule(191)
    label(52,235,'Across the view',26,INK,True)
    label(654,235,'Estimates within 5 m',19,MUTED,True,'mm')
    label(1128,235,'Median error',19,MUTED,True,'rm')
    label(1344,235,'Median delay',19,MUTED,True,'rm')
    for i,(m,title) in enumerate([('last','Original estimate'),('pair','Mean of two reports'),('center','Two reports, adjusted for age'),('rolling','With a four-report update')]):
        r = trial['late','side25',m]
        y = 288+i*51
        label(52,y,title,21)
        meter(445,y,int(r['within5m']),427,MUTED if i<2 else ACCENT)
        label(1128,y,f"{float(r['error_m_p50']):.2f} m",22,INK,True,'rm')
        label(1344,y,f"{float(r['delay_s_p50']):.2f} s",22,INK,True,'rm')
    label(52,489,'Medians cover verified alerts only. The later update retains the first adjusted estimate when no refinement arrives.',18,MUTED)
    rule(525)
    label(52,568,'Along the flight path',26,INK,True)
    label(52,609,'Correctly signed indications. The bottom two rows also require supporting movement in the image on a separate replay set.',19,MUTED)
    for x,title in [(576,'Forward'),(952,'Backward'),(1344,'False alerts')]:
        label(x,657,title,18,MUTED,True,'rm' if x==1344 else 'mm')
    for i,(source,method,p,title) in enumerate([
        (trial,'bounded','late','Motion, 600 ms age allowance'),
        (trial,'bounded','late100','Motion, 100 ms source timing'),
        (followup,'boundary','late100','Joint, 100 ms source timing'),
        (followup,'boundary','wrong100','Joint, falsely claimed 100 ms')]):
        y = 708+i*54
        r = source[p,'forward25',method]
        s = source[p,'back25',method]
        label(52,y,title,21)
        meter(445,y,int(r['correct']),265,blue)
        meter(824,y,int(s['correct']),265,blue)
        count = int(r['clean'] if source is trial else r['controls'])
        label(1344,y,str(count),23,RED if count else ACCENT,True,'rm')
    rule(921)
    label(52,958,'A 100 ms source time means an independently preserved measurement interval. Faster polling cannot supply it.',19,INK,True)
    label(52,993,'False alerts count unchanged controls once. A discrepancy cannot establish the cause of the disagreement.',18,MUTED)
    page.resize((1400,1025),Image.Resampling.LANCZOS).save(METRICS/'sparse_928.png')


if __name__=='__main__':
    render()
