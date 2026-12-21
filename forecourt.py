"""MicaPlex foreground equipment. Fixed, repeatable clutter, not a vehicle census."""
from campus import axes,cam,rows,local
from sitegeo import *
from ground import Ground

# RGB swatches. Single atlas on a solid glTF, separate from foliage shader.
swatches=[
 (219,220,213),(159,162,162),(94,100,103),(40,43,48),(220,215,197),(30,54,95),(139,37,36),(47,75,65),
 (26,28,33),(104,109,110),(174,180,187),(37,50,61),(63,81,96),(110,132,153),(182,32,18),(226,219,188),
 (167,161,147),(209,198,172),(97,98,95),(67,71,74),(133,131,115),(140,95,42),(53,86,113),(87,109,48),
 (103,127,57),(73,92,48),(64,76,46),(74,66,49),(108,145,150),(40,69,81),(188,191,188),(35,47,53)]
class Geometry:
    def __init__(self):
        self.verts=[];self.uv=[];self.faces=[]
        self.base=np.zeros(3)
        self.orientation=np.eye(3)
    def face(self,points,k):
        start=len(self.verts)
        self.verts.extend(points)
        self.uv.extend([((k%8+.5)/8,(k//8+.5)/4)]*len(points))
        self.faces.extend([(start,start+i,start+i+1) for i in range(1,len(points)-1)])
    def belt(self,a,b,k):
        for i in range(len(a)):
            j=(i+1)%len(a)
            self.face([a[i],a[j],b[j],b[i]],k[i] if isinstance(k,list) else k)
    def box(self,p,span,k):
        xy=np.array([[-1,-1],[1,-1],[1,1],[-1,1]])
        lo=np.c_[xy,-np.ones(4)]*(np.asarray(span)*.5)+p
        hi=lo+[0,0,span[2]]
        self.belt(lo,hi,k)
        self.face(hi,k)
        self.face(lo[::-1],k)
    def transform(self,point,matrix,first):
        self.verts[first:]=list(np.asarray(self.verts[first:])@matrix+point)
        if np.linalg.det(matrix)<0:
            for i in range(len(self.faces)-1,-1,-1):
                if self.faces[i][0]<first:break
                self.faces[i]=self.faces[i][::-1]
    def wheel(self,x,sign):
        angle=-sign*np.arange(12)*np.pi/6
        def profile(w,r):
            return np.stack((x+r*c(angle),np.full(12,w*sign),.321+r*s(angle)),1)
        a=profile(.73,.321);b=profile(.949,.321);rim=profile(.953,.195)
        self.belt(a,b,8)
        self.belt(b,rim,8)
        self.face(rim,10)
        self.face(profile(.96,.163),19)
        self.face(profile(.975,.048),10)
        for a0 in np.arange(5)*np.pi*.4:
            sp=np.array([[.038,-.023],[.17,-.026],[.17,.025],[.038,.023]])
            q=[[x+r*c(a0)-t*s(a0),.969*sign,.321+r*s(a0)+t*c(a0)] for r,t in sp]
            self.face(q[::-1] if sign>0 else q,10)
        for r,mat in ((.325,8),(.357,8)):
            ts=np.linspace(0,np.pi,14)
            edges=np.stack((x+r*c(ts),np.full(14,.952*sign),.321+r*s(ts)),1)
            if r>.35:
                for a,b,c0,d0 in zip(prev[:-1],prev[1:],edges[1:],edges[:-1]):
                    self.face([a,b,c0,d0] if sign>0 else [d0,c0,b,a],mat)
            prev=edges
    def vehicle(self,k,suv):
        # Sloped roofline and windshield, chamfered shoulders, mirrors and wheel rims.
        def ring(x,w,top,belt,hood):
            return np.array([[x,-w*.88,.185],[x,-w,.30],[x,-w,belt-.065],[x,-w*.94,belt],
                [x,-w*hood,top-.045],[x,-w*hood*.88,top],[x,w*hood*.88,top],
                [x,w*hood,top-.045],[x,w*.94,belt],[x,w,belt-.065],[x,w,.30],[x,w*.88,.185]])
        u=.17 if suv else 0.
        stations=[(-2.30,.81,.82+u,.70+u,.93),(-2.12,.91,.972+u,.88+u,.90),
                  (-1.62,.92,1.004+u,.88+u,.89),(-.93,.925,1.44+u,.88+u,.78),
                  (-.75,.925,1.49+u,.88+u,.78),(-.22,.925,1.51+u,.89+u,.78),
                  (-.13,.925,1.51+u,.89+u,.78),(.523,.925,1.48+u,.87+u,.78),
                  (.62,.925,1.438+u,.87+u,.78),(1.34,.923,.933+u,.83+u,.89),
                  (2.03,.89,.865+u,.76+u,.89),(2.294,.795,.729+u,.65+u,.89)]
        if suv:
            stations[2]=(-2.04,.913,1.206,1.05,.87)
            stations[3]=(-1.75,.924,1.57,1.05,.8)
            stations[4]=(-1.62,.924,1.635,1.05,.78)
        rings=[ring(*a) for a in stations]
        for j,(a,b) in enumerate(zip(rings,rings[1:])):
            side=11 if j in (4,6) else 12 if j in (2,8) else k
            top=12 if j==2 else 13 if j==8 else k
            self.belt(b,a,[8,k,k,side,k,top,k,side,k,k,8,8])
        self.face(rings[0],k)
        self.face(rings[-1][::-1],k)
        if suv:
            for sign in [-1,1]:self.box([-.545,.548*sign,1.671],[1.87,.046,.069],9)
        for sign in [-1,1]:
            for x in [-1.455,1.429]:self.wheel(x,sign)
            self.box([.78,.984*sign,.917+u],[.18,.235,.115],k)
            self.box([2.29,.567*sign,.59+u],[.058,.42,.142],8)
            self.box([2.306,.557*sign,.60+u],[.044,.343,.091],15)
            self.box([2.313,.74*sign,.598+u],[.033,.051,.098],21)
            self.box([2.302,.639*sign,.306],[.051,.168,.058],9)
            self.box([-2.291,.591*sign,.526+u],[.057,.327,.052],14)
            self.box([-2.321,.517*sign,.631+u],[.032,.117,.053],15)
            self.box([-.131,.933*sign,.611+u],[.02,.023,.494],9)
            self.box([.00,.926*sign,.265],[2.19,.042,.089],8)
            self.box([.00,.93*sign,.306],[2.19,.045,.024],10)
            self.box([-2.285,.59*sign,.624+u],[.055,.346,.12],14)
            for x in [-.773,.066]:self.box([x,.929*sign,.705+u],[.16,.025,.026],10)
        self.box([2.303,0,.422+u*.75],[.04,.725,.264],8)
        for height in np.arange(.336,.527,.048):
            self.box([2.326,0,height+u*.75],[.012,.697,.014],9)
        self.box([2.322,0,.609+u*.75],[.023,.817,.033],10)
        self.box([2.349,0,.487+u*.75],[.042,.108,.094],10)
        self.box([2.317,0,.306],[.036,.362,.109],15)
        self.box([-2.308,0,.645+u],[.053,.873,.034],10)
        self.box([-2.31,0,.45+u],[.031,.296,.148],15)
        self.box([-2.31,0,.26],[.054,1.48,.085],8)
    def ellipsoid(self,p,span,shade,rng):
        theta=np.arange(8)*np.pi/4
        old=None
        for z in [-.96,-.5,.22,.69,.98]:
            w=np.sqrt(1.-z*z)
            rim=np.stack((w*c(theta),w*s(theta),np.full(8,z)),1)
            new=p+rim*span*rng.uniform(.85,1.11,(8,3))
            if old is not None:self.belt(old,new,[int(rng.choice([shade,shade,shade,25])) for _ in theta])
            old=new
        self.face(old,shade)

def make(glb):
    rng=np.random.default_rng(4407)
    g=Ground()
    scene=Geometry()
    def basis_at(x,y,deg):
        p=local([x,y])
        z,normal=g.sample(p)
        a=np.deg2rad(deg)
        f=np.r_[np.array([c(a),s(a)])@axes,0.]
        left=np.cross(normal,f)
        left/=np.linalg.norm(left)
        f=np.cross(left,normal)
        return np.r_[p,z],np.stack([f,left,normal])
    cars=[];gaps=[]
    spaces=list(rows())
    for i,(x,y,deg) in enumerate(spaces):
        p,rot=basis_at(x,y,deg)
        first=len(scene.verts)
        scene.box([-2.328,0,.055],[.172,1.74,.116],16)
        scene.transform(p,rot,first)
        if (52<x<64 and y>-16) or i in (15,16,17) or rng.random()>.489:continue
        first=len(scene.verts)
        suv=rng.random()<.33
        colour=int(rng.choice(range(8),p=[.26,.19,.18,.12,.055,.095,.065,.035]))
        scene.vehicle(colour,suv)
        size=rng.uniform([.927,.952,.95],[1.079,1.054,1.048])
        direction=deg+rng.uniform(-1.7,1.7)+(180 if rng.random()<.74 else 0)
        p,rot=basis_at(x,y,direction)
        a=np.deg2rad(deg)
        p[:2]+=(np.array([c(a),s(a)])@axes)*.157
        p[2]=g.z(p[:2])
        matrix=rot*size[:,None]
        contact=(np.array([[-1.455,-.847,0],[-1.455,.847,0],[1.429,-.847,0],[1.429,.847,0]])@matrix)+p
        zerr=g.z(contact[:,:2])-contact[:,2]
        p[2]+=zerr.mean()
        gaps.extend((zerr-zerr.mean()).tolist())
        scene.transform(p,matrix,first)
        cars.append(dict(stall=i,xyz=p.tolist(),suv=suv,size=size.tolist(),body_colour=colour))
    # Metal parking lot lights and landscaped islands.
    shrubs=0
    for x,y in [(20.58,-11.64),(-14.5,-24.9),(32.55,-26.2),(45,-26.25),(-18.5,2.1),(-32.,33)]:
        p,rotation=basis_at(x,y,0)
        first=len(scene.verts)
        scene.box([0,0,.25],[.51,.51,.67],16)
        scene.box([0,0,3.63],[.124,.124,6.5],19)
        for side in (-1,1):
            scene.box([0,side*.45,6.80],[.086,.91,.081],18)
            scene.box([0,side*.92,6.76],[.341,.671,.135],19)
            scene.box([0,side*.92,6.687],[.285,.562,.017],15)
        for j in range(11):
            a=j*2*np.pi/11
            zz=rng.uniform(.38,.57)
            scene.ellipsoid(np.array([c(a)*1.04,s(a)*1.64,zz*.77]),[.68,.71,zz],int(rng.choice([23,24,25])),rng)
            shrubs+=1
        scene.transform(p,np.stack([axes[0].tolist()+[0.],-np.r_[axes[1],0.],[0.,0.,1.]]),first)
    # Break up the flat bands at the front facade. Follow existing wall faces.
    for lo,hi,y in [(-10.,22.3,-1.65),(22.3,48.,-3.2),(48.,63.3,-3.2)]:
        first=len(scene.verts)
        for x in np.linspace(lo+.34,hi-.34,round((hi-lo)/3.)+1):
            scene.box([x,y-.09,4.54],[.175,.21,11.7],17)
        for z in [2.81,7.1,10.74]:
            scene.box([(lo+hi)/2,y-.125,z],[hi-lo,.31,.16],30)
        scene.transform(cam*[1,1,0],np.c_[axes,np.zeros(2)].tolist()+[[0.,0.,1.]],first)
    first=len(scene.verts)
    scene.box([14.1,-4.34,2.89],[9.55,5.37,.271],22)
    scene.box([14.1,-4.34,3.07],[9.66,5.45,.135],30)
    for x in (9.87,18.28):scene.box([x,-6.51,.845],[.185,.185,4.11],18)
    for x in (12.4,13.53,14.66,15.79):
        scene.box([x,-1.83,.653],[1.083,.124,3.22],29)
        scene.box([x+.429,-1.903,.38],[.055,.047,.85],10)
    scene.transform(cam*[1,1,0],np.c_[axes,np.zeros(2)].tolist()+[[0.,0.,1.]],first)
    tex=np.repeat(np.repeat(np.asarray(swatches,np.uint8).reshape(4,8,3)[:,:,::-1],64,0),64,1)
    pts=np.array(scene.verts)
    assert len(pts)==len(scene.uv) and np.isfinite(pts).all()
    info=dict(occupancy='Synthetic seed 4407',spaces=len(spaces),parked=len(cars),lights=6,shrubs=shrubs,
        triangles=len(scene.faces),max_wheel_plane_residual_m=float(np.max(np.abs(gaps))),vehicles=cars)
    print({k:v for k,v in info.items() if k!='vehicles'})
    save_json('Results/forecourt.json',info)
    return glb('forecourt.glb',pts,np.array(scene.faces),np.array(scene.uv),tex)
