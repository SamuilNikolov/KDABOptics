"""Render the signed distance comparison from the public first-decision counts."""
import csv
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/transfer'


def plot(source,out):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    with source.open(encoding='utf8') as f:
        rows = {(r['profile'],int(r['size'])):r for r in csv.DictReader(f)
                if r['method']=='continuous_image'}
    fig = Figure(figsize=(12,5.4),dpi=140,facecolor='white')
    FigureCanvasAgg(fig)
    axes = fig.subplots(1,3)
    ink = '#182c43'
    fig.subplots_adjust(left=.065,right=.978,top=.71,bottom=.235,wspace=.22)
    fig.text(.06,.904,'When a clock change hides a displacement',color=ink,weight='bold',size=20)
    fig.text(.06,.841,'Share of synthetic shifts estimated within 5 m   /   First camera-supported response at 1 Hz',
             color='#455969',size=12)
    sizes = (18,25,42,50)
    for j,(p,title) in enumerate([('ordinary','Age reported'),('hidden','Hidden age increases'),
                                  ('recovery','Hidden age decreases')]):
        ax = axes[j]
        ax.set_title(title,color=ink,weight='bold',loc='left',pad=15,size=13)
        for field,offset,c,label in [('ahead5',-.194,'#006e77','Ahead of true position'),
                                     ('behind5',.194,'#bc562d','Behind true position')]:
            y = [100.*int(rows[p,d][field])/int(rows[p,d]['controls']) for d in sizes]
            bars = ax.bar(np.arange(4)+offset,y,.36,color=c,label=label,zorder=2)
            ax.bar_label(bars,labels=[f'{v:.1f}' if v else '0' for v in y],padding=3,
                         color=c,fontsize=8.5)
        ax.set_xticks(range(4),[str(s)+' m' for s in sizes])
        ax.set_yticks(range(0,51,10),[str(y)+'%' if j==0 else '' for y in range(0,51,10)])
        ax.set_ylim(0,52)
        ax.tick_params(axis='both',colors=ink,length=0,pad=6,labelsize=10)
        ax.spines[:].set_visible(False)
        ax.grid(axis='y',color='#dfe6e9',linewidth=.8,zorder=0)
    axes[0].legend(loc='upper left',bbox_to_anchor=(-.04,-.15),ncol=2,frameon=False,labelcolor=ink)
    fig.text(.065,.045,'A320neo and DA62 held out. Each direction has 240 trials at 18 and 42 m, and 480 at 25 and 50 m.',
             color='#455969',size=10)
    fig.savefig(out)


if __name__=='__main__':
    plot(ROOT/'replication.csv',ROOT/'direction.png')
