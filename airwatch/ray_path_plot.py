"""Compare accurate estimates with the subset that passes both image tests."""
import csv

from .ray_path_model import DEFAULT


def plot():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import Patch

    with DEFAULT.with_name('replication.csv').open(encoding='utf8') as f:
        data = {(r['case'],r['method']):r for r in csv.DictReader(f)
                if r['size']=='25' and r['aircraft']=='all' and r['split']=='all'}
    fig = Figure(figsize=(11,6.5),dpi=140)
    FigureCanvasAgg(fig)
    blue,light,teal = '#183550','#adcadc','#007e72'
    fig.text(.05,.91,'When the image changes, does the answer change?',color=blue,size=18,weight='bold')
    fig.text(.05,.844,'Synthetic A320neo and DA62  /  1 Hz  /  720 shifts per condition  /  ±25 m',color=blue,size=11)
    methods = ['level','difference','path_level','logistic','paired']
    names = ['Original','Hard cutoff','Integrated path','Logistic','Paired ranking']
    for j,(case,title) in enumerate([('step','Delay begins'),('recovery','Delay clears'),('shared','Same stale source')]):
        ax = fig.add_axes([.21+.255*j,.279,.225,.435])
        rows = [data[case,k] for k in methods]
        ax.set_title(title,color=blue,fontsize=12,pad=12,loc='left',weight='bold')
        for metric,color in [('within5',light),('selective5',teal)]:
            layer = ax.barh(range(5),[int(r[metric]) for r in rows],height=.59,color=color,zorder=2)
            if metric=='within5':
                bars = layer
        ax.bar_label(bars,[r['selective5']+' / '+r['within5'] for r in rows],
                     padding=3,fontsize=9,color=blue)
        ax.set_ylim(4.55,-.55)
        ax.set_xlim(0,330)
        ax.set_yticks(range(5),names if not j else ['']*5)
        ax.set_xticks([0,100,200])
        ax.spines[:].set_visible(False)
        ax.grid(axis='x',color='#dce6ed',zorder=0)
        ax.tick_params(length=0,pad=8,colors=blue)
    fig.legend(handles=[Patch(color=teal,label='Accurate and silent on both altered images'),
                        Patch(color=light,label='Other accurate estimates')],
               loc='lower left',bbox_to_anchor=(.039,.106),ncol=2,fontsize=10,frameon=False,labelcolor=blue)
    fig.text(.05,.062,'Labels show the selective subset / all estimates within 5 m. Misses stay in the denominator.',
             size=10,color=blue)
    fig.savefig(DEFAULT.with_name('selectivity.png'))


if __name__=='__main__':
    plot()
