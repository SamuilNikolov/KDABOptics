"""Local full-frame comparisons with intact original credits and switchable variants."""
from night_report import ROOT,OUT,read,write
import numpy as np
from PIL import Image

def gallery():
    blocks=[]
    def series(label,shot,eye,tags):
        if not all(read(ROOT/t/'state.json',{}).get('stage')=='complete' for t,_ in tags):return
        key='pair'+str(len(blocks))
        radios=[];figures=[];css=[]
        for i,(tag,name) in enumerate(tags):
            folder=ROOT/tag/shot
            trial=read(folder/'trial.json')
            cam=trial['lenses'][f'cam{eye}']
            if not i:ref=cam
            for k in ['enu','forward','right','fov','f_px','height','ev']:
                assert np.allclose(ref[k],cam[k],rtol=0,atol=.00001)
            img=folder/f'Camera{eye}.png'
            with Image.open(img) as source:
                assert source.width==1280 and source.height>720
                source.verify()
            uri='../'+img.relative_to(ROOT).as_posix()
            item=key+'v'+str(i)
            mark='checked' if not i else ''
            radios.append(f'<input type=radio name="{key}" id="{item}" {mark}><label for="{item}">{name}</label>')
            figures.append(f'<a class="{item}" href="{uri}"><img alt="{label} / {name}" src="{uri}"></a>')
            css.append(f'#{item}:checked ~ .{item}{{display:block}}')
        blocks.append(f'<section><style>{"".join(css)}</style><h2>{label} · {ref["fov"]}°</h2>{"".join(radios+figures)}</section>')
    for hour,when in [(1500,'15:00'),(2050,'20:30')]:
        for eye in (1,0):
            series('Ground detail · '+when+' UTC','00_B739_rotate',eye,[(f'G3_grain{i}_{hour}',t) for i,t in enumerate(['Baseline','0.70','1.35'])])
            series('Canopy · '+when+' UTC','00_B739_rotate',eye,[(f'Q3_sprout{i}_{hour}',t) for i,t in enumerate(['Baseline','Outer shoots'])])
    if blocks:
        film='<p><a href="Field.mp4">Watch the passes</a> · <a href="Field_chapters.csv">Chapter settings and frame times</a></p>' if (OUT/'Field.mp4').exists() else ''
        write(OUT/'Site.html','''<!doctype html><html lang="en"><meta charset=utf-8><title>KDAB · Field comparison</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{background:#10181d;color:white;font:16px/1.5 system-ui;max-width:1280px;margin:auto;padding:2vw}
a{color:#7ddbcc}section a{display:none;margin-top:14px}img{width:100%}label{cursor:pointer;padding:.5em;margin-right:.6em}
input{accent-color:#7ddbcc}input:checked+label{color:#7ddbcc}section{margin:2em auto}h2{font-size:1.15rem}</style>
<a href="index.html">Back to films</a><h1>MicaPlex · Field comparison</h1>
<p>Select a setting and use the arrow keys to switch. Open an image to inspect it at full resolution. Each group holds the lens, viewpoint and exposure fixed. Streaming detail can vary between runs.</p>'''+film+''.join(blocks)+'</html>')
    print(len(blocks),'verified groups')
if __name__=='__main__':gallery()
