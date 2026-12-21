"""Pure geometric sampling of the scripted airframes, without inferring image content."""
from optics import lens_from_record,axes,np
from flight import Fleet
from night_report import ROOT,read,export
spans={'B739':35.8,'DA42':13.55,'DA62':14.6,'A320neo':35.8,'C172P':10.9728}
def study():
    fleet=Fleet()
    rows=[]
    worst=0.
    for d in sorted(ROOT.iterdir()):
        if not d.is_dir() or read(d/'state.json',{}).get('stage')!='complete':continue
        if d.name.startswith('smoke'):continue
        for run in sorted(d.glob('*/trial.json')):
            case=run.parent
            test=read(run)
            key=test.get('actor')
            if key not in spans:continue
            rec=dict(edge=test['edge'],cameras=test['lenses'])
            timeline=np.loadtxt(case/'timestamps.csv',delimiter=',',skiprows=1,ndmin=2)
            poses=fleet.at(timeline[:,3])[key]
            basis=np.stack([axes(*angles) for angles in poses[:,3:6]])
            body=poses[:,:3]+basis[:,2]*(4.7 if key in ('B739','A320neo') else 1.25)
            half=basis[:,1]*spans[key]*.5
            line=np.stack([body-half,body,body+half],1)
            for i in range(len(rec['cameras'])):
                s=rec['cameras'][f'cam{i}']
                if 'projection' not in s:continue
                lens=lens_from_record(rec,i,cropped=True)
                full=lens_from_record(rec,i)
                x=np.linspace(1,lens.w-2,27);y=np.linspace(1,lens.h-2,23)
                grid=np.stack(np.meshgrid(x,y),2)
                rays,valid=lens.rays(grid)
                pixel,ok=lens.project(lens.eye+rays*100)
                assert np.all(ok[valid])
                error=float(abs(pixel[valid]-grid[valid]).max())
                worst=max(worst,error)
                assert error<.002,(run,i,error)
                fullpix,fullok=full.project(lens.eye+rays*100)
                assert np.all(fullok[valid])
                assert np.max(abs(fullpix[valid]-pixel[valid]-[0,(full.h-lens.h)/2]))<1e-5
                uv,inside=lens.project(line)
                both=inside.all(axis=1)
                width=np.linalg.norm(uv[:,0]-uv[:,2],axis=1)
                distance=np.linalg.norm(body-lens.eye,axis=1)
                # Standardized broadside 10 m reference centred at 1 km.
                standard=2*lens.f*lens.law(np.arctan(.005))
                rows.append(dict(session=d.name,take=case.name,camera=i,model=s['projection'],fov=s['fov'],
                    width=lens.w,height=lens.h,fit=s['fit'],target=key,span_m=spans[key],
                    reference_10m_at_1km_px=round(standard,3),axis_sample_mrad=round(1000/lens.f,5),
                    median_slant_m=round(float(np.median(distance)),2),center_inside_pct=round(100*inside[:,1].mean(),2),
                    both_tips_inside_pct=round(100*both.mean(),2),
                    median_nominal_span_px=round(float(np.median(width[both])),2) if both.any() else '',
                    max_nominal_span_px=round(float(width[both].max()),2) if both.any() else '',
                    max_roundtrip_px=error))
    assert rows
    export('sampling.csv',rows)
    print(len(rows),'geometric camera checks, largest round-trip residual',worst,'px')
if __name__=='__main__':study()
