"""Secondary atlas for architectural detail. All graphics synthetic."""
from sitegeo import np
import cv2

def expand(orig,P):
    tex=np.vstack((orig,np.full_like(orig,120)))
    rng=np.random.default_rng(916)
    def panel(x,y,name,color,w=512,h=512):
        y+=2048
        q=tex[y:y+h,x:x+w]
        q[:]=color
        P[name]=(x+6,y+6,w-12,h-12)
        return q
    def weather(q,amount=1.):
        h,w=q.shape[:2]
        i,j=np.ogrid[:h,:w]
        rain=cv2.resize(rng.normal(0,6,(7,w//6)),(w,h),interpolation=cv2.INTER_CUBIC)
        age=rng.normal(0,3.2,(h,w))+rain
        rim=np.minimum(j,w-1-j)
        ao=38*np.exp(-i/(.09*h))+23*np.exp(-rim/(.026*w))+18*np.exp(-(h-i)/(.085*h))
        q[:]=np.clip(q.astype(float)+(amount*age-ao)[:,:,None],4,251)
    for i,c in enumerate(((186,185,177),(146,152,153),(130,106,81),(132,117,103))):
        q=panel(i*512,0,'bay'+str(i),c)
        for j in range(14,504,14):
            q[j:j+2]=np.array(c)-34
            q[j+2:j+5]=np.array(c)+11
        q[:16]=[74,67,58]
        q[:,4:12]=[85,80,75]
        q[:,500:508]=[71,67,63]
        q[-16:]=[60,56,54]
        q[-42:-30,222:291]=[75,71,65]
        q[-44:-38,223:292]=[193,193,187]
        for x in (21,468):
            q[280:336,x:x+19]=[90,95,99]
            q[298:312,x:x+19]=[144,149,158]
            q[287:291,x+3:x+14]=[210,216,223]
        weather(q)
    for i,c in enumerate(((212,209,196),(190,176,161),(183,187,184),(151,142,128))):
        q=panel(i*512,512,'rib'+str(i),c)
        for x in range(10,510,16):
            q[:,x:x+2]=np.array(c)-37
            q[:,x+2:x+5]=np.array(c)+14
        for y in range(10,505,100):
            q[y:y+2,10::16]=[133,130,126]
        q[-18:]=np.array(c)-37
        weather(q,.9)
    window=panel(0,1024,'pane',0,1024,256)
    for j in range(6):
        x=j*170
        offset=rng.uniform(-7,7)
        y=np.arange(256)
        col=offset+29*(1-y/255)+9*np.sin(y*.015)+11*(y>131+j//2)
        window[:,x:x+170]=np.clip(col[:,None,None]+[78,62,49],25,186)
        window[:,x:x+6]=[179,177,176]
        window[:,x+6:x+11]=[29,27,26]
        window[:,x+162:x+169]=[43,41,39]
        window[132:134,x+10:x+162]=[72,70,62]
    window[:14]=[54,48,46]
    window[-16:]=[132,129,124]
    weather(window,.38)
    vent=panel(1024,1024,'vent',[78,79,78],512,256)
    vent[::9]=[40,38,34]
    vent[1::9]=[50,49,47]
    vent[4::9]=[184,180,178]
    weather(vent,.7)
    fan=panel(1536,1024,'fan',[182,184,186],256,256)
    cv2.circle(fan,(128,128),114,(50,48,47),-1)
    for alpha in np.arange(0,360,40):
        a=np.radians(alpha)
        cv2.ellipse(fan,(int(128+58*np.cos(a)),int(128+58*np.sin(a))),(46,13),float(alpha+8),0,360,(94,89,85),-1)
    for r in range(10,118,9):cv2.circle(fan,(128,128),r,(126,128,129),2)
    cv2.circle(fan,(128,128),24,(142,141,139),-1)
    for i,(key,color) in enumerate([('lead',[76,72,70]),('amber',[31,159,223]),('lamp',[210,223,229]),('rubber',[28,31,34])]):
        panel(1792+i%2*128,1024+i//2*128,key,color,128,128)
    for i in range(16):
        q=panel(i%8*256,1280+i//8*192,'number'+str(i+1),[83,59,34],256,192)
        cv2.rectangle(q,(10,10),(244,181),(214,211,205),6)
        cv2.putText(q,f'{i+1:02d}',(49,139),cv2.FONT_HERSHEY_DUPLEX,4.,(237,239,236),6,cv2.LINE_AA)
    for i,txt in enumerate(('RESEARCH PARK','AIRFIELD SERVICES')):
        q=panel(i*1024,1664,'sign'+str(i),[101,69,39],1024,192)
        q[148:158]=[42,175,234]
        cv2.putText(q,txt,(42,116),cv2.FONT_HERSHEY_DUPLEX,3.3 if i==0 else 2.9,(229,232,239),6,cv2.LINE_AA)
    for i in range(4):
        q=panel(i*512,1856,'fascia'+str(i),[103+6*i,72+7*i,43+7*i],512,192)
        q[-39:-25]=[41,162,218]
        q[:,::72]=[82,63,52]
        weather(q,.37)
    return tex
