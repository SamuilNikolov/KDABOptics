"""Reference animation clock and post-hoc silhouettes. Independent of the detector."""
import numpy as np
from functools import lru_cache
from sitegeo import read_json

def animation(key, spec, local_time):
    t=local_time%spec['period']
    ev=spec['events']
    jet=key in ('A320neo','B739')
    d=8 if jet else 5
    def ramp(q):
        q=min(max(q,0),1)
        return q*q*(3-2*q)
    def area(q):
        if q<=0:return 0
        return q-.5 if q>=1 else q**3*(1-.5*q)
    extension=1 if key=='C172P' else 1-ramp((t-ev['liftoff']-2)/d)+ramp((t-ev['final']+d)/d)
    up=ev['liftoff']/2
    down=ev['touchdown']+8-ev['final']
    low=917 if jet else 813
    delta=(4387 if jet else 2527 if key=='C172P' else 2237)-low
    turns=(spec['period']*low+delta*(ev['final']+(down-up)/2))/60
    low+=(round(turns)-turns)*60/spec['period']
    rpm=low+delta*(ramp(t/up)-ramp((t-ev['final'])/down))
    phase=6*(t*low+delta*(up*area(t/up)-down*area((t-ev['final'])/down)))
    return dict(gear=extension,rpm=rpm,shaft_deg=phase%360)

@lru_cache(None)
def sections():
    return read_json('Data/section_hulls.json')

def transform(role,p,pivot,gear,shaft):
    # OBJ cm to UE local cm, then actor forward/right/up in metres.
    rotor=role.startswith('Rotor')
    angle=np.radians(shaft if rotor else (1-gear)*(90 if role=='MainR' else -90))
    c,s=np.cos(angle),np.sin(angle)
    mat=np.array([[c,0,s],[0,1,0],[-s,0,c]] if role=='Nose' else [[1,0,0],[0,c,-s],[0,s,c]])
    return ((np.subtract(p,pivot)*[1,-1,1])@mat.T+np.array(pivot)*[1,-1,1])*[-.01,-.01,.01]

@lru_cache(64)
def posed_hull(key,gear,shaft):
    v=[]
    for role,item in sections()[key].items():
        if role=='Body':
            v.append(np.array(item['points'])*[-.01,.01,.01])
        elif role.startswith('Rotor') or gear>0:
            v.append(transform(role,item['points'],item['pivot'],gear,shaft))
    return np.vstack(v)

@lru_cache(None)
def archived_hulls():
    return {k:np.array(h) for k,h in read_json('Data/Archive/hulls_v1.json').items()}

def envelope(key,state,legacy):
    if 'moving_sections' not in state:return archived_hulls()[key]
    if not state.get('moving_sections'):return legacy
    return posed_hull(key,state['gear'],state['shaft_deg'])
