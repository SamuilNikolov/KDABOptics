"""Make a local results chart from the two archived aggregate tables."""
import argparse
from pathlib import Path
from .check_pair_motion import load,summary
from .check_strip_motion import ROOT,verify,summarize


def render(output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    pair=load('evaluation')
    _,_,strip=verify(ROOT,'evaluation')
    values=[('Centered flight','center'),('5 m drift in 14 s','slow'),
            ('5 m drift in 3 s','drift'),('Hidden report age','age')]
    data = [(name,summarize(strip,case,'clock'),summary(pair,case))
            for name,case in values]
    white,gray,dark,grid='#eff6fa','#aec2cf','#0b171f','#29404c'
    colors=['#92bdf6','#57d9b6']
    fig,axes=plt.subplots(1,2,figsize=(14,7.5),dpi=135,facecolor=dark)
    fig.subplots_adjust(left=.182,right=.945,top=.716,bottom=.217,wspace=.22)
    def text(x,y,message,sz=12,col=white,bold=False):
        fig.text(x,y,message,size=sz,color=col,weight='bold' if bold else 'normal')
    text(.044,.927,'KDAB  /  CAMERA GEOMETRY                                           SIMULATION     •     10 REPLAY VIEWS',11,colors[1],True)
    text(.043,.845,'A second viewpoint helps with sideways motion',25,white,True)
    for ax,field,title in zip(axes,['accurate_per_trial','false_per_trial'],
                              ['±40 m shifts recovered','Unshifted reports flagged']):
        ax.set_facecolor(dark)
        ax.set_xlim(0,107)
        ax.set_ylim(-.5,len(data)-.5)
        ax.set_xticks([0,25,50,75,100],['0','25','50','75','100%'])
        ax.set_yticks(range(len(data)),[r[0] for r in data] if ax==axes[0] else [])
        ax.tick_params(colors=gray,axis='both',length=0,pad=11,labelsize=11)
        ax.spines[:].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis='x',color=grid)
        ax.invert_yaxis()
        ax.set_title(title,loc='left',fontsize=16,fontweight='bold',color=white,pad=16)
        for j,(_,s,p) in enumerate(data):
            for k,x in enumerate([s[field],p['accurate_shifts' if field=='accurate_per_trial'
                                          else 'false_controls']]):
                y=j+(k-.5)*.31
                ax.barh(y,100*x,height=.215,color=colors[k])
                ax.text(100*x+1.8,y,f'{100*x:.1f}%',color=white,fontsize=11,va='center')
    fig.legend(handles=[Patch(color=colors[k],label=name) for k,name in enumerate(
        ['One camera, assumed centerline','Two cameras, simulated second view 250 m across'])],
        loc='center',bbox_to_anchor=(.515,.125),ncol=2,frameon=False,labelcolor=white,fontsize=12)
    text(.044,.054,'Recovery requires correct direction, identity and error within 10 m. Missing results count against recovery.',11,gray)
    text(.044,.020,'Rates use all scheduled trials. Hidden age delays the reported state by 0.15–0.80 s while preserving its timestamp.',11,gray)
    fig.savefig(output)
    plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    render(p.parse_args().output)
