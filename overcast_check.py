"""Audit six directions together and keep narrow-angle shots separate."""
from night_exposure import ROOT,measure,read,export,np

def metrics():
    results=[]
    for run in sorted(ROOT.glob('X5_level*')):
        if read(run/'state.json',{}).get('stage')!='complete':continue
        for file in sorted(run.glob('*/trial.json')):
            obs=measure(file.parent)
            for band in ('field','horizon','up','down'):
                match=[r for r in obs if r['region']==band]
                if not match:continue
                r=match[0]
                metric=lambda key:round(float(np.median([q[key] for q in match])),2)
                results.append(dict(run=run.name,take=file.parent.name,band=band,eyes=len(match),ev=r['ev'],
                    sky_factor=r['sky_factor'],median_per_eye_luma=metric('p50'),
                    darkest_eye=min(q['p50'] for q in match),brightest_eye=max(q['p50'] for q in match),
                    max_near_black_pct=max(q['near_black_pct'] for q in match),
                    max_bright_channel_pct=max(q['bright_channel_pct'] for q in match)))
    export('overcast.csv',results)
    return results

if __name__=='__main__':
    for r in metrics():print(*r.values())
