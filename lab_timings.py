"""Summarize live clock delivery separately from the fixed-step benchmark."""
from ring_profile import out,read_json,save_json
from fisheye_gallery import Plate,pale,teal,gold,ink
import re,sys
modes=['normal','paced','normalLayer','pacedLayer','lowLayer','lowPaced','paced24','lowPaced24','compact24']
def inspect(name):
    job=read_json(out/(name+'_lab.json'))
    args=job['settings'];stats=job['summary']
    log=(out/(name+'_lab.log')).read_text(errors='replace')
    draws,idle=map(int,re.search(r'Optics imaging ticks=(\d+) idle=(\d+)',log).groups())
    sent,drops,pending,requested=map(int,re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',log).groups())
    assert args['start']==449 and args['fisheye_fov']==[135]*6 and args['fisheye_pitch']==25
    assert args['grid']==2 and args['paired_motion'] and args['seconds']==18 and args['edge']==1024
    assert all(q['fov']==135 for q in job['calibration']['cameras'].values())
    assert job['status']=='ended' and not job['error'] and not job['calibration']['rejected']
    assert args['paced'] or not idle
    if args['low_latency']:assert 'r.OneFrameThreadLag = "0"' in log
    assert sent+pending+drops==requested
    return dict(name=name,layered=args['layered'],paced=args['paced'],low_latency=args['low_latency'],cube=args['cube'],
        target=args['hz'],hz=stats['observed_hz'],intervals=stats['capture_interval_ms'],peak_age=stats['latency_ms'][1],
        median_age=stats['latency_ms'][0],publication=stats['publish_ms'][0],inference=stats['analysis_ms'][0],
        gpu_lost=drops,reader_lost=stats['serial_gaps'],observer_missing=sent-job['observed_frames'],
        imaging_ticks=draws,avoided=idle,events=len(job['events']),monitored=stats['monitoring'],
        airbus=stats['measured_by_id'].get('A320neo',0),all_measures=stats['measured_by_id'])
def run():
    rows=[inspect(k) for k in modes if (out/(k+'_lab.json')).exists()]
    board=Plate(1670,380+81*len(rows))
    board.head('Live six-camera playback','Each 18-second run starts on the same A320neo taxi pass. 135° ring, +25° elevation, 1024 px per eye, 2 × 2 sensor samples.')
    left=[31,236,382,524,695,877,1076,1295,1464]
    for x,key,desc in zip(left,['Scenery','Paced','Low lag','Observed Hz','Interval','Age','Draws saved','Gaps','A320neo'],
        ['cube size','on demand','thread sync','actual / goal','p05–p95 ms','p50 / p95 ms','ticks','GPU / reader','used / scored']):
        board.word(x,138,key,19,ink,True)
        board.word(x,168,desc,16,pale)
    for i,r in enumerate(rows):
        y=219+81*i
        if i%2==0:board.d.rectangle((17,y-19,1650,y+46),'#1a3044')
        text=[('Cached' if r['layered'] else 'Full')+f"   {r['cube']}",'Yes' if r['paced'] else '–',
           'Yes' if r['low_latency'] else '–',f"{r['hz']:.1f} / {r['target']}",
           f"{r['intervals'][0]:.0f} – {r['intervals'][2]:.0f}",f"{r['median_age']:.0f} / {r['peak_age']:.0f}",
           r['avoided'],f"{r['gpu_lost']} / {r['reader_lost']}",f"{r['airbus']} / {r['monitored']}"]
        for k,(x,value) in enumerate(zip(left,text)):
            board.word(x,y,value,20,teal if k==5 else gold if k==7 and value!='0 / 0' else ink,k in (3,5))
        print(r['name'],text[3:],r['observer_missing'],r['events'])
    for i,t in enumerate([
        'Interval measures time between observed captures. Age runs from the start of the game tick to the end of image analysis. Low lag sets r.OneFrameThreadLag to 0.',
        'Pacing skips optical draws between requested samples. Cached scenery omits moving shadows on the ground. Draw counts include startup. Gaps count missing frames.',
        'Used counts live two-view angles during monitoring. No post-hoc hull check here. These runs cover different image times, so use the matched studies for accuracy.']):
        board.word(32,219+81*len(rows)+36*i,t,17)
    board.im.save(out/('Live.png' if len(rows)==len(modes) else 'Interim.png'))
    save_json(out/'live.json',rows)
if __name__=='__main__':run()
