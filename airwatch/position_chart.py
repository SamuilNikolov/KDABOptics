"""Render two distinct development comparisons from verified offline tables."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .check_archive import METRICS, rows
from .check_cadence import verify as verify_cadence
from .check_height import verify as verify_height


def chart(output, regular="segoeui.ttf", bold="segoeuib.ttf"):
    verify_cadence()
    verify_height()
    cadence = {r['case']:r for r in rows(METRICS/'cadence_836'/'summary.csv')
               if r['scope']=='all' and r['hz']==r['setting']=='5'}
    height = {(r['case'],r['arm']):r for r in rows(METRICS/'height_851'/'summary.csv')
              if r['scope']=='all' and r['duration']=='30' and float(r['sigma'])==3}
    paper,ink,muted = '#f6f8f9','#102537','#42596b'
    teal,rust,track = '#007d73','#ba4628','#e1e8ec'
    im = Image.new('RGB',(2880,1960),paper)
    draw = ImageDraw.Draw(im)

    def label(x,y,value,size=22,color=ink,heavy=False,anchor='lm'):
        font = ImageFont.truetype(str(bold if heavy else regular),size*2)
        draw.text((2*x,2*y),value,font=font,fill=color,anchor=anchor)

    def box(x,y,w,h,color):
        draw.rectangle((2*x,2*y,2*(x+w)-1,2*(y+h)-1),fill=color)

    def bar(x,y,w,n,total,color):
        box(x,y-8,w,16,track)
        if n:
            box(x,y-8,round(w*n/total),16,color)

    box(0,0,1440,116,ink)
    label(55,37,'KDAB   /   MICAPLEX                                      SINGLE-CAMERA DEVELOPMENT TESTS',18,'#8eddd4',True)
    label(53,79,'Which position errors did the camera detect?',37,'white',True)
    label(55,158,'01    Synthetic runway video',28,ink,True)
    label(55,196,'24 clips  ×  12 report noise draws per case     /     5 reports per second     /     9-second changes',21,muted)
    for x,t,anchor in [(55,'Reported change','lm'),(415,'Optical alerts','lm'),(1090,'Trials','rm'),(1377,'Median delay','rm')]:
        label(x,249,t,20,muted,True,anchor)
    tests = [('side25','25 m sideways'),('side10','10 m sideways'),('up10','10 m vertically'),
             ('drift2','2 m/s sideways drift'),('radial150','150 m along the sightline'),
             ('noisy','No change beyond noise')]
    for i,(key,name) in enumerate(tests):
        y = 297+44*i
        row = cadence[key]
        n,total = int(row['alert_s_n']),int(row['windows'])
        label(55,y,name)
        bar(415,y,525,n,total,teal)
        label(1090,y,f'{n} / {total}',22,ink,True,'rm')
        label(1377,y,f"{float(row['alert_s_p50']):.2f} s" if n else '—',22,ink,False,'rm')
    label(55,566,'Delays include only alerts. A change directly toward or away from the camera can leave the bearing unchanged.',20,muted)
    box(55,604,1322,2,'#ccd7dd')
    label(55,650,'02    Can sideways drift be mistaken for a height error?',28,ink,True)
    label(55,691,'Analytical sightlines    /    320 simulated tracks per case    /    30-second windows    /    3 m report noise',21,muted)
    label(55,751,'Assumed motion of the error',20,muted,True)
    label(415,751,'False height signs under drift',20,rust,True)
    label(942,751,'Correct signs for 10 m height alone',20,teal,True)
    for i,(arm,name) in enumerate([('constant','Fixed offset'),('selected','Automatic selection'),('horizontal','Allows horizontal drift')]):
        y = 802+i*47
        label(55,y,name)
        for x,case,key,color in [(415,'drift2','alerts',rust),(942,'up10','paired',teal)]:
            row = height[case,arm]
            n,total = int(row[key]),int(row['windows'])
            bar(x,y,288,n,total,color)
            label(x+435,y,f'{n} / {total}',22,ink,True,'rm')
    label(55,949,'The drift test has no height change. A correct sign requires a quiet matched control. Neither study uses field data.',20,muted)
    im.resize((1440,980),Image.Resampling.LANCZOS).save(output)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--regular',default='segoeui.ttf')
    parser.add_argument('--bold',default='segoeuib.ttf')
    opt = parser.parse_args()
    chart(opt.output,opt.regular,opt.bold)
