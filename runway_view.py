"""Rectified USGS orthophoto in metres along the runway and to its right."""
from registration import *
def runway_frame(name):
    p,v,L=runways[name]
    return p[:2],v[:2],np.array([v[1],-v[0]]),float(L)
def rectified(name,lo,hi,y0,y1,scale=1):
    p,v,r,L=runway_frame(name)
    x,y=np.meshgrid(np.arange(lo,hi,scale),np.arange(y0,y1,scale))
    def sample(x,y):
        loc=p+v*x+r*y
        return xy(llh([*loc,0]),extent)
    corners=np.float32([[0,0],[x.shape[1],0],[x.shape[1],x.shape[0]],[0,x.shape[0]]])
    uv=np.float32([sample(lo,y0),sample(hi,y0),sample(hi,y1),sample(lo,y1)])
    rgb=np.asarray(Image.open(ROOT/'Data/USGS/KDAB_USGS_Ortho_4096.png').convert('RGB'))
    return Image.fromarray(cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(uv,corners),x.shape[::-1]))
if __name__=='__main__':
    for name,step,pix in [('07L',100,2),('07R',50,1)]:
        lo=-step*2;hi=step*(2+int(runways[name][2]/step))
        im=rectified(name,lo,hi,-step*5,step*5,pix)
        d=ImageDraw.Draw(im,'RGBA')
        for k in range(lo,hi,step):
            a=(k-lo)/pix
            d.line([a,0,a,im.height],fill=(0,0,0,60))
            d.text((a+3,5),str(k),fill='white')
        for k in range(-step*5,step*5,step//2):
            y=im.height/2+k/pix
            d.line([0,y,im.width,y],fill=(0,0,0,50))
            d.text((2,y+1),str(k),fill='white')
        im.save(ROOT/f'Results/{name}.png')
