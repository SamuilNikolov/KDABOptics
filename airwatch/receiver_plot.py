"""Rebuild the local receipt timing comparison from public aggregate data."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/receiver'


def plot():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import Rectangle

    with (ROOT/'ingress36.csv').open(encoding='utf8') as f:
        table = {(r['case'],r['policy']):r for r in csv.DictReader(f)
                 if r['offset']=='all' and r['rule']=='camera'}
    fig = Figure(figsize=(12,7.1),dpi=132)
    FigureCanvasAgg(fig)
    ink = '#163048'
    fig.text(.04,.918,'Where the delay happens matters',size=21,color=ink,weight='bold')
    fig.text(.04,.855,'1 Hz synthetic replay    /    A320neo and DA62    /    Camera corroboration required',
             size=12,color='#4d6176')
    cols = [('declared','API time'),('embedded','Tag time'),('arrival','App arrival'),
            ('ingress','Ingress'),('consensus','Consensus'),('strict','Strict')]
    rows = [('stable','Stable timing'),('step','Hidden delay begins'),('recovery','Delay clears'),
            ('queue','Stall after ingress'),('prequeue','Stall before ingress'),
            ('backward','Tag time steps back'),('ingress_jump','Ingress steps back'),
            ('double_fault','App and tag both fail'),('shared','Shared stale source')]
    ax = fig.add_axes([.04,.142,.93,.657])
    ax.set_xlim(-1.55,len(cols))
    ax.set_ylim(-.82,len(rows))
    ax.invert_yaxis()
    ax.axis('off')
    green,red = '#04796d','#bc4724'
    for i,(k,label) in enumerate(cols):
        ax.text(i+.5,-.37,label,ha='center',va='center',weight='bold',color=ink,fontsize=11)
    for j,(case,title) in enumerate(rows):
        if j%2==0:
            ax.add_patch(Rectangle((-1.55,j),7.55,1,facecolor='#f0f5f8',linewidth=0))
        ax.text(-1.51,j+.5,title,va='center',color=ink,fontsize=11)
        for i,(k,_) in enumerate(cols):
            r = table[case,k]
            for dx,metric,den,color in [(.30,'within5','n',green),(.70,'false','controls',red)]:
                amount = int(r[metric])
                ax.text(i+dx,j+.44,str(amount),va='center',ha='center',fontsize=11,
                        color=color,weight='bold' if amount else 'normal')
                width = .35*amount/(.36*int(r[den]))
                ax.add_patch(Rectangle((i+dx-.175,j+.76),width,.065,facecolor=color,linewidth=0))
    fig.text(.04,.077,'Within 5 m out of 720 shifts',weight='bold',size=11,color=green)
    fig.text(.399,.077,'False responses out of 360 controls',weight='bold',size=11,color=red)
    fig.text(.04,.028,'Bars use equal rate scales. Missing answers earn no credit. Each row reuses the same ten camera recordings.',
             size=10,color='#4d6176')
    fig.savefig(ROOT/'receiver.png')


if __name__=='__main__':
    plot()
