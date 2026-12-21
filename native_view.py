"""Single-eye exports at sensor resolution. The six independent cameras
are active, and the encoded video includes the complete attribution strip.
"""
from night_report import ROOT,OUT,read,export,write,inspect
from optics import lens_from_record
from pathlib import Path
from html import escape
import shutil,sys,json
import numpy as np
import cv2
cv2.setNumThreads(1)
models=['Equidistant','Rectilinear','Equisolid','Stereographic']
fits=['Inscribed','Width','Diagonal']
def optics(d):
    camera=d['lenses']['cam0']
    lens=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),0,True)
    assert len(d['lenses'])==6
    assert np.max(np.abs(lens.center-[(lens.w-1)/2,(lens.h-1)/2]))<.501
    def field(n):
        # Total angular sweep along an axis, including fields above 180 deg.
        extent=min(n*.5,lens.radius,lens.rgrid[-1])
        return round(float(2*np.degrees(np.interp(extent,lens.rgrid,lens.tgrid))),2)
    ratio=min(('1:1','4:3','16:9'),key=lambda s:abs(lens.w/lens.h-int(s.split(':')[0])/int(s.split(':')[1])))
    y,x=np.ogrid[:lens.h,:lens.w]
    gate=((x-lens.center[0])**2+(y-lens.center[1])**2)<=min(lens.radius,lens.rgrid[-1])**2
    centers=np.stack([c['enu'] for c in d['lenses'].values()])
    dists=np.linalg.norm(centers-np.roll(centers,1,axis=0),axis=1)
    assert np.max(abs(dists-.12))<.002
    return dict(model=models[camera['projection']],fit=fits[camera['fit']],setting_deg=camera['fov'],width=lens.w,height=lens.h,
        aspect=ratio,horizontal_deg=field(lens.w),vertical_deg=field(lens.h),valid_pct=round(float(gate.mean()*100),2),
        central_px_per_deg=round(float(lens.f*np.pi/180),3),electrons=camera['electrons'],noise_key=camera.get('noise_key',''))

def review(p):
    folder=p/'00_B739_ring'
    d=read(folder/'trial.json')
    meta=optics(d)
    film=read(folder/'film.json')
    assert film['camera_indices']==[0] and len(film['serials'])==film['frames']
    assert d['progress']>=99.9 and 'Google' in d['maps']
    assert film['size'][0]==meta['width'] and film['size'][1]>meta['height']
    assert film['distinct_source_frames']+film['held_slots']==film['frames']
    src=folder/'Live.mp4'
    target=OUT/(p.name+'.mp4')
    if not target.is_file() or target.stat().st_size!=src.stat().st_size or target.stat().st_mtime<src.stat().st_mtime:
        tmp=target.with_suffix('.check.mp4')
        shutil.copyfile(src,tmp)
        inspect(tmp,film['frames'],film['size'])
        tmp.replace(target)
    stats=d['stats']
    return dict(file=target.name,**meta,live_fps=round(stats['delivery_fps'],2),p95_age_ms=round(stats['p95_age_ms'],2),
        held_pct=round(100*film['held_slots']/film['frames'],2),source_gaps=stats['skipped'],gpu_skips=stats['gpu_skips'],
        seconds=round(film['seconds'],3),frames=film['frames'],video_height=film['size'][1])

