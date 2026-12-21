"""Offline layout sweep. Use the real sensor format to select pitches worth rendering."""
from night_report import ROOT,export,read
from optics import np,axes,lens_from_record
from night_coverage import sample_coverage

def orientations(eyes,pitch):
    for i,eye in enumerate(eyes):eye.R=axes(60*i,pitch,0)

def survey(eyes):
    # A 60 degree repeating arrangement of identical gates, including the
    # endpoints at 0 and 60 degrees. Probe the horizon and zenith separately.
    az=np.radians(np.linspace(0.,60.,31))
    z=np.r_[0.,(np.arange(60)+.5)/60.,1.]
    d=np.sqrt(1.-z*z)[:,None]
    rays=np.stack([d*np.sin(az),d*np.cos(az),np.broadcast_to(z[:,None],d.shape[:1]+az.shape)],-1)
    results=[]
    for p in range(61):
        orientations(eyes,p)
        count=np.sum([eye.project(rays+eye.eye)[1] for eye in eyes],axis=0)
        sky=count[1:-1,:-1]
        # Prefer at least two active lenses across the horizon, then maximize
        # redundant sky coverage, then coverage by any lens and the worst count.
        score=(min(2,count[0].min()),np.sum(sky>=2),np.sum(sky>=1),count.min(),np.sum(sky>=3))
        results.append((score,p))
    return max(results,key=lambda item:item[0])[1]

def run():
    rows=[]
    for path in sorted(ROOT.glob('P_ring*/00_B739_ring/trial.json')):
        if read(path.parent.parent/'state.json',{}).get('stage')!='complete':continue
        data=read(path)
        eyes=[lens_from_record({'edge':data['edge'],'cameras':data['lenses']},i,True) for i in range(6)]
        measured=sample_coverage(eyes)
        old=np.degrees(np.arcsin(eyes[0].R[0,2]))
        p=survey(eyes)
        orientations(eyes,p)
        candidate=sample_coverage(eyes)
        if candidate['stereo_sky_pct']<=measured['stereo_sky_pct'] and candidate['min_observed_eyes']<=measured['min_observed_eyes']:
            p=round(float(old),2);candidate=measured
        rows.append(dict(session=path.parent.parent.name,original_tilt_deg=round(float(old),2),
             candidate_tilt_deg=p,original_two_view_pct=measured['stereo_sky_pct'],candidate_two_view_pct=candidate['stereo_sky_pct'],
             original_min=measured['min_observed_eyes'],candidate_min=candidate['min_observed_eyes'],
             candidate_horizon_min=candidate['min_horizon_eyes'],candidate_zenith=candidate['zenith_eyes']))
    export('tilt_candidates.csv',rows)
    return rows
if __name__=='__main__':
    for row in run():print(*row.values())
