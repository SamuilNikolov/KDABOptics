"""Generate an illustrative airline finish in the local B739 mesh coordinates.
No imported texture is edited. Model x grows toward the tail, measured in cm.
"""
from sitegeo import ROOT,np,save_json
from PIL import Image,ImageDraw,ImageFont
import hashlib
folder=ROOT/'SourceAssets/Airline'
navy=(13,32,68,255)
deep=(11,26,58,255)
red=(218,16,49,255)
scarlet=(167,15,44,255)
white=(236,239,241,255)
panel=(72,88,102,195)

def side(back):
    im=Image.new('RGBA',(4096,1024))
    d=ImageDraw.Draw(im)
    def xy(x,z):return (round((x+2200)*4096/4400),round((1280-z)*1024/1240))
    def poly(c,*pts):d.polygon([xy(*p) for p in pts],c)
    def line(c,width,*pts):d.line([xy(*p) for p in pts],c,width)
    def text(x,z,w,h,label,c,font='arialbd'):
        face=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',128)
        a,b,u,v=face.getbbox(label)
        stamp=Image.new('L',(u-a,v-b))
        ImageDraw.Draw(stamp).text((-a,-b),label,font=face,fill=255)
        stamp=stamp.resize((round(w*4096/4400),round(h*1024/1240)),Image.Resampling.LANCZOS)
        if back:stamp=stamp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px,py=xy(x,z)
        patch=Image.new('RGBA',stamp.size,c)
        patch.putalpha(stamp)
        im.alpha_composite(patch,(px-stamp.width//2,py-stamp.height//2))
    def rect(cx,cy,w,h,c,edge=None,r=0):
        d.rounded_rectangle((*xy(cx-w/2,cy+h/2),*xy(cx+w/2,cy-h/2)),r,fill=c,outline=edge,width=1)
    # Swept lower fuselage. Antialiasing and minification use engine mip maps.
    seam=[(-2180,268),(-1940,252),(-1650,240),(-1050,236),(-300,233),(250,234),
          (840,242),(1180,255),(1400,288),(1620,340),(1840,400),(2055,461),(2200,478)]
    poly(navy,(-2200,0),*seam,(2200,0))
    line((157,174,186,230),2,*seam)
    # Ports and starboard markings have separate raster regions.
    def logo(cx,z,r):
        poly(red,(cx-r,z-.46*r),(cx,z+1.14*r),(cx+r,z-.46*r),(cx,z-.07*r))
        poly(scarlet,(cx,z+1.14*r),(cx+r,z-.46*r),(cx,z-.07*r))
        poly(red,(cx-r,z-.65*r),(cx,z-.24*r),(cx+r,z-.65*r),(cx,z-1.09*r))
        poly(scarlet,(cx-r,z-.65*r),(cx,z-.24*r),(cx,z-1.09*r))
    direction=-1 if back else 1
    logo(-1203-191*direction,465,38)
    text(-1203+46*direction,466,348,57,'D E L T A',navy)
    for x in range(-1500,1270,99):
        line((135,145,153,45),1,(x,242),(x,367))
    # The fuselage UV already contains door panels, labels and exit outlines.
    # Only place the glazed peephole and shallow sill on the two main doors.
    for x,z in [(-1583,430),(1348,400)]:
        rect(x,z,13,17,(30,47,64,255),panel,6)
        rect(x,z-10,15,1,(126,149,164,154))
    for x in (-1920,-1842):rect(x,305,44,42,None,(124,145,151,137),4)
    text(-1842,306,32,10,'05',navy)
    text(1050,345,136,26,'LAB 05',navy)
    text(1050,315,108,11,'737  900ER',navy)
    for i in range(7):rect(1228,360-4*i,52,2,red)
    rect(1214,354,24,15,navy)
    # Tail. The wedge continues down the curved base into the aft body.
    poly(navy,(705,562),(1070,545),(1445,516),(1625,490),(1800,456),(1980,413),
        (2200,406),(2200,1280),(730,1280))
    poly(scarlet,(1100,491),(2180,1258),(2220,1110),(2210,745),(1550,564))
    poly(red,(1100,491),(2180,1258),(2210,1168),(1840,748))
    poly(deep,(1080,481),(1840,748),(2200,830),(2200,800),(1820,708))
    poly(red,(1190,495),(1835,713),(2190,794),(2190,640),(1850,611))
    line((130,143,156,135),2,(1830,537),(1988,1201))
    for z in [670,855,1035]:
        line((130,143,156,111),2,(1865+.23*(z-670),z),(2160,z-5))
    text(1960,1180,61,21,'05',white)
    return im

def make():
    folder.mkdir(parents=True,exist_ok=True)
    atlas=Image.new('RGBA',(4096,2048))
    for side_id in (0,1):atlas.paste(side(side_id),(0,1024*side_id))
    path=folder/'JetResearch.png'
    atlas.save(path)
    info=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        notice='Synthetic Delta-inspired paint for the B739 research proxy. Fictional test marking LAB 05. No claim of airline approval or a particular real flight.')
    save_json(folder/'manifest.json',info)
if __name__=='__main__':make()