def table(rows):
    body=[]
    for r in rows:
        text=f"{r['model']} {r['setting_deg']:g}°"
        label='Added sensor noise' if r['electrons'] else r['fit']+' fit'
        file=escape(r['file'])
        body.append(f"""<tr><td><a href="{file}">{text}</a><small>{label}</small></td>
        <td>{r['width']} × {r['height']}<small>{r['aspect']}</small></td>
        <td>{r['horizontal_deg']:g}° × {r['vertical_deg']:g}°<small>{r['valid_pct']:g}% active</small></td>
        <td>{r['central_px_per_deg']}</td><td>{r['live_fps']}</td><td>{r['p95_age_ms']}</td><td>{r['held_pct']}%</td></tr>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>MicaPlex · Lens comparison</title>
    <style>body{background:#10181d;color:#eff6f8;font:16px/1.52 system-ui;margin:4vw auto;padding:0 4vw;max-width:1120px}
    h1{font-size:clamp(2rem,5vw,4.5rem);letter-spacing:-.04em;line-height:1.08;margin:.5em 0}
    p{max-width:78ch;color:#c0d2db}a{color:#88e3ce;text-underline-offset:.18em}
    div{overflow:auto}table{font-variant-numeric:tabular-nums;border-collapse:collapse;width:100%;text-align:right}
    td,th{border-bottom:1px solid #30434e;padding:.72em;white-space:nowrap}
    td:nth-child(-n+3),th:nth-child(-n+3){text-align:left}th,small{font-size:.85em;color:#b2cad4}small{display:block}
    tr:hover{background:#1b3036}</style>
    <main><a href="index.html">KDAB review</a> · <a href="native_views.csv">Measurement CSV</a>
    <h1>One view, different lenses</h1><p>The simulated rooftop rig records a 737 departure. Each link opens the
    runway-facing camera at its full pixel dimensions. All six cameras rendered independently during the test.
    The attribution strip sits below the sensor area.</p>
    <p>Inscribed fit keeps the entire circular image in view. Width fit spans the sensor horizontally.
    Diagonal fit fills its corners. The usable field shows how much of a lens setting reaches the active rectangle.</p>
    <div><table><thead><tr><th>Open video</th><th>Sensor</th><th>Usable field</th><th>Center px/°</th>
    <th>Live fps</th><th>Age p95, ms</th><th>Held</th></tr></thead><tbody>"""+''.join(body)+"""</tbody></table></div>
    <p>Live fps measures new six-camera updates per second. Age runs from capture to receipt on this PC.
    Held is the proportion of 30 fps playback frames repeating a previous update. Center sampling describes
    the projection before blur, resampling and compression. The cameras have no measured rooftop calibration.</p></main></html>"""

def test():
    d=read(ROOT/'E2_toe0_rigfilm/00_B739_ring/trial.json')
    r=optics(d)
    assert abs(r['horizontal_deg']-190)<.005 and abs(r['valid_pct']-np.pi*25)<.1
    for fit in [0,1,2]:
        w,h=1024,576
        radius=[h,w,np.hypot(w,h)][fit]*.5
        d['lenses']['cam0'].update(height=h,f_px=float(radius/(np.pi/2)),fov=180,fit=fit,projection=0)
        v=optics(d)
        assert abs(v['horizontal_deg']-[180.,180.,156.8836][fit])<.03
        print(v['fit'],v['horizontal_deg'],v['vertical_deg'],v['valid_pct'])
    assert 'href="sample.mp4"' in table([dict(r,file='sample.mp4',live_fps=25,p95_age_ms=100,held_pct=17)])
def run():
    rows=[review(p) for p in ROOT.glob('N3_eye*') if read(p/'state.json',{}).get('stage')=='complete']
    if rows:
        rows.sort(key=lambda r:(r['model'],r['setting_deg'],r['width'],-r['height'],r['electrons'],fits.index(r['fit'])))
        export('native_views.csv',rows)
        html=table(rows)
        if (OUT/'SensorPairs_chapters.csv').exists():
            html=html.replace('<div><table>',"""<p><a href="SensorPairs.mp4">Watch eight side-by-side comparisons</a>
                · <a href="SensorPairs_chapters.csv">Chapters and timing differences</a></p>
                <p>Each chapter shows ten seconds from two independent passes at the same pixel scale.
                Alignment uses the simulation clock. The video keeps frame holds from both recordings.</p><div><table>""")
        import csv
        def load_table(file):
            if not (OUT/file).is_file():return []
            with (OUT/file).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
        bounds={r['run']:r for r in load_table('native_bounds.csv')}
        notes=[]
        if bounds and all(Path(r['file']).stem in bounds for r in rows):
            notes.append("""<h2>Aircraft size in the runway-facing camera</h2>
              <p>These estimates project the 737 body and wings at the actual video times. Width is the horizontal extent in sensor pixels when the complete projected hull is inside the frame. Time includes repeated video frames. Terrain or buildings can still obscure a plane.</p>
              <div><table><thead><tr><th>Lens</th><th>Fit</th><th>Sensor</th><th>Full aircraft</th>
              <th>Min px</th><th>Median px</th><th>Max px</th></tr></thead><tbody>""")
            for r in rows:
                b=bounds[Path(r['file']).stem]
                assert int(b['frames'])==r['frames']
                noise=' · noise' if r['electrons'] else ''
                notes.append(f"""<tr><td><a href="{r['file']}">{r['model']} {r['setting_deg']:g}°{noise}</a></td>
                        <td>{r['fit']}</td><td>{r['width']} × {r['height']}</td>
                        <td>{b['full_seconds']} s</td><td>{b['width_min_px'] or '—'}</td>
                        <td>{b['width_median_px'] or '—'}</td><td>{b['width_max_px'] or '—'}</td></tr>""")
            notes.append('</tbody></table></div><a href="native_bounds.csv">Projection measurements</a>')
        rays=load_table('sensor_rays.csv')
        if rays:
            winners=sum(r['best']=='True' for r in rays)
            notes.append(f"""<h2>Do the lens models agree?</h2>
                <p>In {winners} of {len(rays)} comparisons, ground detail aligned more closely at the predicted coordinates
                than after a one-pixel shift in any cardinal direction. Each comparison uses one eye and the 1024 px
                equisolid view from the same position. This checks consistency within the simulation.
                <a href="sensor_rays.csv">Cross-lens checks</a></p>""")
        html=html.replace('</main>', ''.join(notes)+'</main>')
        write(OUT/'Native.html',html)
        for r in rows:print(r['file'],r['width'],r['height'],r['live_fps'],r['held_pct'])
if __name__=='__main__':test();run()
