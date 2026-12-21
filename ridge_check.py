"""Matched 6 degree framing. Describe skyline faceting, not absolute realism."""
from wet_registration import load,ROOT,read,export,np,cv2
cv2.setNumThreads(1)
def metrics(p):
    a=load(p,0,720)
    assert a.shape==(720,1280)
    # Mark the first contrast below a known clear band, then measure fine
    # shading behind it. Some of the straight segments can be building roofs.
    delta=np.median(a[202:226],axis=0)-a
    foreground=delta>11.
    foreground[:230]=False
    line=np.argmax(foreground,axis=0)
    valid=(line>231)&(line<328)
    assert valid.mean()>.85
    windows=np.lib.stride_tricks.sliding_window_view(line,13)
    valid_windows=np.lib.stride_tricks.sliding_window_view(valid,13).all(axis=1)
    columns=np.flatnonzero(valid_windows)+6
    windows=windows[valid_windows]
    x=np.arange(-6,7)
    fit=windows.mean(1)[:,None]+np.outer(windows@x,x)/(x@x)
    linear=np.std(windows-fit,axis=1)<.48
    straight=np.mean(linear)
    sectors={f'linear_{start}_pct':round(100*float(linear[(columns>=start)&(columns<start+320)].mean()),2)
             for start in range(0,1280,320)}
    hf=a-cv2.GaussianBlur(a,(9,9),1.5)
    y=np.arange(720)[:,None]-line
    texture=np.std(hf[valid&(y>=7)&(y<35)])
    n,_,stats,_=cv2.connectedComponentsWithStats(foreground[230:342].astype('uint8'))
    detached=sum(1 for x,y,w,h,size in stats[1:] if size>18 and y+h<111 and x>2 and x+w<1278)
    return dict(tag=p.parent.name,actor=read(p/'trial.json')['actor'],coverage_pct=round(100*valid.mean(),1),
        linear_pct=round(100*straight,2),detail_rms=round(float(texture),3),isolated_patches=detached,
        fps=round(read(p/'trial.json')['stats']['delivery_fps'],2),**sectors)
def compare():
    """Keep the cameras, sun and exposure fixed. Quantify the image footprint
    of requesting more distant tiles. A change alone is not a quality gain."""
    rows=[]
    for take in ['00_B739_rotate','01_A320neo_land']:
        ref=ROOT/'V5_rim1'/take
        if not (ref/'trial.json').exists():continue
        meta=read(ref/'trial.json')
        ref_image=load(ref,0,720).astype('f')
        for k in [10,11,12]:
            p=ROOT/f'V5_rim{k}'/take
            if read(p.parent/'state.json',{}).get('stage')!='complete':continue
            current=read(p/'trial.json')
            for key in ['enu','forward','right','up','ev','height','fov','f_px','electrons']:
                assert np.allclose(meta['lenses']['cam0'][key],current['lenses']['cam0'][key],rtol=0,atol=1e-5)
            for key in ['sun_azimuth','sun_elevation','sky_factor','fog_density']:
                assert np.isclose(meta['weather'][key],current['weather'][key])
            assert min(current['progress'],meta['progress'])>=99.9
            trial=load(p,0,720).astype('f')
            delta=abs(trial-ref_image)
            for name,y,z in [('sky',0,200),('horizon',230,340),('field',430,720)]:
                region=delta[y:z]
                changed=np.where(region>3)[1]
                rows.append(dict(run=p.parent.name,actor=current['actor'],area=name,
                    pixels=region.size,above3=len(changed),above10=int((region>10).sum()),
                    first_x=int(changed.min()) if len(changed) else '',last_x=int(changed.max()) if len(changed) else '',
                    peak=round(float(region.max()),2),mean=round(float(region.mean()),4)))
    if rows:export('skyline_coverage.csv',rows)
    for r in rows:
        if r['area']=='horizon':print(*r.values())

if __name__=='__main__':
    rows=[]
    for tag in ('G_turf0_2050','V_city0','V_city1','V_city2','V_wood0','V_wood1','V2_west0','V2_west3','V2_west4','V2_west1',*[d.name for d in sorted(ROOT.glob('V3_axis*'))],
                *[d.name for d in sorted(ROOT.glob('V5_rim*')) if read(d/'state.json',{}).get('stage')=='complete']):
        for q in sorted((ROOT/tag).glob('*/trial.json')):
            if q.parent.name.endswith(('B739_rotate','A320neo_land')):
                rows.append(metrics(q.parent))
                print(*rows[-1].values())
    export('ridge_check.csv',rows)
    compare()
