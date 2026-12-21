"""Evaluate a proposed fleet-only shared layer. Each sensor keeps independent static occlusion."""
from itertools import combinations
import numpy as np
from flight import Fleet
from night_report import ROOT,read,export
from optics import lens_from_record
radii={'C172P':10.,'DA42':12.,'DA62':12.,'A320neo':32.,'B739':34.}
def bounds(t,cam,edge,cube,fleet):
    p=fleet.at(t)
    keys=list(radii)
    vec=np.stack([p[k][:,:3]-cam for k in keys],axis=1)
    d=np.linalg.norm(vec,axis=2)
    unit=vec/d[:,:,None]
    radius=np.array(list(radii.values()))
    baseline=.1201
    alpha=np.arcsin((radius+2*baseline)/d)
    overlap=np.zeros(len(t),bool)
    for i,j in combinations(range(len(keys)),2):
        overlap|=np.sum(unit[:,i]*unit[:,j],axis=1)>np.cos(alpha[:,i]+alpha[:,j])
    # Ray correction at actor origin vs a point up to R m fore/aft.
    # Conservative derivative bound for calibrated 190° equidistant and equisolid.
    bound=edge*.64*baseline*(radius+baseline)/(d-radius-2*baseline)**2
    texel=1.225*baseline*cube/(d-radius-2*baseline)
    valid=(texel.max(1)<.48)&~overlap
    return dict(samples=len(t),edge=edge,cube=cube,min_range_m=round(float(d.min()),3),
        anchor_approx_px=round(float(bound.max()),5),max_cube_shift_texels=round(float(texel.max()),4),
        overlap_pct=round(float(np.mean(overlap)*100),3),
        eligible_pct=round(float(np.mean(valid)*100),3))
def study():
    fleet=Fleet()
    info=read(ROOT/'P_ring2/00_B739_ring/trial.json')
    lenses=[lens_from_record(dict(edge=info['edge'],cameras=info['lenses']),j,True) for j in range(6)]
    ref=np.mean([l.eye for l in lenses],axis=0)
    assert .1199<np.linalg.norm(ref-lenses[0].eye)<.1201
    out=[]
    for label,t in [('cycle',np.arange(0,4800,.25)),('take',np.arange(-12,12,.04)+fleet.event('B739','liftoff')+6.8),
                    ('film',np.arange(-12,12,.04)+fleet.event('B739','liftoff')+20.8)]:
        for edge,cube in [(768,768),(1024,1024),(1280,1280),(1536,1536)]:
            out.append(dict(scenario=label,**bounds(t,ref,edge,cube,fleet)))
    export('parallax_budget.csv',out)
    return out
if __name__=='__main__':
    for row in study():print(row)
