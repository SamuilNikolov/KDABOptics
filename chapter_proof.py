"""Verify every decoded sample in the two showcase reels against its original file."""
from night_report import OUT,ROOT,read,export
import subprocess,csv,hashlib,sys
from itertools import zip_longest

def checks(path):
    raw=subprocess.check_output(['ffmpeg','-loglevel','error','-nostdin','-threads','2','-i',str(path),
        '-map','0:v:0','-fps_mode','passthrough','-pix_fmt','yuv420p','-threads','1',
        '-f','framehash','-hash','sha256','-'],creationflags=subprocess.CREATE_NO_WINDOW)
    out=[]
    for s in raw.decode().splitlines():
        if s.startswith('#') or not s.strip():continue
        parts=[x.strip() for x in s.split(',')]
        assert len(parts)==6 and len(parts[-1])==64
        assert int(parts[2])==len(out) and int(parts[3])==1
        out.append(parts[-1])
    assert out
    return out

def validate(key):
    with (OUT/f'{key}_chapters.csv').open(encoding='utf-8-sig') as f:chapters=list(csv.DictReader(f))
    hashes=checks(OUT/(key+'.mp4'))
    pos=0
    for ch in chapters:
        source=ROOT/ch['source']
        local=checks(source)
        m=read(source.parent/'film.json')
        n=int(ch['frames'])
        assert n==len(local)==m['frames']
        assert pos==round(float(ch['start_s'])*30)
        assert local==hashes[pos:pos+n],ch['source']
        print(key,ch['source'],n,'frames identical',flush=True)
        yield dict(reel=key,source=ch['source'],start_frame=pos,count=n,
            distinct_exposures=len(set(m['serials'])),held=int(ch['held']),identical=True,
            sequence_digest=hashlib.sha256(''.join(local).encode('ascii')).hexdigest())
        pos+=n
    assert pos==len(hashes)
if __name__=='__main__':
    rows=[]
    for key in ('Rooftop','FineGate','SquareArray','Conditions'):
        rows.extend(validate(key))
        export('chapter_proof.csv',rows)
    print('Total',sum(r['count'] for r in rows),'frames across',len(rows),'takes')
