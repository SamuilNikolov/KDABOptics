"""Recheck every coded frame against the BGR bytes sent to both encoders.
The RGB file includes repeated frames at 30 Hz. The serial and time logs
identify genuine updates. This is lossless only after UE sensor development.
"""
from night_report import ROOT,OUT,read,write,export
from pathlib import Path
import zlib,subprocess,json,sys,numpy as np,cv2
cv2.setNumThreads(1)

def verify(folder):
    m=read(folder/'SensorRGB.json')
    film=read(folder/'film.json')
    expected=m['crc32']
    w,h=m['size']
    assert m['size']==film['size'] and m['fps']==film['output_fps']==30
    assert len(expected)==film['frames'] and m['serials']==film['serials']
    assert len(film['camera_indices'])==1
    src=folder/m['file']
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','packet=pts_time','-of','json',str(src)]))
    times=np.array([float(p['pts_time']) for p in probe['packets']])
    assert len(times)==len(expected) and abs(times-np.arange(len(expected))/30.).max()<.00051
    args=['ffmpeg','-v','error','-nostdin','-threads','1','-i',str(src),'-filter_threads','1',
          '-f','rawvideo','-pix_fmt','bgr24','pipe:1']
    with subprocess.Popen(args,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            for i,crc in enumerate(expected):
                buf=proc.stdout.read(w*h*3)
                assert len(buf)==w*h*3 and zlib.crc32(buf)==crc,(folder.name,i)
            assert not proc.stdout.read(1)
        finally:proc.stdout.close()
        assert proc.wait(timeout=25)==0
    assert all(expected[i]==expected[i-1] for i in range(1,len(expected)) if m['serials'][i]==m['serials'][i-1])
    return dict(matched=len(expected),unique=len(set(m['serials'])),held=film['held_slots'],
        rgb_mb=round(src.stat().st_size/1e6,2),review_mb=round((folder/'Live.mp4').stat().st_size/1e6,2))

def check_sensor(folder,trial,eye):
    # Serial zero of the video must also match the separately saved first
    # sensor raster, including all rows and columns of its active aperture.
    from film_detail import first_image
    meta=read(folder/'SensorRGB.json')
    timestamps=np.genfromtxt(folder/'timestamps.csv',delimiter=',',names=True,max_rows=1)
    assert eye==0 and meta['serials'][0]==timestamps['serial']
    w,h=meta['size']
    rows=trial['lenses']['cam0']['height']
    y=(w-rows)//2
    sensor=cv2.imdecode(np.fromfile(folder/'Start.png',np.uint8),1)[y:y+rows]
    args=['ffmpeg','-v','error','-nostdin','-threads','1','-i',str(folder/meta['file']),
          '-frames:v','1','-filter_threads','1','-f','rawvideo','-pix_fmt','bgr24','pipe:1']
    rgb=np.frombuffer(subprocess.check_output(args),np.uint8).reshape(h,w,3)[:rows]
    assert np.array_equal(sensor,rgb)
    review=first_image(folder/'Live.mp4',meta['size'])[:rows]
    luma=cv2.transform(sensor.astype('f'),np.array([[.0722,.7152,.2126]],'f'))
    residual=luma-review
    return dict(first_native_identical=True,first_review_psnr_db=round(float(-10*np.log10(max(1e-9,(residual**2).mean())/255**2)),2))

def run():
    rows=[]
    for p in [*sorted(ROOT.glob('N4_rgb*')),*sorted(ROOT.glob('C5_vis*'))]:
        if read(p/'state.json',{}).get('stage')!='complete':continue
        for file in p.glob('*/SensorRGB.json'):
            trial=read(file.parent/'trial.json')
            m=verify(file.parent)
            name=next(iter(read(file.parent/'film.json')['camera_indices']))
            cam=trial['lenses'][f'cam{name}']
            r=dict(run=p.name,shot=file.parent.name,eye=name,height=cam['height'],electrons=cam['electrons'],
                fog=round(trial['weather']['fog_density'],6),
                fps=round(trial['stats']['delivery_fps'],2),age95_ms=round(trial['stats']['p95_age_ms'],2),
                source_skips=trial['stats']['skipped'],**m,**check_sensor(file.parent,trial,name))
            rows.append(r)
            print(*r.values())
    if rows:
        export('lossless.csv',rows)
        links=[]
        for r in rows:
            p='../'+r['run']+'/'+r['shot']+'/'
            links.append(f"""<tr><td>{r['shot'][3:]} · fog {r['fog']:g}</td><td>{r['height']} px</td><td>{r['electrons']}</td>
            <td>{r['fps']}</td><td>{r['unique']} / {r['matched']}</td><td>{r['rgb_mb']} MB</td>
            <td><a href="{p}Live.mp4">MP4</a> · <a href="{p}SensorRGB.mkv">RGB</a> · <a href="{p}SensorRGB.json">Checksums</a> · <a href="{p}timestamps.csv">Times</a></td></tr>""")
        write(OUT/'Lossless.html',"""<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width"><title>MicaPlex · RGB capture</title>
        <style>body{background:#10181d;color:#eff6f8;font:16px/1.55 system-ui;margin:5vw auto;padding:0 4vw;max-width:1080px}
        p{max-width:75ch;color:#bfccd4}a{color:#88e3ce}div{overflow:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%}
        td,th{padding:.75em;text-align:left;white-space:nowrap;border-bottom:1px solid #32454f}</style><main>
        <a href="index.html">KDAB review</a> · <a href="lossless.csv">Benchmarks</a><h1>Recording sensor colour</h1>
        <p>Each pair comes from a single live run. The MP4 is for playback. The Matroska file preserves the
        8-bit sensor output, including grain and colour detail, before video compression for the MP4. It is
        developed RGB with credits. All decoded RGB frames passed a byte checksum test.</p>
        <p>Use a player with H.264 RGB support for the MKV file. Both videos display 30 frames per second.
        The count shows distinct source updates over total video frames. To recover the simulated times, match
        the serial list in the checksums to the serial column in Times and read scene_s.</p>
        <div><table><thead><tr><th>View</th><th>Sensor height</th><th>Electrons</th><th>Live fps</th><th>Updates</th>
        <th>RGB size</th><th>Files</th></tr></thead><tbody>"""+''.join(links)+"""</tbody></table></div></main></html>""")

def test():
    from encoder_check import Record,Film,BASE,tempfile
    rng=np.random.default_rng(781)
    e=384;h=216
    f=Record(meta=dict(edge=e,cameras={'cam0':dict(height=h,projection=1,fov=85,fit=1)}),
             bgr=np.empty((2*e,3*e,3),'u1'))
    with tempfile.TemporaryDirectory(dir=BASE) as temp:
        p=Path(temp)
        a=Record(prime=True,program='timing',tag='test',edge=e,rgb_copy=True,parallel_film=True)
        writer=Film(a,p,f,[0],'B739')
        try:
            for i,t in enumerate((0.,.058,.079,.152,.218)):
                f.serial=i;f.captured=t
                f.bgr=rng.integers(0,256,size=f.bgr.shape,dtype='uint8')
                if i==0:cv2.imencode('.png',f.bgr[:e,:e])[1].tofile(p/'Start.png')
                writer(f)
        finally:writer.close()
        result=verify(p)
        assert (result['matched'],result['unique'],result['held'])==(7,4,3)
        (p/'timestamps.csv').write_text('serial,capture\n0,0\n1,0.058\n')
        print(check_sensor(p,dict(lenses={'cam0':dict(height=h)}),0))
        print(result)
if __name__=='__main__':
    if '--test' in sys.argv:test()
    else:run()
