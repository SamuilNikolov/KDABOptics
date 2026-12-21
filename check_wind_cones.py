"""Verify the length, radial and vertical bounds of synthetic wind indicators.
Use the recorded DA42 camera to predict which side of each pole the tip falls on."""
import numpy as np
from optics import lens_from_record
from night_report import ROOT,read,export
from night_line import plans
from overnight import parse_trial
def points(east,north,k):
    speed=np.hypot(east,north)
    ext=min(1.,speed/7.7)
    phase=1.9*k+np.arange(1800)*.04*(3.4+.14*speed)
    flutter=min(1.,speed/3.)
    yaw=np.arctan2(north,east)-.042*flutter*np.sin(.7*phase)
    axis=np.column_stack([np.cos(yaw),np.sin(yaw),np.zeros(len(phase))])
    side=np.column_stack([axis[:,1],-axis[:,0],axis[:,2]])
    center=.59*axis
    prev=axis
    def norm(v):return v/np.linalg.norm(v,axis=1,keepdims=True)
    extent=0.;bottom=6.
    total=np.zeros(len(phase))
    for i in range(21):
        f=i/20
        sag=(1.-ext)*(.21+1.27*(1.-np.exp(-5*f)))+.04*f
        wave=flutter*f
        bend=np.minimum(1.525,sag+wave*.085*np.sin(phase*1.6-9*f))
        sway=wave*(.14*np.sin(phase-8*f)+.05*np.cos(2.4*phase-11*f))
        along=norm(axis*np.cos(bend[:,None])-np.sin(bend[:,None])*[0,0,1]+side*sway[:,None])
        if i:
            step=3.59/20*norm(along+prev)
            center+=step
            total+=np.linalg.norm(step,axis=1)
        rad=1.07*(.49-.312*f)*(1.-.21*f*(1.-ext))
        extent=max(extent,float(np.linalg.norm(center[:,:2],axis=1).max()+rad))
        bottom=min(bottom,5.7+float(center[:,2].min())-rad)
        prev=along
    assert extent<4.6 and bottom>1.5 and np.max(abs(total-3.59))<1.e-6
    return center,extent,bottom
def check():
    bases=read(ROOT.parents[1]/'Sim/Content/KDABTiles/ConeLab/bases.json')['positions']
    data=read(ROOT/'G_turf0_1550/01_DA42_rotate/trial.json')
    c=lens_from_record(dict(edge=data['edge'],cameras=data['lenses']),0,True)
    rows=[]
    for label,cmd in plans()['indicators']:
        a=parse_trial([label]+cmd.split())
        for k,p in enumerate(bases):
            v,extent,bottom=points(a.east_mps,a.north_mps,k)
            anchor=np.asarray(p)+[0,0,5.7]
            xy,valid=c.project(anchor)
            tip,_=c.project(v+anchor)
            delta=(tip-xy).mean(0)
            rows.append(dict(tag=label,fixture=k,visible_gate=int(valid),x=round(float(xy[0]),2),y=round(float(xy[1]),2),
                 dx=round(float(delta[0]),2),dy=round(float(delta[1]),2),radial_bound=round(extent,3),low_bound=round(bottom,3)))
    export('wind_geometry.csv',rows)
    for row in rows:
        if row['visible_gate']:print(*row.values())
if __name__=='__main__':check()
