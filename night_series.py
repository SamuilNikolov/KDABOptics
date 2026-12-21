"""Finite overnight work orders. Exclusive pipeline and engine guards, no open-ended repeat."""
import argparse,subprocess,sys,os,json,time,msvcrt,shutil
from night_line import ROOT,OUT,DEADLINE,stamp,plans,claim
stages={'surfaces':[('ground','G'),('roofs','H')],
        'runwayarc':[('runwayarc','A4')],
        'runwayweather':[('runwayweather','M4')],
        'previewrate':[('previewrate','D4')],
        'showcase':[('showcase','M6'),('finegate','M7')],
        'clarity':[('clarity','C5')],
        'patina':[('patina','Z5')],
        'cumulus':[('cumulus','X8')],
        'headroom':[('headroom','E5')],
        'atlas':[('atlas','R5')],
        'reserve':[('reserve','D5')],
        'solar':[('solar','S4')],
        'subrow':[('subrow','S5')],
        'south':[('south','V4')],
        'fringe':[('fringe','V5')],
        'fan':[('fan','F5')],
        'aisle':[('aisle','H5')],
        'volume':[('volume','X6')],
        'rgb':[('rgb','N4')],
        'scatter':[('scatter','E4')],
        'nativepace':[('nativepace','N5')],
        'ceilingfog':[('ceilingfog','X7')],
        'pairrate':[('pairrate','P4')],
        'air':[('air','W')],
        'cables':[('cables','K')],
        'fleetdepth':[('fleetdepth','J')],
        'ringflow':[('ringflow','J2')],
        'shoulder':[('shoulder','E2')],
        'parking':[('parking','H2')],
        'sampling':[('sampling','N')],
        'resolving':[('resolving','U')],
        'ridge':[('ridge','V')],
        'hangars':[('hangars','Z')],
        'shutter':[('shutter','I')],
        'wind':[('wind','X')],
        'boughs':[('boughs','Q')],
        'shower':[('shower','M')],
        'mowing':[('mowing','O')],
        'indicators':[('indicators','S2')],
        'lamps':[('lamps','T2')],
        'west':[('west','V2')],
        'corridor':[('corridor','V3')],
        'staticrate':[('staticrate','R3')],
        'lampcontrol':[('lampcontrol','T3')],
        'passage':[('passage','P3')],
        'inset':[('inset','G3')],
        'skyflow':[('skyflow','X4')],
        'rowtime':[('rowtime','I4')],
        'midtone':[('midtone','E3')],
        'nativeview':[('nativeview','N3')],
        'terminal':[('terminal','Q3')],
        'independent':[('independent','J3')],
        'dimlight':[('dimlight','X5')],
        'syncprobe':[('syncprobe','I3')],
        'park':[('park','Z2')],
        'supports':[('supports','K2')],
        'opticalmotion':[('opticalmotion','I2')],
        'twilight':[('twilight','X2')],
        'blanket':[('blanket','X3')],
        'drizzle':[('drizzle','M2')],
        'retryring':[('retryring','Y')],
        'exposure':[('exposure','E')],
        'delivery':[('delivery','D')],
        'leafstudy':[('leaves','L'),('focus','F'),('panoramic','P')],
        'rates':[('ringrate','R'),('speed','B')],
        'weather':[('light','C')]}
def log(phase,**more):
    row=dict(at=stamp(),pid=os.getpid(),phase=phase,**more)
    with (OUT/'series.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
def allowed():return time.time()<DEADLINE-600 and not (OUT/'HOLD').exists() and shutil.disk_usage(ROOT).free>12e9
def command(name,args):
    if not allowed():raise RuntimeError('stop condition')
    log('start',task=name)
    with (OUT/(name+'.txt')).open('ab') as sink:
        r=subprocess.run(args,cwd=ROOT,stdout=sink,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    log('end',task=name,result=r.returncode)
    if r.returncode:raise RuntimeError(name+' failed')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('stage',nargs='+',choices=stages)
    p.add_argument('--after-trees',action='store_true')
    p.add_argument('--materials',action='store_true')
    a=p.parse_args()
    with (OUT/'series.lock').open('a+b') as owner:
        owner.seek(0)
        msvcrt.locking(owner.fileno(),msvcrt.LK_NBLCK,1)
        log('open',stages=a.stage)
        if a.after_trees:
            # Give the active trial its complete loading and capture allowance.
            start=time.time()
            while allowed() and time.time()-start<1900:
                rows=(OUT/'T_trees.jsonl').read_text('utf8').splitlines()
                if rows and json.loads(rows[-1])['event']=='closed':break
                time.sleep(4)
            else:raise RuntimeError('prior line not closed')
        if a.materials:
            with claim():
                shell=['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File']
                command('leaf_build',shell+[str(ROOT/'build.ps1')])
                command('leaf_assets',shell+[str(ROOT/'ue.ps1'),'crown'])
                mats=json.loads((OUT/'LeafMaterials.json').read_text('utf8'))
                assert len(mats)==3 and all((ROOT/'Sim/Content/CrownLab'/(k+'.uasset')).is_file() for k in mats)
        for stage in a.stage:
            for plan,prefix in stages[stage]:
                if not allowed():log('stopped');return
                with claim():pass
                tag=prefix+'_'+plan
                command(tag,[sys.executable,'night_line.py',plan,prefix])
                if not allowed():log('stopped');return
                entries=[json.loads(s) for s in (OUT/(tag+'.jsonl')).read_text('utf8').splitlines()]
                if any(d['event'] in ('two failed sessions','busy') for d in entries[-2:]):
                    raise RuntimeError('stopped '+tag)
                command('report_'+tag,[sys.executable,'night_report.py'])
        log('complete')
if __name__=='__main__':
    try:main()
    except Exception as exc:
        log('error',kind=type(exc).__name__)
        raise
