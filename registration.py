"""Compare two geotransforms to runway ground control in the original USGS image."""
from sitegeo import *
from PIL import Image,ImageDraw
import cv2
dem=Image.open(ROOT/'Data/USGS/KDAB_3DEP_513.tif')
sx,sy,_=dem.tag_v2[33550]
_,_,_,west,north,_=dem.tag_v2[33922]
extent=[west,north-dem.height*sy,west+dem.width*sx,north]
requested=read_json('Data/USGS/provenance.json')['bbox_wgs84']
def xy(ll,rect):
    west,south,east,north=rect
    return ((np.array(ll)[...,:2]-[west,north])/[east-west,south-north])*4096-.5
def check():
    source=Image.open(ROOT/'Data/USGS/KDAB_USGS_Ortho_4096.png').convert('RGB')
    board=Image.new('RGB',(1200,840))
    data=[]
    for i,box in enumerate([requested,extent]):
        screen=source.copy()
        draw=ImageDraw.Draw(screen)
        coords=[]
        for name,(p,v,length) in runways.items():
            q=p+v*length
            u,t=xy(llh(np.array([p,q])),box)
            draw.line([tuple(u),tuple(t)],fill=(255,40,10),width=1)
            coords.extend(xy(llh(np.array([p,q])),extent))
            for x,y in (u,t):draw.ellipse((x-3,y-3,x+3,y+3),outline=(255,210,30))
            # A robust, independent centre marking check using white axial dashes.
            rgb=np.asarray(source)
            offset=np.arange(-45.,45.05,.25)
            path=p[None,:]+np.arange(.18*length,.82*length,2)[:,None]*v
            sample=path[:,None,:]+offset[None,:,None]*[-v[1],v[0],0]
            uv=xy(llh(sample.reshape(-1,3)),box).astype('f').reshape(len(path),-1,2)
            prof=cv2.remap(rgb,uv,None,cv2.INTER_LINEAR).mean(axis=2)
            # Compare the two bright edge stripes to isolate their midpoint independently of centre markings.
            w=22.86 if name=='07L' else 7.62
            bright=np.percentile(prof,60,axis=0)
            def peak(s):
                m=np.where(abs(offset-s)<3)[0]
                return float(offset[m[bright[m].argmax()]])
            marks=[peak(-w),peak(w)]
            data.append(dict(transform=['requested','geotiff'][i],runway=name,edge_peak_offset_m=marks,center_brightness=float(bright[len(offset)//2]),peak_brightness=float(bright.max())))
        x,y=xy(roof_xy,box)
        draw.line((x-6,y,x+6,y),fill='yellow');draw.line((x,y-6,x,y+6),fill='yellow')
        coords.append(xy(roof_xy,extent))
        for j,(x,y) in enumerate(coords):
            b=screen.crop((round(x)-80,round(y)-140,round(x)+80,round(y)+140))
            board.paste(b.resize((240,420)),(j*240,i*420))
    board.save(ROOT/'Results/Georegistration.png')
    save_json('Results/georegistration.json',dict(requested=requested,actual=extent,profiles=data))
    print(extent,data)
if __name__=='__main__':check()
