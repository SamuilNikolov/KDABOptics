"""Synthetic research fleet livery, in centimeters on the body models.
Draw two distinct broadside texture regions to keep the type readable on both
sides. These are artwork for the testbed, not scans of an operator's paint.
The source aircraft and their textures are kept intact.
"""
from sitegeo import ROOT,np,save_json
from PIL import Image,ImageDraw,ImageFont
import hashlib

root=ROOT/'SourceAssets/Academy'
navy=(10,38,81,255)
blue=(24,80,132,255)
gold=(250,187,35,255)
white=(243,246,248,255)
# Lettering center x, baseline height, vertical stabilizer insignia center, paint split
styles={'C172P':(119,110,340,196,86),'DA42':(166,127,364,188,102),'DA62':(176,148,390,207,124)}
def broadside(key,side):
    # +X aft, +Z up, P.y positive in UE on the port side.
    x0,z0,cx,cz,sill=styles[key]
    scale=4
    im=Image.new('RGBA',(2048,1024),(242,246,250,0))
    d=ImageDraw.Draw(im)
    def xy(x,z):return (round((x+50)*scale),round((284-z)*scale))
    def poly(color,*points):d.polygon([xy(x,z) for x,z in points],fill=color)
    def text(x,z,width,height,word,color,face='arialbd'):
        font=ImageFont.truetype('C:/Windows/Fonts/'+face+'.ttf',155)
        a,b,c,e=font.getbbox(word)
        mask=Image.new('L',(c-a,e-b))
        ImageDraw.Draw(mask).text((-a,-b),word,font=font,fill=255)
        mask=mask.resize((round(width*scale),round(height*scale)),Image.Resampling.LANCZOS)
        if side:mask=mask.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px,py=xy(x,z)
        im.paste(color,(px-mask.width//2,py-mask.height//2,px-mask.width//2+mask.width,py-mask.height//2+mask.height),mask)
    # Accent streamers rise from beneath the inscription toward the tail.
    for col in range(im.width):
        x=col/scale-50
        if x< -45:continue
        a=round(255*min(1,(x+45)/60))
        kick=max(0,(x-180)/200)
        base=sill+5*(1-x/225)+74*kick*kick
        for z,color in [(44,navy),(base-10,blue),(base-6,white),(base-5,gold),(base-2,navy),(base,white)]:
            d.line((col,0,col,xy(0,z)[1]),fill=(*color[:3],a))
    # A dark fin and a sharp gold leading streamer. Original wing icon.
    tail={'C172P':219,'DA42':252,'DA62':266}[key]
    poly(navy,(tail,sill+12),(tail+56,sill+26),(tail+122,285),(465,285),(465,50),(tail+116,sill+15))
    poly(gold,(tail-12,sill+10),(tail+42,sill+23),(tail+123,285),(tail+136,285),(tail+52,sill+23))
    poly(blue,(cx+15,cz-25),(cx+58,cz+18),(cx+82,cz+56),(cx+55,cz-11))
    for dy,length in [(-7,32),(2,39),(11,47)]:
        poly(gold,(cx-23,cz+dy-4),(cx-7,cz+dy-1),(cx+length-9,cz+dy+10),(cx+length-15,cz+dy+2),(cx-9,cz+dy-7))
    poly(white,(cx-30,cz-3),(cx-21,cz+5),(cx-8,cz+5),(cx-20,cz-6),(cx-5,cz-22),(cx-23,cz-12),(cx-24,cz-3))
    text(x0,z0,144 if key=='DA42' else 150,16,'EMBRY-RIDDLE',navy)
    text(x0,z0-13,115,5,'A E R O N A U T I C A L   U N I V E R S I T Y',navy)
    # Discrete synthetic fleet IDs, not real aircraft registrations.
    identifier='LAB 0'+str(list(styles).index(key)+1)
    text(cx+2,cz-32,42,9,identifier,white)
    return im

if __name__=='__main__':
    root.mkdir(parents=True,exist_ok=True)
    files={}
    for key in styles:
        tex=Image.new('RGBA',(2048,2048))
        for side in (0,1):tex.paste(broadside(key,side),(0,1024*side))
        file=root/('Trim_'+key+'.png')
        tex.save(file)
        digest=hashlib.sha256(file.read_bytes()).hexdigest()
        files[key]=dict(file=file.name,sha256=digest)
    save_json(root/'manifest.json',files)
