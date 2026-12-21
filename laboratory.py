"""Illustrative facade and equipment. Keep the existing laser-constrained shell."""
import numpy as np,cv2
from PIL import ImageDraw,ImageFont,Image

def facade(mesh,stock,P):
    atlas=np.vstack((stock,np.zeros_like(stock)))
    rng=np.random.default_rng(427)
    # 8 synthetic glazing variants for view-independent color and texture.
    for j in range(8):
        x=j%4*512
        y=2048+j//4*512
        panel=atlas[y:y+512,x:x+512]
        a,b=np.ogrid[:512,:512]
        gradient=31*(1-a/512)+6*np.cos((a-220)*.019)
        noise=cv2.resize(rng.normal(0,3,(4,11)),(512,512),interpolation=cv2.INTER_CUBIC)
        edge=np.minimum(np.minimum(a,511-a),np.minimum(b,511-b))
        light=(gradient+noise-14*np.exp(-edge/11)+rng.uniform(-5,5))
        panel[:]=np.clip([85,62,43]+light[:,:,None],15,170)
        if j in (2,4,7):
            blind=rng.integers(38,300)
            panel[:blind]=np.clip(panel[:blind].astype(int)+16,0,210)
            panel[:blind:6]+=5
            panel[blind:blind+5]=[102,97,90]
        panel[330:336]=[54,49,43]
        panel[330:332]=[111,102,94]
        panel[337:]=np.clip(panel[337:].astype(int)-10,6,190)
        panel[:,148:153]=[65,57,53]
        panel[:,148:150]=[105,98,87]
        P['glass'+str(j)]=(x+3,y+3,506,506)
    for j,col in enumerate(([127,115,100],[60,49,42],[209,211,210],[194,184,166],[168,169,167],[35,151,227],[94,64,34],[43,40,38])):
        left=256*j
        stock=atlas[3072:3328,left:left+256]
        shading=rng.normal(0,1.4,(256,256))
        shading[:18]-=12
        shading[-12:]-=8
        if j==3:shading[::41]-=33
        stock[:]=np.clip(col+shading[:,:,None],0,240)
        P['frame'+str(j)]=(left+3,3075,250,250)
    # Lettering is deliberately generic. No institutional insignia or affiliation.
    def panel(y,h,words,font,size,name):
        im=Image.new('RGB',(2048,h),(21,47,78))
        ink=ImageDraw.Draw(im)
        f=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',size)
        ink.text((1024,h//2-9),words,fill='#f4f5eb',font=f,anchor='mm')
        ink.rectangle((0,h-27,2048,h-11),fill='#eebd43')
        atlas[y:y+h]=np.asarray(im)[:,:,::-1]
        P[name]=(4,y+4,2040,h-8)
    panel(3328,384,'M I C A P L E X','arialbd',254,'lab')
    panel(3712,384,'R E S E A R C H    P A R K','arial',147,'park')
    def box(x0,x1,y0,y1,z0,z1,j,side=None):
        assert x1>x0 and y1>y0 and z1>z0
        mesh.block(x0,x1,y0,y1,z0,z1,P['frame'+str(j)],P['frame'+str(j if side is None else side)])
    def sheet(x0,x1,y,z0,z1,key,s=1):
        l,r=(x0,x1) if s==1 else (x1,x0)
        a,b,w,h=P[key]
        mesh.quad((l,y,z1),(r,y,z1),(r,y,z0),(l,y,z0),(a+w,b,-w,h))
    levels=[(-.99,2.68),(3.58,6.83),(7.67,10.54)]
    for left,right,t,u in [(-10.,22.3,-1.65,34.2),(22.3,48.,-3.2,35.35),(48.,63.3,-3.2,35.35)]:
        for y,s in [(t,1),(u,-1)]:
            def layer(l,r,h,k,d0,d1,m):
                z,w=sorted((y-s*d0,y-s*d1))
                box(l,r,z,w,h,k,m)
            lanes=np.linspace(left+.34,right-.34,round((right-left)/3.)+1)
            for lo,hi in zip(lanes,lanes[1:]):
                mid=(lo+hi)*.5
                for level,(base,head) in enumerate(levels):
                    sheet(lo,hi,y-s*.025,base,head,'glass'+str(rng.integers(8)),s)
                    layer(mid-.028,mid+.028,base,head,.026,.093,0)
                    layer(lo,hi,head-.765,head-.713,.028,.108,0)
                    layer(lo,hi,base,base+.075,.028,.174,4)
                    layer(lo,hi,head,head+.11,.03,.182,1)
                    if (level>0 and s>0) or (level>0 and s<0 and lo<10):
                        layer(lo-.03,hi+.03,head+.14,head+.208,.09,.56,2)
                        layer(lo,hi,head+.078,head+.14,.47,.553,0)
                        for c in (lo+.39,hi-.39):
                            layer(c-.046,c+.046,head-.11,head+.14,.041,.475,1)
                if s<0:layer(lo-.076,lo+.076,-1.1,10.6,.01,.22,3)
                for h,k in [(2.83,3.54),(7.06,7.65),(10.81,11.14)]:
                    layer(lo+.018,hi-.018,h,k,.032,.096,3 if h<10 else 6)
    # Accent fascia on the entry canopy and freestanding sign atop its centre.
    box(9.255,18.945,-7.127,-6.89,2.72,3.14,0,6)
    box(9.25,18.95,-7.132,-7.126,2.771,2.82,5)
    box(11.55,16.65,-6.92,-6.65,3.06,3.34,1)
    box(11.36,16.84,-7.14,-6.89,3.15,4.18,0,6)
    sheet(11.415,16.785,-7.153,3.17,4.155,'lab')
    box(25.02,31.02,-3.427,-3.267,6.838,7.687,6)
    sheet(25.1,30.94,-3.435,6.888,7.627,'park')
    for x in (11.49,12.87,14.25,15.63,16.7):
        box(x-.047,x+.047,-1.946,-1.859,-.96,2.366,2)
    # Roof louvres, base curbs and conduit near the existing penthouse.
    for x,y in [(22.5,12.2),(22.5,13.4),(22.6,14.7),(29,1.5),(39,32.2),(-3,32.8)]:
        box(x-.46,x+.46,y-.45,y+.45,11.66,11.935,1)
        for z in (12.028,12.139,12.25):
            box(x-.427,x+.427,y-.431,y+.431,z,z+.025,2)
    for j in range(2):
        y=13.43+.27*j
        box(23.,38.15,y,y+.09,11.301,11.382,0)
        for x in np.arange(23.3,38.1,1.2):
            box(x-.049,x+.049,y-.049,y+.138,11.076,11.39,4)
    return atlas
