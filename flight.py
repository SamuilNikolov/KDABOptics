"""Deterministic KDAB kinematic circuits. All units SI, angles in degrees in exported samples.

Approximated paths for image synthesis, never for actual navigation. A closed trajectory
has a rolling taxi entry, departure, two banked turns, final, flare, braking and taxi back.
"""
from contact import Ground,Gear,paths
from sitegeo import *
from runway_view import runway_frame
from scipy.integrate import cumulative_trapezoid
from scipy.optimize import brentq
import itertools
HZ=25
OFFSETS={'C172P':26.,'DA42':226.,'DA62':426.,'A320neo':48.,'B739':528.}
# Runway, lift/cruise/landing speed, lift and touchdown station, departure and base,
# bank, pattern height, rotation, climb pitch, flare angle above static, period.
configs={
    'C172P':('07R',29,38,28,342,133,1850,-1850,21,145,4.3,8.8,3.2,600),
    'DA42': ('07R',38,46,36,470,158,2170,-2130,23,183,5.7,10.0,4.4,600),
    'DA62': ('07R',41,49,38,533,173,2430,-2400,24,204,6.2,10.8,4.2,600),
    'A320neo':('07L',73,86,69,1540,546,4900,-4600,25,321,8.8,12.5,5.0,960),
    'B739':('07L',77,88,72,1710,575,5270,-4960,25,345,7.7,11.7,4.2,960)}
def smooth(u):
    x=np.clip(u,0,1)
    return x*x*(3-2*x)
def integrated(u):
    x=np.clip(u,0,1)
    return x**3*(1-x*.5)+np.maximum(0,u-1)
def ramp(u,edge=.1):
    # Integral of a flat-top acceleration profile with cubic lead and trail.
    return (edge*integrated(u/edge)-edge*integrated((u-1+edge)/edge))/(1-edge)
class Bend:
    """Turn with zero curvature and curvature rate at both ends."""
    def __init__(self,angle,edge=.1):
        u=self.u=np.linspace(0,1,4097)
        self.a=angle*ramp(u,edge)
        self.k=angle*(smooth(u/edge)-smooth((u-1+edge)/edge))/(1-edge)
        self.x=cumulative_trapezoid(c(self.a),u,initial=0)
        self.y=cumulative_trapezoid(s(self.a),u,initial=0)
        self.edge=edge
    def at(self,u):
        return [np.interp(u,self.u,q) for q in [self.x,self.y,self.a,self.k]]
quarter=Bend(-np.pi/2,.14)
def roll_distance(t,dt,a,b):
    u=t/dt
    # Integrated speed with a short acceleration ramp at each end.
    f=.09
    def twice(z):
        q=np.clip(z,0,1);m=np.maximum(0,z-1)
        return q**4*(.25-.1*q)+.5*m*(1+m)
    return a*t+(b-a)*dt*f*f*(twice(u/f)-twice((u-1+f)/f))/(1-f)
def straight(t,d,a,b):
    return roll_distance(t,2*d/(a+b),a,b)
