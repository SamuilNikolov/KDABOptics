"""Cinematic QA camera paths evaluated against the saved aircraft circuits.

Independent of the ring and image tracker. Use only for visual inspection.
"""
from flight import Fleet,HZ
from optics import axes,Lens
from airframe_pose import animation,posed_hull
from sitegeo import ROOT,np,read_json,save_json
import sys,secrets,shutil,hashlib
out=ROOT/'Results/FlightReview'
fps=24
# Name, seconds, aircraft, flight event, start relative to event,
# FOV, and beginning/end of the camera translation in level body axes.
shots=[
 ('Gates',4,None,None,10,63,(-398,294,54),(-346,289,41)),
 ('Ramp',4,None,None,16,48,(0,0,0),(0,0,0)),
 ('Departure',5,'C172P','liftoff',-2.7,37,(7,-14,2),(-1.9,-16,2.9)),
 ('Retraction',5,'DA42','liftoff',2.2,43,(13,-16,2.4),(6,-17,-2.8)),
 ('Bank',4,'DA62','crosswind',9.,43,(13,-18,3.),(8,-18,6.)),
 ('Rotation',6,'A320neo','liftoff',-3.7,40,(38,-67,10.),(13,-72,6.)),
 ('Campus',4,None,None,476,62,(1372,482,34),(1405,464,22)),
 ('Mast',4,'B739',None,480,28,(0,0,0),(0,0,0)),
 ('Roof',4,'B739',None,488.4,13,(0,0,0),(0,0,0)),
 ('Touchdown',6,'B739','touchdown',-3.25,41,(22,-73,3.4),(-14,-75,4.5))]
rig=read_json('Data/rig.json')
mast=Lens(rig,rig['cameras'][0]).eye
aircraft=Fleet()
def shot(q,dt):
    name,length,key,event,start,fov,first,last=q
    base=aircraft.event(key,event) if event else 0
    t=base+start+dt
    assert t>=0
    a=dt/length
    loc=(1-a)*np.array(first)+a*np.array(last)
    pose={}
    for k,state in aircraft.at(t).items():
        info=aircraft.info[k]
        motion=animation(k,info,t+info['offset'])
        pose[k]=dict(pose=state.tolist(),gear=motion['gear'],shaft_deg=motion['shaft_deg'])
    if key:
        v=np.array(pose[key]['pose'])
        origin=v[:3]
        eye=origin+loc@axes(v[3]) if name not in ('Roof','Mast') else mast
        aim=origin+np.array([0.,0.,4.9 if key=='B739' else 4.45 if key=='A320neo' else 1.29])@axes(*v[3:])
        if name=='Mast':aim=mast+axes(269,5)[0]*750
    elif name=='Campus':
        eye=loc
        aim=np.array([1424.,414.,8.])
    elif name=='Ramp':
        from ramp_scan import en
        local=np.array([-90.,-221.+34*a])
        eye=np.r_[en(local),3.05-2.1*a]
        aim=np.r_[en(local+[-12.,29.]),.55]
    else:
        eye=loc
        aim=np.array([-288.,421.,7.7])+np.array([6.*a,0,0])
    return dict(name=name,t=t,eye=eye.tolist(),goal=aim.tolist(),fov=fov,planes=pose)

def framing(job,key):
    eye=np.array(job['eye'])
    f=np.array(job['goal'])-eye
    f/=np.linalg.norm(f)
    r=np.cross(f,[0,0,1])
    r/=np.linalg.norm(r)
    h=np.cross(r,f)
    p=job['planes'][key]
    state=np.array(p['pose'])
    vertices=posed_hull(key,p['gear'],p['shaft_deg'])@axes(*state[3:])+state[:3]-eye
    xy=vertices@np.array([r,h]).T/(vertices@f)[:,None]/np.tan(np.radians(job['fov']*.5))
    return np.max(abs(xy)*[1,16/9],0)

def generate(full=False,stream=False):
    folder=ROOT/'Sim/Saved/ReviewTemp'
    out.mkdir(exist_ok=True)
    folder.mkdir(exist_ok=True,parents=True)
    if full and not stream:raise ValueError('use python review_session.py --film for bounded capture')
    if shutil.disk_usage(ROOT).free<(10e9 if stream else 24e9):raise ValueError('disk reserve')
    token=secrets.token_hex(6)
    frames=[]
    for q in shots:
        name,seconds,key,*_=q
        f=[]
        count=seconds*fps
        samples=(8 if key in ('C172P','DA42','DA62') else 2) if full else 1
        for j in (range(count) if full else [0,count//2,count-1]):
            dt=(j+.5)/fps
            seq=[shot(q,dt+((s+.5)/samples-.5)/480) for s in range(samples)]
            if key:f.append(framing(seq[0],key))
            frames.append(dict(shot=name,index=j,samples=seq))
        if f:
            margins=np.max(f,0)
            print(name,len(f),np.round(margins,3),flush=True)
            if np.max(margins)>.99:raise ValueError('subject clips the frame')
    key='Film' if full else 'Proof'
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['review_path.py','Data/circuits.json','Sim/Content/KDABTiles/Scenic.json']}
    plan=dict(token=token,full=full,stream=stream,fps=fps,width=2560 if full else 1536,height=1440 if full else 864,
              exposure=14,shutter=1/480 if full else 0,hashes=hashes,frames=frames)
    save_json(out/(key+'.json'),plan)
    save_json(out/'Current.json',dict(token=token,key=key))
    print(key,len(frames),sum(len(frame['samples']) for frame in frames),token)
    return plan
if __name__=='__main__':generate('--film' in sys.argv)
