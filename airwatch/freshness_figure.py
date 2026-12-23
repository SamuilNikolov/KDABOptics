"""Draw the matched 25 m comparisons from the verified development tables."""
from PIL import Image,ImageDraw

from .check_archive import rows
from .freshness_report import OUT,RATES,audit
from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,RED,font


def render():
    audit()
    index = {(r['profile'],int(r['hz']),r['method']):r for r in rows(OUT/'summary.csv')
             if r['scope']=='camera' and r['case']=='side25'}
    page = Image.new('RGB',(2800,1800),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,s,size=20,color=INK,bold=False,anchor='lm'):
        d.text((2*x,2*y),s,font=font(size,bold),anchor=anchor,fill=color)
    def bar(x,y,w,h,color):
        d.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=color)
    def heading(y,name,labels):
        label(54,y,name,24,INK,True)
        for x,s in labels:
            label(x,y,s,18,MUTED,True,'rm')
        bar(54,y+24,1292,1,FAINT)
    def ratio(r,k):
        return int(r[k])/int(r['trials'])
    label(54,42,'KDAB    /    MICAPLEX     •     SYNTHETIC CAMERA REPLAYS',17,ACCENT,True)
    label(54,99,'How much does a faster position feed help?',42,INK,True)
    label(54,154,'25 m shift across the view   /   24 clips × 8 delivery histories   /   15% simulated loss   /   0.5 s hidden age at onset',21,MUTED)
    heading(222,'Distinct fixes',[(690,'Verified by 9 s'),(890,'By 2 s'),(1102,'Within 5 m'),(1344,'Median delay')])
    for i,hz in enumerate(RATES):
        r = index['stale',hz,'continuous']
        y = 283+i*57
        label(54,y,f'{hz} Hz',23,INK,True)
        bar(188,y-10,362,20,'#dfe7e5')
        for k,col in [('verified_pair','#96c7ba'),('by2',ACCENT)]:
            bar(188,y-10,round(362*ratio(r,k)),20,col)
        for x,k in zip((690,890,1102),('verified_pair','by2','within5m')):
            label(x,y,f'{ratio(r,k):.1%}',24,ACCENT if k=='by2' else INK,True,'rm')
        label(1344,y,f"{float(r['delay_s_p50']):.2f} s",24,INK,True,'rm')
    label(54,513,'Dark green shows verified alerts within 2 s. Percentages include misses. Delay covers verified alerts only.',19,MUTED)
    heading(585,'Clean replays at 1 Hz',[(724,'At arrival'),(1000,'Timestamp only'),(1344,'With age allowance')])
    for i,(p,desc) in enumerate([('cached','1 s cache delay, intact timestamp'),('stale','0.5 s hidden age, 0.6 s allowed'),
                                  ('outside','1.4 s hidden age, 0.6 s allowed'),('wide','1.4 s hidden age, 1.5 s allowed')]):
        y = 641+i*49
        label(54,y,desc,21)
        for x,m in zip((724,1000,1344),('arrival','stamp','continuous')):
            n = index[p,1,m]['control_alert']
            label(x,y,n+' / 192',21,ACCENT if n=='0' else RED,True,'rm')
    bar(54,829,1292,1,FAINT)
    label(54,863,'Lower table counts replays with a false alert. Repeated snapshots never supply another fix. Simulated delays exclude image processing.',18,MUTED)
    page.resize((1400,900),Image.Resampling.LANCZOS).save(OUT.with_suffix('.png'))


if __name__=='__main__':
    render()
