"""Review unlabelled Unreal captures together with their recorded weather metadata."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json
root=Path(__file__).resolve().parent/'Results'/'WeatherStudio'
def sheet(eye=0):
    files=sorted(root.glob('[0-9][0-9]_*.json'))
    if not files:raise ValueError('No settled weather captures')
    n=2
    cols=2
    w=820
    height=613
    b=Image.new('RGB',(w*cols+48,158+height*((len(files)+1)//2)+32),'#0a151e')
    d=ImageDraw.Draw(b)
    def text(x,y,s,k=20,fg='#eaf1f5',bold=False):
        d.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf',k),fill=fg,anchor='lt')
    text(32,24,'MicaPlex   /   Weather and light',40,bold=True)
    text(33,87,'KDAB     •     21 June     •     Camera '+str(eye+1)+'     •     Unreal Engine     •     Same replay position and lens     •     Times in UTC',22,'#a8c1d6')
    for i,path in enumerate(files):
        rec=json.loads(path.read_text())
        m=rec['weather']
        p=m['precipitation']
        im=Image.open(path.with_suffix('.png'))
        e=im.height//2
        a=eye%3*e
        y=eye//3*e
        # Conservative horizontal crop around the horizon, no color changes.
        photo=im.crop((a+e*12//100,y+e*32//100,a+e*88//100,y+e*77//100))
        x=32+(i%cols)*w
        y=153+(i//cols)*height
        b.paste(photo.resize((792,469),Image.Resampling.LANCZOS),(x,y))
        hour=round(rec['hour']*60)
        text(x,y+491,rec['preset'].title(),28,'#89e3cb',True)
        text(x+238,y+493,f"{hour//60:02d}:{hour%60:02d} UTC    /    Sun {m['sun_elevation']:.1f}°    /    EV {rec['ev']:.1f}",23)
        text(x,y+543,f"Cloud {m['clouds']['coverage']:.2f}       Fog {m['fog_density']:.3f}       Rain {p['rain']:.2f}       Snow {p['snow']:.2f}",20,'#b4cbdd')
    b.save(root/f'Weather{eye+1}.png')
if __name__=='__main__':
    sheet(0)
    sheet(1)
