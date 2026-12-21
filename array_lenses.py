"""Match one fixed direction across six live recordings without scaling the gates."""
from cadence_reel import text
from native_pairs import ROOT,OUT,inspect,read,export,Path,np
import subprocess,sys,tempfile,shutil
N=420
def luma(path,index):
    args=['ffmpeg','-v','error','-threads','1','-ss',str(index/30),'-i',str(path),
          '-frames:v','1','-vf','extractplanes=y','-pix_fmt','gray','-f','rawvideo','-']
    data=subprocess.check_output(args,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    return np.frombuffer(data,np.uint8).reshape(-1,2368)

def verify(movie,rows,shots):
    frame=luma(movie,0)
    for i,(r,(p,d,m,cell,t)) in enumerate(zip(rows,shots)):
        original=luma(p/'Live.mp4',r['start_frame'])
        eye,x,y,w,h=cell
        x0=16+784*(i%3)
        y0=80+866*(i//3)+88+(768-h)//2
        diff=frame[y0:y0+h,x0:x0+w].astype(float)-original[y:y+h,x:x+w]
        r['first_frame_y_mae']=round(float(np.mean(abs(diff))),4)
        assert r['first_frame_y_mae']<2.5,r
        if i==0:
            assert np.abs(frame[1812:].astype(float)-original[1734:]).mean()<3.

def source(i):
    p=ROOT/f'R5_array{i}'/'00_B739_ring'
    assert read(p.parent/'state.json')['stage']=='complete'
    d=read(p/'trial.json')
    m=read(p/'film.json')
    a=read(p/'atlas.json')
    assert a['first_cells_byte_verified'] and m['camera_indices']==list(range(6)) and m['output_fps']==30
    assert d['progress']>=99.9 and abs(d['stats']['wall_speed']-1)<.02
    raw=np.genfromtxt(p/'timestamps.csv',delimiter=',',names=True)
    idx=np.searchsorted(raw['serial'],m['serials'])
    assert np.array_equal(raw['serial'][idx],m['serials'])
    times=raw['scene_s'][idx]
    assert len(times)>=N+12 and np.all(np.diff(times)>=0)
    return p,d,m,a['cells'][1],times

def assemble(test=False):
    order=[0,1,5,2,3,4]
    if test:
        available=[i for i in order if read(ROOT/f'R5_array{i}/state.json',{}).get('stage')=='complete']
        order=(available*6)[:6]
    shots=list(map(source,order))
    n=5 if test else N
    ref=shots[0][-1][12:12+N]
    labels=['Equidistant','Rectilinear','Equisolid','Stereographic']
    rows=[];graph=[];paths=[];timestamps=[]
    cam=shots[0][1]['lenses']['cam1']
    for i,(p,d,m,cell,t) in enumerate(shots):
        assert d['maps']==shots[0][1]['maps'] and 'Google' in d['maps']
        c=d['lenses']['cam1']
        for k in ('enu','right','ev','falloff_ev','sigma_center_px'):
            assert np.allclose(cam[k],c[k],atol=1.e-5,rtol=0)
        assert 318<np.degrees(np.arctan2(*c['forward'][:2]))%360<319
        start=min(range(len(t)-N+1),key=lambda a:np.mean(np.abs(t[a:a+N]-ref)))
        timestamps.append(t[start:start+N])
        eye,x,y,w,h=cell
        assert eye==1 and w==768 and h==c['height']
        assert not any(k%2 for k in (x,y,w,h))
        tilt=round(np.degrees(np.arcsin(c['forward'][2])),2)
        model=labels[c['projection']]
        fit=['circle','width','diagonal'][c['fit']]
        title=f"{model}   {c['fov']:g}°   /   {w} × {h}"
        fps=d['stats']['delivery_fps']
        detail=f"{tilt:g}° tilt   ·   {fit} fit   ·   {fps:.1f} updates/s"
        rows.append(dict(tag=p.parent.name,eye=eye,start_frame=start,frames=N,fov=c['fov'],model=model,
                    fit=fit,pitch_deg=tilt,width=w,height=h,delivery_fps=round(fps,3),
                    held=int(np.sum(np.diff(timestamps[-1])==0))))
        paths.append(p/'Live.mp4')
        graph.append(f'[{i}:v]trim=start_frame={start}:end_frame={start+n},settb=1/30,setpts=N'+
                     (',split=2[base][credits]' if i==0 else f'[part{i}]'))
        tag='[base]' if i==0 else f'[part{i}]'
        graph.append(tag+f'crop={w}:{h}:{x}:{y},pad=784:866:8:{88+(768-h)//2}:color=0x08121a,'+
                     text(title,12,12,29)+','+text(detail,12,51,23,'0xc2d3dd')+f'[p{i}]')
    ms=1000*np.ptp(timestamps,axis=0)
    assert max(ms)<200,max(ms)
    for row in rows:
        row.update(spread_p95_ms=round(float(np.percentile(ms,95)),3),spread_max_ms=round(float(max(ms)),3))
    print('six-run spread, ms',np.percentile(ms,[50,95,100]))
    W,H=shots[0][2]['size']
    assert W==2368 and H>1734
    graph.extend(['[credits]crop=2368:ih-1734:0:1734[footer]',
        '[p0][p1][p2]hstack=inputs=3[top]',
        '[p3][p4][p5]hstack=inputs=3[bottom]',
        '[top][bottom]vstack=inputs=2,pad=2368:1812:8:80:color=0x08121a,'+
        text('KDAB    /    MicaPlex      •      Boeing 737-900ER    /    318° bearing',20,23,32,'0x96eadb')+','+
        text('Native pixels    /    Separate simulations at 1×    /    Six cameras running in each pass',1224,26,25,'0xe4edf2')+'[body]',
        '[body][footer]vstack=inputs=2[v]'])
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        movie=Path(tmp)/'LensGrid.mp4'
        args=['ffmpeg','-nostdin','-loglevel','error','-filter_complex_threads','1']
        for p in paths:args+=['-threads','1','-i',str(p)]
        args+=['-filter_complex',';'.join(graph),'-map','[v]','-an','-fps_mode','cfr','-r','30',
            '-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
            '-c:v','libx264','-crf','14','-threads','2','-preset','veryfast','-movflags','+faststart',str(movie)]
        subprocess.run(args,check=True,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        inspect(movie,n,[2368,H+78])
        verify(movie,rows,shots)
        if test:shutil.copyfile(movie,ROOT/'LensProof.mp4')
        else:
            movie.replace(OUT/'LensGrid.mp4')
            export('lens_grid.csv',rows)
if __name__=='__main__':assemble('--test' in sys.argv)
