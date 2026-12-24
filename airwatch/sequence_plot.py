"""Show the accuracy and control cost of accepting an independent clock."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/sequence'


def plot():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    with (ROOT/'repeat.csv').open(encoding='utf8') as f:
        table = {(r['profile'],r['method']):r for r in csv.DictReader(f)}
    fig = Figure(figsize=(12,6.8),dpi=140)
    FigureCanvasAgg(fig)
    ink = '#142e47'
    fig.text(.05,.917,'Which timestamp should the camera check trust?',size=19,color=ink,weight='bold')
    fig.text(.05,.855,'Synthetic A320neo and DA62  /  1 Hz position updates  /  25 m ahead and behind',
             size=12,color='#445e74')
    keys = ('step','recovery','noisy','shared','reference_jump')
    labels = ('Extra hidden delay','Delay clears','Noisy reference','Same stale source','Reference jumps')
    colors = ['#666d82','#00877b','#c6581c']
    methods = ('declared_joint','eager_joint','history_and_joint')
    names = ('Physical, declared time','Physical, filtered time','Two screens')
    for i,(metric,title) in enumerate([('corrected','Within 5 m out of 720 shifts'),('false','False responses out of 360 controls')]):
        ax = fig.add_axes([.218+.389*i,.186,.347,.544])
        ax.set_title(title,loc='left',size=12,color=ink,pad=15,weight='bold')
        for j,m in enumerate(methods):
            vals = [int(table[p,m][metric]) for p in keys]
            bars = ax.barh([4-k+(1-j)*.23 for k in range(len(keys))],vals,.195,
                           color=colors[j],label=names[j],zorder=2)
            ax.bar_label(bars,padding=3,fontsize=9,color=colors[j])
        ax.set_yticks(range(4,-1,-1),labels if not i else ['']*5)
        ax.set_ylim(-.5,4.5)
        ax.set_xlim(0,257 if not i else 113)
        ax.set_xticks([0,50,100,150,200] if not i else [0,25,50,75,100])
        ax.spines[:].set_visible(False)
        ax.grid(axis='x',color='#dee7ee')
        ax.tick_params(axis='both',colors=ink,pad=7,length=0)
        if not i:
            fig.legend(*ax.get_legend_handles_labels(),loc='lower left',bbox_to_anchor=(.205,.035),
                       ncol=3,frameon=False,labelcolor=ink,fontsize=10)
    fig.savefig(ROOT/'clocks.png')


if __name__=='__main__':
    plot()
