"""Verify local gallery navigation and encoded review streams without a browser."""
from night_report import ROOT,OUT,read,write,export
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote
from fractions import Fraction
import subprocess,json,sys,time

class Links(HTMLParser):
    def __init__(self,p):
        super().__init__()
        self.ids=set()
        self.refs=set()
        self.videos=[]
        self.feed(p.read_text('utf8'))
        self.close()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:
            assert a['id'] not in self.ids
            self.ids.add(a['id'])
        if tag=='video' and a.get('src'):self.videos.append(a['src'])
        for field in ('href','src','poster'):
            if a.get(field):self.refs.add(a[field])

def links():
    pages={p.name:Links(p) for p in OUT.glob('*.html')}
    refs=set()
    missing=[]
    for name,page in pages.items():
        for r in page.refs:
            link=urlsplit(r)
            if link.scheme or link.netloc:continue
            local=unquote(link.path) or name
            dst=OUT/local
            if not dst.is_file() or not dst.stat().st_size:
                missing.append((name,r))
            elif link.fragment and local in pages and link.fragment not in pages[local].ids:
                missing.append((name,r))
            else:refs.add(local)
    print('Local review',len(pages),'pages',len(refs),'unique links',len(pages['index.html'].videos),'players')
    print('Unlinked videos',[p.name for p in OUT.glob('*.mp4') if p.name not in refs])
    assert not missing,missing[:10]
    return refs

def decode(path):
    args=['ffprobe','-v','error','-threads','1','-select_streams','v:0','-count_frames','-show_entries',
          'stream=codec_name,pix_fmt,width,height,nb_read_frames,avg_frame_rate,duration:chapter=start_time,end_time',
          '-of','json',str(path)]
    probe=subprocess.run(args,check=True,capture_output=True,timeout=80,
        creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    assert not probe.stderr,(path.name,probe.stderr[:140])
    record=json.loads(probe.stdout)
    s=record['streams'][0]
    chapters=record.get('chapters',[])
    frames=int(s['nb_read_frames'])
    fps=float(Fraction(s['avg_frame_rate']))
    assert s['codec_name']=='h264' and s['pix_fmt']=='yuv420p' and frames>0
    seconds=float(s['duration'])
    assert abs(seconds-frames/fps)<.1
    if chapters:
        assert abs(float(chapters[0]['start_time']))<.05 and abs(float(chapters[-1]['end_time'])-seconds)<.05
        for a,b in zip(chapters,chapters[1:]):assert abs(float(a['end_time'])-float(b['start_time']))<.05
    return dict(video=path.name,width=s['width'],height=s['height'],fps=round(fps,4),seconds=round(seconds,4),
        decoded_frames=frames,chapters=len(chapters),bytes=path.stat().st_size)

def between_captures():
    status=json.loads((ROOT/'series.jsonl').read_text().splitlines()[-1])
    task=status.get('task','')
    if status['phase']!='start' or task.startswith('report_'):return True
    path=ROOT/(task+'.jsonl')
    if not path.exists():return False
    try:
        newest=json.loads(path.read_text().splitlines()[-1])
        if newest['event']!='start':return True
        return read(ROOT/newest['tag']/'state.json',{}).get('stage') in ('starting','complete','measured')
    except (ValueError,IndexError,PermissionError):return False

def inspect_reels(refs):
    deadline=time.monotonic()+int(sys.argv[sys.argv.index('--budget')+1]) if '--budget' in sys.argv else None
    cache=read(OUT/'verified_reels.json',{})
    rows=[]
    for p in sorted(OUT.glob('*.mp4')):
        if p.name not in refs:continue
        stamp=[p.stat().st_size,p.stat().st_mtime_ns]
        if cache.get(p.name,{}).get('stamp')!=stamp:
            if deadline:
                while time.monotonic()<deadline and not between_captures():time.sleep(2)
                if time.monotonic()>=deadline:
                    print('Saved progress',len(rows),'reels')
                    return
            info=decode(p)
            assert stamp==[p.stat().st_size,p.stat().st_mtime_ns]
            cache[p.name]=dict(stamp=stamp,info=info)
            write(OUT/'verified_reels.json',json.dumps(cache,indent=1))
            print(p.name,info['decoded_frames'],flush=True)
        rows.append(cache[p.name]['info'])
    if rows:export('reel_inventory.csv',rows)
    print(len(rows),'reels',sum(r['decoded_frames'] for r in rows),'verified frames')
    array=[]
    for p in sorted(ROOT.glob('R5_array*/00_B739_ring/Live.mp4')):
        key='../'+p.relative_to(ROOT).as_posix()
        if key not in refs:continue
        stamp=[p.stat().st_size,p.stat().st_mtime_ns]
        if cache.get(key,{}).get('stamp')!=stamp:
            if deadline:
                while time.monotonic()<deadline and not between_captures():time.sleep(2)
                if time.monotonic()>=deadline:return
            info=decode(p)
            info['video']=key
            assert stamp==[p.stat().st_size,p.stat().st_mtime_ns]
            cache[key]=dict(stamp=stamp,info=info)
            write(OUT/'verified_reels.json',json.dumps(cache,indent=1))
        info=cache[key]['info']
        film=read(p.parent/'film.json')
        assert film['size']==[info['width'],info['height']] and info['decoded_frames']==film['frames']
        array.append(info)
    if array:
        export('array_inventory.csv',array)
        print(len(array),'full arrays',sum(r['decoded_frames'] for r in array),'verified frames')
if __name__=='__main__':
    refs=links()
    if '--decode' in sys.argv:inspect_reels(refs)
