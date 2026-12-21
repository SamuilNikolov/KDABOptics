"""Plot measured live sensor throughput and a single, fully rendered optical trial."""
from sitegeo import ROOT,read_json,save_json,np
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
from matplotlib.patches import Rectangle
folder=ROOT/'Results/Streams'
def read(name):return read_json(folder/(name+'.json'))

def main():
    keys=['full_768_20','full_1024_12','layered_768_30','layered_1024_24']
    runs=[read('stream_'+item) for item in keys]
    main=read('vision_full_1024_12')
    rows=read('vision_full_1024_12.history')
    fast=read('vision_layered_1024_24')
    onset=10.4
    for q in runs:
        assert q['oracle']['max']<=1 and q['backpressure_skips']>0
        assert q['producer']['pending_at_close']<=3
    for key,test in [('full',main),('layered',fast)]:
        assert test['cut_reset'] and test['nominal']['active']==0
        assert test['first_event_available_s']>=test['first_event_after_onset_s']>=0
        assert test['missing']['missing_reports']>0 and not test['missing']['active']
        assert any(e['kind']=='visual_without_report' and e['id']=='A320neo' for e in test['events'])
    combined=[dict(mode='layered' if q['layered'] else 'full',edge=q['edge'],requested_hz=q['hz'],
        game_fps=q['game_fps'],actual_hz=q['sensor_fps'],inference_p50_ms=q['timing']['inference_ms']['p50'],
        total_p95_ms=q['timing']['total_ms']['p95'],scored_skips=q['scored_skips'],producer=q['producer']) for q in runs]
    save_json(folder/'throughput.json',combined)
    base='#0a1826';ink='#f0f5f8';muted='#aec3d4';grid='#304557'
    teal='#63e2cb';orange='#ffb874';blue='#84bcff'
    fig=plt.figure(figsize=(15,9.6),dpi=120,facecolor=base)
    def text(x,y,s,size=11,color=ink,bold=False,**kw):
        fig.text(x,y,s,color=color,fontsize=size,fontweight='bold' if bold else 'normal',**kw)
    text(.05,.949,'KDAB    /    MICAPLEX                                    LIVE OPTICAL TEST    •    SIX VIRTUAL CAMERAS',10,teal,True)
    text(.048,.888,'An A320neo pass under three reporting conditions',25,ink,True)
    text(.05,.848,'Same synthetic circuit, separate real-time runs. The comparison uses the full scene at 1024 px per lens and 12 Hz.',12,muted)
    ax=fig.add_axes([.048,.402,.285,.42])
    ax.set_facecolor(base)
    # Use raw incoming pixels, with only the out-of-lens corners transparent on the chart.
    img=np.asarray(Image.open(folder/'vision_full_1024_12.png').convert('RGB'))
    y,x=np.indices(img.shape[:2])+.5
    edge=img.shape[0]
    alpha=255*((x-edge/2)**2+(y-edge/2)**2<(edge/2)**2)
    ax.imshow(np.dstack([img,alpha]).astype('uint8'))
    ax.set_axis_off()
    text(.058,.38,f"CAM 0     /     HTTP frame {main['png_frame']}     /     report withheld",10,muted)
    chart=fig.add_axes([.399,.491,.544,.287],facecolor=base)
    for key,name,color in [('nominal','Nominal report',teal),('discrepancy','40 m east offset',orange)]:
        points=[(q['t']-onset,q['tracks']['A320neo']['angle_deg']) for q in rows[key] if q['phase']=='monitoring']
        t,angle=np.asarray(points,dtype=float).T
        chart.plot(t,angle,'o-',color=color,lw=1.7,ms=3.2,label=name)
    chart.set(xlim=(-.9,2),ylim=(0,8))
    chart.grid(axis='y',color=grid,lw=.65)
    chart.tick_params(colors=muted,labelsize=10,length=0,pad=8)
    chart.xaxis.set_major_locator(MultipleLocator(.5))
    for side in chart.spines.values():side.set_visible(False)
    chart.axhline(1.5,color=muted,ls='--',lw=1)
    chart.axvline(0,color=blue,ls=':',lw=1.2)
    chart.text(1.99,1.76,'1.5° gate',color=muted,ha='right',fontsize=10)
    chart.set_xlabel('Scene seconds relative to report change',color=muted,labelpad=9)
    chart.set_title('Median angular disagreement across locked lenses (°)',loc='left',fontweight='bold',color=ink,pad=13,fontsize=12)
    chart.legend(loc='center right',frameon=False,labelcolor=ink,fontsize=10)
    chart.text(.04,4.3,'Offset begins',color=blue,fontsize=10)
    text(.399,.38,f"First persistent alert at +{main['first_event_after_onset_s']:.3f} s of scene time, available at +{main['first_event_available_s']:.3f} s including processing.",11,orange)
    text(.05,.315,'MEASURED SENSOR THROUGHPUT',10,teal,True)
    text(.63,.315,'FULL SCENE    /    A320NEO',10,teal,True)
    for x,word in zip([.05,.15,.235,.345,.463],['Renderer','Lens px','Target Hz','Delivered Hz','p95 latency']):
        text(x,.271,word,10,muted,True)
    for i,row in enumerate(combined):
        y=.235-i*.037
        vals=[row['mode'].capitalize(),str(row['edge']),str(row['requested_hz']),f"{row['actual_hz']:.2f}",f"{row['total_p95_ms']:.0f} ms"]
        for x,label in zip([.05,.15,.235,.345,.463],vals):text(x,y,label,11)
    for i,(label,val) in enumerate([('Nominal',str(main['nominal']['active'])+' active alert frames'),
        ('Offset',f"{main['discrepancy']['active']} active alert frames"),
        ('Report withheld',str(main['missing']['missing_reports'])+' missing report frames')]):
        text(.63,.256-.057*i,label,11,muted)
        text(.771,.256-.057*i,val,11)
    text(.05,.074,'Throughput includes GPU readback and image tracking before report comparison. Layered preview omits moving shadows on scenery.',10,muted)
    text(.05,.044,'The alert needs three consecutive measurements. Missing reports produce a separate event. One controlled pass does not establish field performance.',10,muted)
    fig.savefig(ROOT/'Results/LiveReport.png',facecolor=base)
    plt.close(fig)
if __name__=='__main__':main()
