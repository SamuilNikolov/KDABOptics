"""Illustrative daytime airfield fixtures. No navigation or operational use."""
from sitegeo import ROOT,np,read_json,save_json
from forecourt import Geometry,swatches
from flight import Fleet
from ground import Ground
from runway_view import runway_frame
from field_surface import start,forward,right,length
from scipy.spatial import cKDTree
from collections import Counter
import cv2
frames={q:runway_frame(q) for q in ('07R','07L')}
frames['16']=(start,forward,right,length)
half={'07R':15.24,'07L':22.86,'16':22.86}

def lamp(m,blue):
    m.box([0,0,.017],[.42,.42,.07],16)
    m.box([0,0,.135],[.076,.076,.179],20)
    m.box([0,0,.242],[.179,.179,.066],9)
    theta=np.arange(8)*np.pi/4
    def ring(z,r):
        return np.stack([r*np.cos(theta),r*np.sin(theta),np.full(8,z)],1)
    m.belt(ring(.275,.082),ring(.378,.063),22 if blue else 15)
    m.face(ring(.378,.063),22 if blue else 15)

def board(m,number):
    for s in (-1,1):
        m.box([0,.4*s,.18],[.10,.10,.42],9)
        m.box([0,.4*s,.015],[.41,.24,.12],16)
    m.box([0,0,.895],[.19,1.24,1.228],3)
    # Number of approximate thousands of feet remaining, one travel direction.
    m.box([-.098,0,.895],[.02,1.17,1.155],8)
    digits=['abcefg','cf','acdeg','acdfg','bcdf','abdfg','abdefg','acf','abcdefg','abcdfg']
    for c in digits[number]:
        dy,dz={'a':(0,2),'b':(-1,1),'c':(1,1),'d':(0,0),'e':(-1,-1),'f':(1,-1),'g':(0,-2)}[c]
        m.box([-.117,dy*.24,.895+dz*.227],[.018,.52 if dy==0 else .103,.096 if dy==0 else .39],0)

def sock(m):
    m.box([0,0,.075],[1.09,1.09,.19],16)
    for k in range(6):
        m.box([0,0,.17+(k+.5)*.96],[.102,.102,.96],0 if k%2 else 14)
    m.box([.24,0,5.72],[.51,.05,.06],10)
    # Tapered fabric with droop and a small lateral deflection.
    t=np.linspace(0,2*np.pi,21)[:-1]
    def ring(f):
        r=(.49-.312*f)*(1+.025*np.cos(5*t+2*f))
        return np.stack([np.full(len(t),.46+3.59*f),.36*f*f+r*np.cos(t),
                        5.7-1.88*f**1.45+r*np.sin(t)],1)
    # Winding points radially outward. Reverse the inward lip for the inside face.
    for i in range(20):
        m.belt(ring(i/20),ring((i+1)/20),14 if (i//4)%2==0 else 0)
    m.belt(ring(.008),ring(.0),9)

def build(glb,rgb):
    from registration import xy,extent
    from sitegeo import llh
    m=Geometry()
    f=Fleet()
    g=Ground()
    avoid={}
    for key,track in f.tracks.items():
        low=track[track[:,2]<34]
        size=next(q['dimensions'] for q in read_json('Data/scene.json')['aircraft'] if q['id']==key)
        angle=np.radians(low[:,3])
        along=np.stack([np.sin(angle),np.cos(angle)],axis=-1)
        roll=np.abs(np.sin(np.radians(low[:,5])))
        tilt=np.abs(np.sin(np.radians(low[:,4])))
        reach=np.column_stack([size[0]/2+tilt*(size[2]+roll*size[1]/2)+2.2,size[1]/2+roll*size[2]+.72])
        avoid[key]=cKDTree(low[:,:2]),along,reach
    def nearby(xy,radius):
        for tree,unit,reach in avoid.values():
            ids=tree.query_ball_point(xy,54)
            if not ids:continue
            delta=xy-tree.data[ids]
            coords=np.stack([(delta*unit[ids]).sum(1),(delta*unit[ids,::-1]*[1,-1]).sum(1)],axis=1)
            if (abs(coords)<reach[ids]+radius).all(1).any():return True
        return False
    fixtures=[]
    def place(key,kind,x,y,number=0):
        p,v,r,L=frames[key]
        pos=p+v*x+r*y
        extra=4.6 if kind=='wind' else 1 if kind=='distance' else .38
        # Keep all objects off crossing strips and the swept area of every
        # scripted actor, including a half-step allowance at up to 88 m/s.
        for axis,(a,b,c,n) in frames.items():
            if -55<(pos-a)@b<n+55 and abs((pos-a)@c)<half[axis]+extra:return
        if nearby(pos,extra):return
        if any(np.linalg.norm(q['xyz'][:2]-pos)<extra+q['radius']+.5 for q in fixtures):return
        i,j=np.rint(xy(llh([*pos,0]),extent)).astype(int)
        pixel=rgb[j-1:j+2,i-1:i+2].astype(float).mean((0,1))
        if pixel[1]-pixel[0]<13 or pixel[1]<97:return
        z=float(g.z(pos))
        a=len(m.verts)
        matrix=np.array([[*v,0],[*r,0],[0.,0.,1.]])
        if kind=='wind':
            sock(m)
            matrix=np.array([[-.8,.6,0],[.6,.8,0],[0.,0.,1.]])
        elif kind=='distance':board(m,number)
        else:lamp(m,kind=='taxi')
        m.transform(np.r_[pos,z],matrix,a)
        fixtures.append(dict(kind=kind,xyz=[*pos,z],axis=key,station=x,right=y,radius=extra,
                             first=a,last=len(m.verts),number=number))
    for key,x,y in [('07R',446,48),('07L',704,61),('07L',2795,-77),('16',381,69)]:
        place(key,'wind',x,y)
    for key,(p,v,r,L) in frames.items():
        for n in range(1,10):
            if L-n*304.8>92:place(key,'distance',L-n*304.8,half[key]+10,n)
        for s in (-1,1):
            for x in np.linspace(32,L-32,1+round((L-64)/60)):
                place(key,'edge',x,s*(half[key]+2.85))
        if key=='16':continue
        lane=69 if key=='07R' else 154
        for x in np.arange(142,L-158,52):
            for s in (-1,1):
                place(key,'taxi',x,-lane+s*(9.1 if key=='07R' else 20.5))
    colors=swatches.copy()
    colors[14]=(235,73,25)
    colors[22]=(33,73,181)
    tex=np.repeat(np.repeat(np.asarray(colors,np.uint8).reshape(4,8,3)[:,:,::-1],32,0),32,1)
    counts=Counter(q['kind'] for q in fixtures)
    print('Airfield props',counts,len(m.faces))
    save_json('Results/fixtures.json',dict(counts=counts,fixtures=fixtures))
    return glb('fixtures.glb',np.array(m.verts),np.array(m.faces),np.array(m.uv),tex)
