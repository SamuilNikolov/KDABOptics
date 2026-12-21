"""Decode and compare every cut against the original lens field captures."""
from lens_film import np,cv2,read_json,out,shots,fields,Plate,Image,save_json,os,subprocess
import json

def check():
    run=read_json(out/'run.json')
    plan=read_json(out/'Storyboard.json')
    n=plan['count']
    fps=plan['fps']
    frames=run['frames']
    assert plan['fields']==fields and len(frames)==n*len(shots)
    assert len(set(q['display_crc'] for q in frames))==len(frames)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-of','json','-select_streams','v:0',
        '-show_entries','stream=codec_name,width,height,nb_frames,duration,r_frame_rate',str(out/'FOV.mp4')]))['streams'][0]
    assert (info['codec_name'],info['width'],info['height'])==('h264',1920,1080)
    assert int(info['nb_frames'])==len(frames) and abs(float(info['duration'])-len(frames)/fps)<.001
    diagnostics=[]
    panel=Plate(1600,150+455*3)
    panel.head('Field angles in motion','Decoded 1080p video at the reference instant of each shot. The comparison uses projected bounds for the crop positions.')
    path=os.getcwd()
    os.chdir(out)
    cap=cv2.VideoCapture('FOV.mp4')
    try:
        assert cap.isOpened()
        for j,(idx,eye) in enumerate(shots):
            block=frames[j*n:(j+1)*n]
            expected=plan['shots'][j]
            assert expected['index']==idx and expected['eye']==eye
            for key in ('frame','serial'):assert np.all(np.diff([r[key] for r in block])==1)
            assert max(abs(np.diff([r['t'] for r in block])-1/fps))<1e-6
            assert [r['index'] for r in block]==list(range(n))
            assert all(r['shot']==j for r in block)
            r=block[19]
            same=sum(a==b for a,b in zip(r['crc'],expected['crc'],strict=True))
            prev=None
            for k in range(n):
                ok,a=cap.read()
                assert ok and a.shape==(1080,1920,3)
                if prev is not None:assert not np.array_equal(prev,a)
                prev=a
                if k==19:
                    old=np.asarray(Image.open(out/f'Still_{idx:02d}.png').convert('RGB'))[:,:,::-1]
                    error=cv2.absdiff(a,old)
                    assert error.mean()<5 and np.percentile(error,95)<14
                    panel.photo(Image.fromarray(a[:,:,::-1]),24+j%2*790,132+j//2*455,762,429)
                    diagnostics.append(dict(index=idx,exact_eyes=same,rgb_deltas=r.get('differences',[0.]*6),
                        codec_mae=float(error.mean()),codec_p95=float(np.percentile(error,95))))
            assert diagnostics[-1]['index']==idx
        assert not cap.read()[0]
    finally:
        cap.release()
        os.chdir(path)
    panel.im.save(out/'Decoded.png')
    save_json(out/'Review.json',dict(video=info,shots=diagnostics))
    print(info,'identical reference views',sum(q['exact_eyes'] for q in diagnostics),'of',len(shots)*6)
if __name__=='__main__':check()
