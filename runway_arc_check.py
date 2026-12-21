"""Bound clipping of all aircraft vertices at measured capture times.
No inference, segmentation or estimate of real-world mount accuracy.
"""
from passage_check import ROOT,read,export,np,Fleet,hull,directions,axes,lens_from_record
import csv
def check(fleet,row,i,meta,times,predict):
    actor=row['actor']
    lens=lens_from_record(dict(edge=meta['edge'],cameras=meta['lenses']),i,True)
    R=axes(258.128+float(row['yaw']),float(row['pitch']),0)
    fov=float(row['context' if i else 'primary'])
    if predict:
        lens.R=R
        lens.f=lens.w*.5/np.tan(np.radians(fov*.5))
    else:
        assert actor==meta['actor'] and lens.model==1
        assert abs(lens.spec['fov']-fov)<.001 and np.allclose(lens.R,R,atol=.0001)
    edges=[]
    widths=[]
    for split in np.array_split(times,max(1,len(times)//30)):
        rays=directions(fleet,actor,split,lens,hull(actor))@lens.R.T
        assert np.min(rays[...,0])>0
        pixels=lens.center+lens.f*rays[...,1:]*[1,-1]/rays[...,:1]
        gap=np.minimum(pixels+.5,np.array([lens.w,lens.h])-.5-pixels).min(axis=(1,2))
        edges.extend(gap)
        widths.extend(np.ptp(pixels[...,0],axis=1))
    assert min(edges)>0,(actor,i,min(edges))
    return dict(actor=actor,kind=row['kind'],eye=i,fov=fov,frames=len(times),clipped=sum(x<0 for x in edges),
        minimum_margin_px=round(float(min(edges)),2),min_width_px=round(float(min(widths)),2),max_width_px=round(float(max(widths)),2))
def run():
    fleet=Fleet()
    out=[]
    with (ROOT/'Review/runway_arc.csv').open(encoding='utf-8-sig') as file:
        rows={(r['kind'],r['actor']):r for r in csv.DictReader(file)}
    assert len(rows)==10
    ref=read(ROOT/'G3_grain2_1500/00_B739_rotate/trial.json')
    for row in rows.values():
        times=float(row['center_s'])+np.linspace(-9.2,9.2,553)
        for i in (0,1):out.append(dict(run='forecast',**check(fleet,row,i,ref,times,True)))
    for d in sorted([*ROOT.glob('[AM]4_*'),*ROOT.glob('M[67]_*'),*ROOT.glob('C5_vis*')]):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        req=read(d/'request.json')
        if req['program'] not in ('departure','landing'):continue
        for path in d.glob('*/trial.json'):
            shot=path.parent
            meta=read(path)
            row=rows[req['program'],meta['actor']]
            log=np.genfromtxt(shot/'timestamps.csv',delimiter=',',names=True)
            assert set(read(shot/'film.json')['serials'])<=set(log['serial'])
            for i in range(req['active']):out.append(dict(run=d.name,**check(fleet,row,i,meta,log['scene_s'],False)))
    export('arc_framing.csv',out)
    for kind in ['forecast','measured']:
        subset=[r for r in out if (r['run']=='forecast')==(kind=='forecast')]
        if subset:print(kind,len(subset),'views',sum(r['frames'] for r in subset),'samples, minimum margin',min(r['minimum_margin_px'] for r in subset))
if __name__=='__main__':run()
