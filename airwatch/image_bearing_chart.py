"""Rebuild the summary figure from the published aggregates. Requires matplotlib."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


def draw(root,out):
    def rows(name):
        with (root/name).open(encoding='utf8',newline='') as f:
            return list(csv.DictReader(f))
    exposures = [r for r in rows('image_scale.csv')
                 if r['shift_m']=='10' and r['clip'].endswith('A320neo')]
    n = sum(int(r['n']) for r in exposures)
    def percent(key):
        return 100.*sum(int(r[key+'_three_px']) for r in exposures)/n
    scores = {(r['lens'],r['clock']):r for r in rows('image_bearing_trade.csv')
              if r['method']=='strict' and r['subset']=='all'}
    def within(lens,clock):
        row = scores[lens,clock]
        return 100.*(int(row['forward_precise'])+int(row['backward_precise']))/(2*int(row['n']))
    ink,muted,teal,blue = '#122c41','#51677a','#00786a','#2a6193'
    fig = plt.figure(figsize=(12,6.35),facecolor='white')
    def note(x,y,s,**kw):
        fig.text(x,y,s,**dict(dict(color=ink,fontsize=11,va='top'),**kw))
    note(.04,.951,'KDAB    /    MICAPLEX                                        SYNTHETIC STUDY     •     1 Hz',
         color=teal,fontsize=10,weight='bold')
    note(.04,.89,'More pixels help visibility. Timing drives distance accuracy.',
         fontsize=19,weight='bold')
    note(.04,.812,'A 10 m shift in the image',fontsize=14,weight='bold')
    note(.532,.812,'Displacement estimates within 5 m',fontsize=14,weight='bold')
    note(.04,.759,'Share spanning at least three pixels',color=muted)
    note(.532,.759,'Share of all shifted histories, both directions',color=muted)
    def bars(left,width,labels,values,limit,ticks,color):
        ax = fig.add_axes([left,.285,width,.395])
        ax.set_axisbelow(True)
        ax.set_xlim(0.,limit)
        ax.set_ylim(-.5,3.5)
        ax.set_yticks([3,2,1,0],labels,fontsize=10,color=ink)
        ax.set_xticks(ticks)
        ax.xaxis.set_major_formatter(PercentFormatter(100,0))
        ax.tick_params(axis='both',length=0,pad=7)
        ax.tick_params(axis='x',labelsize=9,colors=muted)
        ax.spines[:].set_visible(False)
        ax.grid(axis='x',color='#dbe4eb',linewidth=.8)
        ax.barh([3,2,1,0],values,height=.46,color=color)
        for i,value in enumerate(values):
            ax.text(value+.02*limit,3-i,f'{value:.1f}%',ha='left',va='center',
                    color=ink,weight='bold',fontsize=10)
    bars(.145,.337,['60°   1080p','60°   4K','12°   1080p','12°   4K'],
         [percent(k) for k in ('wideHD','wideUHD','narrowHD','narrowUHD')],
         126,[0,25,50,75,100],blue)
    bars(.676,.288,['1080p   100 ms','4K   100 ms','1080p     50 ms','1080p     20 ms'],
         [within(l,c) for l,c in [('wideHD','ms100'),('wideUHD','ms100'),
                                 ('wideHD','ms50'),('wideHD','ms20')]],
         50,[0,10,20,30,40],teal)
    note(.04,.183,f'{n:,} A320neo detections. Centred projection,',color=muted,fontsize=10)
    note(.04,.145,'using the smaller shift of the two directions.',color=muted,fontsize=10)
    note(.532,.183,'28,800 shifted histories. Fixed 60° view, strict rule,',color=muted,fontsize=10)
    note(.532,.145,'one-pixel error per axis and simulated sample jitter.',color=muted,fontsize=10)
    note(.04,.069,'Visibility and accuracy have different denominators. The lens comparison holds detections fixed.',
         color=muted,fontsize=9)
    with out.open('xb') as f:
        fig.savefig(f,format='png',dpi=140,metadata={'Software':'KDAB Optics'})
    plt.close(fig)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    draw(a.root,a.out)
