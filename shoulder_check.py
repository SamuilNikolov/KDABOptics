"""Check monotonicity, black level, highlight rolloff and live shader metadata."""
from night_report import ROOT,read,export
from night_exposure import measure
import numpy as np

def samples(x,strength):
    base=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)
    response=x*(3.6*x+1.24)/(x*(3.6*x+1.60)+1.)
    y=base+strength*(response-base)
    assert np.isfinite(y).all() and np.all(np.diff(y)>=0) and y.max()<=1. and y[0]==0.
    return 255*np.where(y>.0031308,1.055*y**(1/2.4)-.055,12.92*y)
def probe():
    values=np.r_[0,np.geomspace(1e-7,65504.,100001)]
    table=[]
    xs=np.array([0.,.003,.01,.03,.06,.12,.18,.36,.5,1.,2.,4.,8.,16.])
    for strength in [0.,.5,1.]:
        samples(values,strength)
        response=samples(xs,strength)
        print(strength,np.round(response,2))
        for x,y in zip(xs,response):
            table.append(dict(shoulder=strength,linear=x,code=round(float(y),3)))
    export('shoulder_curve.csv',table)
    rows=[]
    for path in sorted(ROOT.glob('E[23]_toe*')):
        if read(path/'state.json',{}).get('stage')!='complete':continue
        for take in sorted(path.glob('*/trial.json')):
            data=read(take)
            assert data['shoulder']==.5*int(path.name[6])
            for m in measure(take.parent):
                if m['eye'] not in ('cam0','cam1'):continue
                rows.append(dict(**m,delivered=round(data['stats']['delivery_fps'],3)))
                if m['eye']=='cam0':print(path.name,take.parent.name,m['region'],m['p10'],m['p50'],m['p90'])
    if rows:export('shoulder_trial.csv',rows)
if __name__=='__main__':probe()