def circuit(key,ground,gear=None):
    rw,vl,v,va,xl,xt,A,B,bank,alt,rotate,climb,flare,period=configs[key]
    jet=rw=='07L'
    start,fwd,right,length=runway_frame(rw)
    taxi_in,taxi_out,width,radius=(170,3180,154,44) if jet else (23,949,69,15)
    x0=taxi_in+radius
    x1=taxi_out-radius
    corner=radius/quarter.x[-1]
    taxi_dist=4*corner+2*(width-2*radius)+x1-x0
    half=Bend((-1 if jet else 1)*np.pi,.125)
    arc=np.pi*v*v/(9.80665*np.tan(np.radians(bank))*(1-half.edge))
    turn=arc/v
    departure=2*(A-xl)/(vl+v)
    downwind=(A-B)/v
    approach=2*(xt-B)/(va+v)
    air=departure+downwind+approach+2*turn
    # Include a short straight low-speed taxi before the last turn rather than braking into it.
    slow=230 if jet else 45
    def durations(vt):
        return 2*(xl-x0)/(vt+vl),2*(x1-xt-slow)/(va+vt),slow/vt,taxi_dist/vt
    vt=brentq(lambda vt:sum(durations(vt))+air-period,1,16)
    runway,braking,coast,taxi=durations(vt)
    lift=runway
    touchdown=lift+air
    exit_at=touchdown+braking+coast
    t=np.arange(period*HZ)/HZ
    x,y,theta,roll=[np.zeros_like(t) for _ in range(4)]
    rot_d=4.2 if jet else 3.2
    flare_d=5.8 if jet else 4.
    events={'lineup':0.,'rotation':lift-rot_d,'liftoff':lift,'crosswind':lift+departure,
        'downwind':lift+departure+turn,'base':lift+departure+turn+downwind,
        'final':touchdown-approach,'flare':touchdown-flare_d,'touchdown':touchdown,
        'slow':touchdown+braking,'exit':exit_at}
    before=t<lift
    x[before]=x0+straight(t[before],xl-x0,vt,vl)
    airborne=(t>=lift)&(t<touchdown)
    u=t-lift
    m=airborne&(u<departure)
    x[m]=xl+straight(u[m],A-xl,vl,v)
    for i,(when,station) in enumerate([(events['crosswind'],A),(events['base'],B)]):
        m=(t>=when)&(t<when+turn)
        xx,yy,aa,k=half.at((t[m]-when)/turn)
        x[m]=station+(-1)**i*arc*xx
        y[m]=arc*(i*half.y[-1]+(-1)**i*yy)
        theta[m]=aa+i*half.a[-1]
        roll[m]=np.degrees(np.arctan(v*v*k/(arc*9.80665)))
    m=(t>=events['downwind'])&(t<events['base'])
    x[m]=A-(t[m]-events['downwind'])*v
    y[m]=arc*half.y[-1];theta[m]=half.a[-1]
    m=(t>=events['final'])&(t<touchdown)
    x[m]=B+straight(t[m]-events['final'],xt-B,v,va)
    m=(t>=touchdown)&(t<events['slow'])
    x[m]=xt+straight(t[m]-touchdown,x1-xt-slow,va,vt)
    m=(t>=events['slow'])&(t<exit_at)
    x[m]=x1-slow+(t[m]-events['slow'])*vt
    dist=(t-exit_at)*vt
    boundaries=[width-2*radius,x1-x0,width-2*radius,0]
    sx,sy=x1,0.
    for j,d in enumerate(boundaries):
        angle=-np.pi/2*j
        m=(dist>=0)&(dist<corner)
        px,py,aa,_=quarter.at(dist[m]/corner)
        x[m]=sx+corner*(c(angle)*px-s(angle)*py)
        y[m]=sy+corner*(s(angle)*px+c(angle)*py)
        theta[m]=angle+aa
        sx+=radius*(c(angle)+s(angle));sy+=radius*(s(angle)-c(angle))
        dist-=corner
        angle-=np.pi/2
        m=(dist>=0)&(dist<d)
        x[m]=sx+c(angle)*dist[m];y[m]=sy+s(angle)*dist[m];theta[m]=angle
        sx+=c(angle)*d;sy+=s(angle)*d
        dist-=d
    assert np.hypot(sx-x0,sy)<1e-6
    xy=start+x[:,None]*fwd+y[:,None]*right
    heading=(np.degrees(np.arctan2(*fwd))+np.degrees(theta))%360
    if gear is None:gear=Gear(key,ground)
    # Height follows a smoothly rounded climb, level segment, descent and flare.
    # Blend the actual main gear contact plane during the first and last seconds.
    climb_time=alt/(9. if jet else 4.2)+8.
    fall_time=alt/(va*.053)+6.
    since=t-lift;remain=touchdown-t
    assert climb_time+fall_time<air
    z=np.minimum(ramp(since/climb_time,5/climb_time),ramp(remain/fall_time,5/fall_time))*alt
    pitch=climb*(1-smooth((since-climb_time+7)/8))+2.2*smooth((since-climb_time+7)/8)
    pitch+=(-.4 if jet else -1.6)*smooth((fall_time-remain)/6.)
    m=((since<4)|(remain<flare_d))
    rotation=rotate*smooth((since+rot_d)/rot_d)*(since<4)+flare*smooth((remain+3.)/3.)*(remain<flare_d)
    contact_z=np.zeros_like(t);gp=np.zeros_like(t);gr=np.zeros_like(t)
    for selected in [m&(rotation==0),m&(rotation>0)]:
        indices=np.flatnonzero(selected)
        for batch in np.array_split(indices,1+len(indices)//512):
            if not len(batch):continue
            contact_z[batch],gp[batch],gr[batch],_=gear.settle(xy[batch],heading[batch],rotation[batch])
    off=smooth(since/4.)*smooth(remain/flare_d)
    base=np.interp(t,[lift,touchdown],[np.interp(lift,t,contact_z),np.interp(touchdown,t,contact_z)])
    # Four millimetres accommodate sub-frame interpolation on facets at speed.
    z+=base+(contact_z-base)*(1-off)+.004
    pitch=gp*(1-off)+pitch*off
    roll=gr*(1-off)+roll*off
    states=np.column_stack([xy,z,heading,pitch,roll])
    metrics=dict(runway=rw,period=period,taxi_speed_mps=vt,events=events)
    return states,metrics
def sample(states,seconds):
    f=(np.asarray(seconds)*HZ)%len(states)
    index=np.floor(f).astype(int)
    a=states[index];b=states[(index+1)%len(states)]
    delta=b-a
    delta[...,3]=(delta[...,3]+180)%360-180
    p=a+delta*(f-index)[...,None];p[...,3]%=360
    return p
def export():
    g=Ground();tracks={};meta={}
    (ROOT/'Data/Circuits').mkdir(exist_ok=True)
    for key in configs:
        a,info=circuit(key,g)
        assert np.isfinite(a).all()
        velocity=(np.roll(a[:,:3],-1,0)-a[:,:3])*HZ
        gs=np.linalg.norm(velocity[:,:2],axis=1)
        acc=np.diff(np.r_[gs,gs[0]])*HZ
        rates=(np.roll(a[:,3:],-1,0)-a[:,3:]+180)%360-180
        info.update(max_speed_mps=float(gs.max()),max_accel_mps2=float(abs(acc).max()),
                    peak_angle_rates_dps=(np.max(abs(rates),axis=0)*HZ).tolist(),bank_deg=float(abs(a[:,5]).max()),
                    vertical_speed_range=[float(velocity[:,2].min()),float(velocity[:,2].max())])
        print(key,info,flush=True)
        info['offset']=OFFSETS[key]
        meta[key]=info;tracks[key]=a
        a.astype('<f8').tofile(ROOT/f'Data/Circuits/{key}.bin')
    save_json('Data/circuits.json',dict(hz=HZ,tracks=meta))
    return tracks,meta
class Fleet:
    def __init__(self):
        cfg=read_json('Data/circuits.json')
        assert cfg['hz']==HZ
        self.info=cfg['tracks']
        self.tracks={k:np.fromfile(ROOT/f'Data/Circuits/{k}.bin',dtype='<f8').reshape(-1,6) for k in self.info}
    def at(self,t):
        return {k:sample(a,np.asarray(t)+self.info[k]['offset']) for k,a in self.tracks.items()}
    def event(self,key,name):
        track=self.info[key]
        return (track['events'][name]-track['offset'])%track['period']
if __name__=='__main__':export()
