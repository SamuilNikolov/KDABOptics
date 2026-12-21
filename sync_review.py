"""Build a verification sheet from actual captures, applied clocks and measurements."""
from sitegeo import np,ROOT,read_json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def build():
    sync=read_json('Results/Sync/run.json')
    a=sync['summary']
    trial=read_json('Results/PoseClock/run.json')
    summary=trial['summary']
    dark='#0d1a26'
    mint='#73e1cc'
    amber='#ffb768'
    quiet='#bacfdf'
    plt.rcParams.update({'figure.facecolor':dark,'axes.facecolor':dark,'text.color':'white',
                          'axes.labelcolor':quiet,'xtick.color':quiet,'ytick.color':quiet,'font.size':11})
    fig=plt.figure(figsize=(15,8.8),dpi=120)
    fig.text(.04,.928,'KDAB   /   Synchronized scene input',size=22,weight='bold')
    fig.text(.04,.881,'Five airframes, one rooftop rig and six cameras. Synthetic movement trial over local HTTP and UDP.',size=13,color=quiet)
    for x,val,cap in [(.04,f"{a['observed']} / {a['sender']['sent']}",'Accepted groups at 60 Hz'),
                      (.28,f"{a['observed_age_ms']['p50']:.1f} ms",'Median pose age at query'),
                      (.53,f"{a['camera_hz']:.2f} Hz",'Six-camera capture rate'),
                      (.77,str(a['skips']),'Skipped frames during test')]:
        fig.text(x,.803,val,weight='bold',size=21,color=mint)
        fig.text(x,.768,cap,color=quiet)
    for i,key in enumerate(['Start','North']):
        ax=fig.add_axes([.035+.244*i,.44,.237,.27])
        ax.imshow(plt.imread(ROOT/f'Results/Sync/{key}.png'))
        ax.axis('off')
        ax.set_title(['First readback','Heading crosses north'][i],size=12,loc='left')
    fig.text(.04,.397,'Raw 1024 px fisheyes shown at reduced scale',color=quiet)
    def style(ax):
        ax.grid(axis='y',alpha=.16)
        for spine in ax.spines.values():spine.set_visible(False)
        ax.tick_params(length=0,pad=6)
    ax=fig.add_axes([.583,.48,.376,.213])
    rows=[r for r in sync['rows'] if .5<r['elapsed']<10]
    ax.plot([r['elapsed'] for r in rows],[1000*(r['elapsed']-r['t']) for r in rows],color=mint,lw=1.6)
    ax.axhline(120,color=quiet,ls='--')
    ax.set_title('Applied pose age (ms)',size=12,loc='left',pad=13)
    ax.set_xlabel('Elapsed time (s)')
    style(ax)
    fig.text(.04,.324,'A320neo   /   Independent report comparison',weight='bold',size=15)
    ax=fig.add_axes([.073,.105,.56,.158])
    for label,base,color in [('nominal',100,mint),('offset',200,amber)]:
        rows=read_json('Results/PoseClock/'+label+'.json')
        pts=[(r['t']-base,r['tracks']['A320neo']['angle_deg']) for r in rows
             if r['phase']=='monitoring' and r['tracks']['A320neo']['state']=='measured']
        ax.plot(*zip(*pts),'.-',lw=1.8,color=color)
    ax.axvline(2.15,color=quiet,ls='--')
    ax.set_ylabel('Error (°)')
    ax.set_xlabel('Sender time from start of pass (s)')
    style(ax)
    for i,label in enumerate(['nominal','offset']):
        r=summary[label]
        fig.text(.68,.238-.045*i,f"{['Nominal','40 m offset'][i]}     {r['active']} / {r['monitored']} frames flagged",color=[mint,amber][i],weight='bold')
    fig.text(.68,.075,'Two short synthetic passes, 30 Hz control.\nDashed line marks the report change.\nThese counts do not estimate field accuracy.',color=quiet,linespacing=1.5)
    fig.savefig(ROOT/'Results/Sync/Review.png')
    plt.close(fig)
if __name__=='__main__':build()
