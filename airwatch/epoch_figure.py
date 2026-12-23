"""Draw the 1 Hz receiver and geometry comparisons directly from audited counts."""
from PIL import Image,ImageDraw
from .check_archive import METRICS,rows
from .epoch_report import OUT as BASE,audit as verify_base
from .epoch_followup import OUT as NEXT,audit as verify_next
from .response_figure import PAPER,INK,MUTED,FAINT,ACCENT,RED,font


def render():
    verify_base()
    verify_next()
    tape = {(r['profile'],r['method'],int(r['shift'])):r for r in rows(BASE/'summary.csv') if r['scope']=='kdab'}
    speed = {(r['eye'],r['method'],int(r['shift'])):r for r in rows(NEXT/'drift.csv')
             if r['phase']=='all' and r['duration']=='48' and r['condition']=='varying'}
    page = Image.new('RGB',(2800,2192),PAPER)
    d = ImageDraw.Draw(page)
    def label(x,y,s,size=20,color=INK,bold=False,anchor='lm'):
        d.text((2*x,2*y),s,font=font(size,bold),anchor=anchor,fill=color)
    def bar(x,y,w,h,color):
        if w>0:
            d.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=color)
    def rule(y):
        bar(54,y,1292,1,FAINT)
    def count(x,y,n,total,col=INK):
        label(x,y,f'{n} / {total}',22,col,True,'rm')
    def rates(a,b,y,n):
        good = int(a['signed'])+int(b['signed'])
        near = int(a['within5'])+int(b['within5'])
        false = int(a['controls'])
        assert a['controls']==b['controls']
        bar(426,y-10,340,20,'#E0E6E5')
        bar(426,y-10,round(340*good/n),20,'#93C8BB')
        bar(426,y-10,round(340*near/n),20,ACCENT)
        count(935,y,good,n)
        count(1142,y,near,n,ACCENT)
        count(1346,y,false,n//2,RED if false else INK)
    label(54,40,'KDAB    /    RECEIVER TIMING     •     1 Hz     •     SYNTHETIC EVALUATION',17,ACCENT,True)
    label(54,100,'How well can we measure a 25 m shift along the flight path?',38,INK,True)
    label(54,153,'Forward and backward trials share the same clean control. Dark green shows correct estimates within 5 m.',21,MUTED)
    rule(191)
    label(54,240,'16 s camera replays',26,INK,True)
    for x,s in ((935,'Correct sign'),(1142,'Within 5 m'),(1346,'False alerts')):
        label(x,240,s,19,MUTED,True,'rm')
    for j,(p,name) in enumerate([('cache','Position age reported'),('hidden','Same delay, age change hidden')]):
        y = 293+j*208
        label(54,y,name,21,INK,True)
        for i,(m,text) in enumerate([('step','Motion check'),('support','With image support'),('clock_guard','With clock ambiguity excluded')]):
            pos = y+48+47*i
            label(54,pos,text,21)
            rates(tape[p,m,25],tape[p,m,-25],pos,768)
    rule(701)
    label(54,744,'48 s speed-change experiment',26,INK,True)
    label(54,788,'Separate analytical tracks with a known identity and a gradually increasing delay. Both viewpoints are simulated.',19,MUTED)
    for j,(eye,title) in enumerate([('roof','MicaPlex'),('offset','Hypothetical second site')]):
        for i,(m,style) in enumerate([('fixed','fixed lag'),('drifting','drifting lag')]):
            pos = 837+46*(2*j+i)
            label(54,pos,title+'  /  '+style,20)
            rates(speed[eye,m,25],speed[eye,m,-25],pos,1280)
    rule(1017)
    label(54,1057,'Camera agreement can coexist with a bad timestamp. A discrepancy alone cannot identify spoofing or jamming.',20,INK,True)
    page.resize((1400,1096),Image.Resampling.LANCZOS).save(METRICS/'epoch_931.png')


if __name__=='__main__':
    render()
