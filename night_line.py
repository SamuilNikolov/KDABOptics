"""Finite, serial, local test plans. Never steal the user's viewer or touch another app."""
import sys,os,subprocess,shutil,time,json,argparse,datetime
from pathlib import Path
from session_guard import claim
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'Results/Overnight'
DEADLINE=datetime.datetime(2026,12,21,6,tzinfo=datetime.timezone.utc).timestamp()
def plans():
    med='--detail --low-lag --grid 2 --cube 1280 --edge 1280 --cap 60 --hz 45'
    two=med+' --active 2'
    one=med+' --active 1'
    wide='--edge 1024 --cube 1280 --detail --grid 2 --low-lag --hz 30 --cap 60'
    grove=' --finish --crown --copse --contact --dense '
    studio=' --leaf 2 --woodline --mown --roof --boughs --sheds --park --fabric --supports --diffuse --fill 2.25 --compensation .33 --falloff .38 --fog .0036'+grove
    arc=(' --duration 18 --prime --ordered --parallel-film --compact --steady-site --terminal --inset 1.35 --ridge 1'
        ' --leaf 2 --woodline --mown --roof --boughs --sheds --park --fabric --supports --diffuse --falloff .38'
        ' --fleet-aa --detail --low-lag --cube 1024 --grid 2 --cap 60 --hz 45 --edge 1280 --psf .43 --rim .8'
        ' --fringe .23 --electrons 25500'+grove)
    showcase_arc=arc+' --solar --integrated-sun --patina --cables'
    return dict(
        showcase=[(f'roof_{actor}',f'--program {motion} --runway-actor {actor} --hour {hour} --preset scattered --active 1 --east-mps 6 --north-mps -2 --drift --temporal 3 --sample-sync 1 --shutter-ms 2 --film-eye 0 --fan-finish --cloud-study {cloud} --fog {fog} --fill 2.25 --compensation {ev} --shimmer {heat}'+showcase_arc+extra)
                  for actor,motion,hour,cloud,fog,ev,heat,extra in [
                      ('A320neo','landing',15.5,6,.0018,.33,19,''),
                      ('C172P','departure',20.5,7,.0018,.33,30,''),
                      ('B739','departure',20.5,6,.0018,.33,30,''),
                      ('DA42','landing',17,6,.0018,.33,22,''),
                      ('DA62','departure',15.5,7,.0018,.33,16,'')]],
        finegate=[(f'gate_{key}',f'--program {kind} --runway-actor {key} --hour {hour} --preset scattered --active 1 --east-mps 6 --north-mps -2 --drift --temporal 3 --sample-sync 1 --shutter-ms 2 --film-eye 0 --fan-finish --cloud-study 6 --fog .0018 --fill 2.25 --compensation .33 --shimmer {heat}'+showcase_arc.replace('--edge 1280','--edge 1536'))
                  for key,kind,hour,heat in [('A320neo','landing',15.5,19),('B739','departure',20.5,30)]],
        clarity=[(f'vis{i}_{key}',f'--program departure --runway-actor {key} --hour 20.5 --preset scattered --fill 2.25 --compensation .33 --fog {fog} --active 1 --east-mps 6 --north-mps -2 --drift --shimmer 30 --temporal 3 --sample-sync 1 --shutter-ms 2 --film-eye 0 --rgb-copy'+arc)
                 for key in ('B739','C172P') for i,fog in enumerate((.0018,.00075))],
        patina=[(f'park{k}_{int(hour*100)}',f'--program passage --runway-actor C172P --prime --parallel-film --ordered --duration 6 --cables --compact --hour {hour} --preset scattered --fleet-aa --detail --low-lag --cube 768 --active 2 --edge 1024 --grid 2 --cap 60 --hz 45 --temporal 3 --shutter-ms 2 --sample-sync 1 --steady-site --terminal --inset 1.35 --east-mps 4 --north-mps 9 --drift --cloud-study 2'+studio+(' --patina' if k else ''))
                for hour in (20.5,14.5) for k in (0,1)],
        cumulus=[(f'volume{k}',f'--program passage --runway-actor B739 --prime --parallel-film --ordered --duration 6 --compact --hour 17 --preset scattered --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --steady-site --terminal --inset 1.35 --east-mps 4 --north-mps 9 --drift --cloud-study {k}'+studio)
                 for k in (6,7)]+[(f'sky{k}',f'--program rigfilm --film-eye 0 --prime --ordered --duration 10 --hour 17 --preset scattered --tilt 18 --model 2 --field 190 --ratio 1 --fit 1 --shoulder .5 --cables --detail --low-lag --cube 768 --cap 60 --edge 768 --grid 1 --hz 45 --east-mps 4 --north-mps 9 --drift --cloud-study {k}'+studio.replace('--supports','').replace('--dense',''))
                 for k in (0,3,6,7)],
        headroom=[(f'disk{i}',f'--program rigfilm --film-eye 0 --prime --ordered --duration 9 --hour 20.5 --preset scattered --tilt 12 --model 2 --field 190 --ratio 1 --fit 1 --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube 1024 --cap 60 --edge 1024 --grid 1 --hz 45 --drift --veil {v} --disk-ev {ev}')
                  for i,(ev,v) in enumerate([(0,0),(4,0),(4,.012),(6,.012),(8,.012)])],
        atlas=[(f'array{i}',f'--program rigfilm --atlas-film --parallel-film --prime --ordered --duration 15 --hour 20.5 --preset scattered --tilt {tilt} --model {model} --field {field} --ratio {ratio} --fit {fit} --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube 768 --cap 60 --edge 768 --grid 1 --hz 30'+(' --drift' if model!=1 else ''))
               for i,(tilt,model,field,ratio,fit) in enumerate([(18,2,190,1,1),(25,0,145,1,1),(16,0,175,4/3,1),(20,1,108,16/9,1),(12,0,210,1,0),(17,3,180,1,1)])],
        fan=[(f'fan{i}_{kind}',f'--program {kind} --runway-actor A320neo --hour {hour} --preset scattered --fill 2.25 --compensation .33 --fog .0036 --active 1 --east-mps 6 --north-mps -2 --drift --temporal 3 --sample-sync 1 --shutter-ms 2'+arc.replace('--electrons 25500','--electrons 0')+(' --fan-finish' if i else ''))
            for kind,hour in [('landing',15.5),('departure',20.5)] for i in (0,1)],
        aisle=[(f'strip{i}_{int(hour*100)}',f'--program rigfilm --film-eye 1 --prime --ordered --duration 8 --hour {hour} --preset scattered --tilt 12 --model 2 --field 190 --ratio 1 --fit 1 --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube 768 --cap 60 --edge 768 --grid 1 --hz 30 --drift --aisle {i}')
               for hour in (20.5,14.5) for i in (0,1,2)],
        scatter=[(f'wing{k}',f'--program rigfilm --film-eye 0 --prime --ordered --duration 9 --hour 20.5 --preset scattered --tilt 12 --model 2 --field 190 --ratio 1 --fit 1 --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube 1024 --cap 60 --edge 1024 --grid 1 --hz 45 --drift --veil {amount}')
                for k,amount in enumerate((0,.001,.004,.012))],
        nativepace=[(f'pace{edge}_{k}',f'--program rigfilm --film-eye 0 --prime --ordered --duration 18 --hour 20.5 --preset scattered --tilt 12 --model 2 --field 190 --ratio 1 --fit 1 --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube {edge} --cap 60 --edge {edge} --grid 1 --hz 45 --electrons 0 --drift')
                    for k,group in enumerate([(768,896,1024),(1024,768,896),(896,1024,768)]) for edge in group],
        rgb=[(f'rgb_ring{power}',f'--program rigfilm --film-eye 0 --rgb-copy --prime --ordered --duration 10 --hour 20.5 --preset scattered --tilt 12 --model 2 --field 190 --ratio 1 --fit 1 --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube 1024 --cap 60 --edge 1024 --grid 1 --hz 45 --electrons {power} --drift')
             for power in (0,24000)]+[(f'rgb_runway{key}',f'--program departure --runway-actor {key} --hour 20.5 --preset scattered --fill 2.25 --compensation .33 --fog .0036 --active 1 --east-mps 6 --north-mps -2 --drift --shimmer 30 --temporal 3 --sample-sync 1 --shutter-ms 2 --film-eye 0 --rgb-copy'+arc)
             for key in ('B739','C172P')],
        ceilingfog=[(f'deck{k}',f'--program foliage --prime --parallel-film --ordered --duration 8 --hour 15 --preset overcast --cloud-cover 1 --cloud-density 1.25 --compact --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --steady-site --terminal --inset 1.35 --ridge 1 --fill {fill} --compensation {ev} --fog {fog}'+studio.split(' --fill')[0]+grove+' --falloff .38')
            for k,(fog,ev,fill) in enumerate([(.016,.67,2.5),(.009,.67,2.5),(.006,.67,2.5),(.004,.67,2.5),(.006,1.33,2.7)])],
        volume=[(f'volume{k}',f'--program passage --runway-actor B739 --prime --parallel-film --ordered --duration 6 --compact --hour 17 --preset scattered --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --steady-site --terminal --inset 1.35 --east-mps 4 --north-mps 9 --drift --cloud-study {k}'+studio)
                for k in range(6)],
        pairrate=[(f'pair{cube}_{n}_{ms}_{aa}',f'--program passage --prime --parallel-film --ordered --duration 6 --compact --hour 20.5 --detail --low-lag --cube {cube} --active 2 --edge 1024 --grid 2 --cap 60 --hz 45 --temporal {n} --shutter-ms {ms} --sample-sync 1 --steady-site --terminal --inset 1.35'+studio+(' --fleet-aa' if aa else ''))
                  for cube,n,ms,aa in [(1024,3,2,1),(768,3,2,1),(768,3,5,1),(1024,3,2,0),(1024,5,5,0)]],
        fringe=[(f'rim{k}',f'--program foliage --prime --parallel-film --ordered --duration 6 --compact --hour 20.5 --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --steady-site --terminal --inset 1.35 --ridge {k}'+studio)
                for k in (1,10,11,12)],
        south=[(f'grove{k}',f'--program passage --runway-actor DA42 --prime --parallel-film --ordered --duration 6 --compact --hour 20.5 --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --steady-site --terminal --inset 1.35 --ridge {k}'+studio)
               for k in (0,8,9)],
        solar=[(f'sun{k}_{int(hour*100)}',f'--program shadow --active 2 --duration 5 --hour {hour} --preset clear --prime --parallel-film --compact --ordered --steady-site --ridge 1 --terminal --inset 1.35 --fleet-aa --detail --low-lag --edge 1280 --cube 1024 --grid 2 --cap 60 --hz 45'+studio.replace('--contact','')+mode)
             for hour in (15.,22.7) for k,mode in enumerate(['',' --contact',' --contact --solar'])],
        subrow=[(f'sun3_{int(hour*100)}',f'--program shadow --active 2 --duration 5 --hour {hour} --preset clear --prime --parallel-film --compact --ordered --steady-site --ridge 1 --terminal --inset 1.35 --fleet-aa --detail --low-lag --edge 1280 --cube 1024 --grid 2 --cap 60 --hz 45 --solar --integrated-sun'+studio)
                for hour in (15.,22.7)],
        reserve=[(f'ring{edge}',f'--program rigbench --duration 8 --preview-test {freq} {delay} --preview-reserve {alt} --tilt 18 --model 2 --field 190 --ratio 1 --fit 1 --edge {edge} --cube {edge} --grid 1 --cap 60 --hz {rate} --hour 20.5 --preset scattered --shoulder .5 --drift --cables --detail --low-lag --wet -1'+studio.replace('--supports','').replace('--dense',''))
            for edge,freq,delay,rate,alt in [(768,24,90,60,75),(1024,20,145,30,125)]],
        previewrate=[
            (f'ring{edge}',f'--program rigbench --duration 8 --preview-test {freq} {delay} --tilt 18 --model 2 --field 190 --ratio 1 --fit 1 --edge {edge} --cube {edge} --grid 1 --cap 60 --hz {rate} --hour 20.5 --preset scattered --shoulder .5 --drift --cables --detail --low-lag --wet -1'+studio.replace('--supports','').replace('--dense',''))
            for edge,freq,delay,rate in [(768,24,90,60),(1024,20,145,30)]]+[
            ('paired','--program latency --active 2 --duration 8 --preview-test 30 50 --terminal --inset 1.35 --steady-site --ridge 1 --fleet-aa --edge 1280 --cube 1024 --grid 2 --hz 45 --cap 60 --detail --low-lag --wet -1 --hour 20.5 --preset scattered'+studio)],
        runwayarc=[(f'{kind}{count}',f'--program {kind} --hour {hour} --preset scattered --fill 2.25 --compensation .33 --fog .0036 --active {count} --east-mps 6 --north-mps -2 --drift --shimmer 30'+arc+
                     (' --temporal 3 --sample-sync 1 --shutter-ms 2' if count==1 else ''))
            for kind,hour,count in [('departure',20.5,1),('landing',15.5,1),('departure',17,2),('landing',20.5,2)]],
        runwayweather=[(f'{kind}_{key}_{preset}',f'--program {kind} --runway-actor {key} --active 2 --hour {hour} --preset {preset} --fill {fill} --fog {fog} --compensation {gain} --east-mps 4 --north-mps -4'+arc+extra)
            for kind,key,preset,hour,fill,fog,gain,extra in [
                ('departure','B739','clear',16,2.15,.0028,.33,' --shimmer 45'),
                ('landing','A320neo','scattered',23.45,2.25,.0036,1.,' --lamps --drift --solar'),
                ('departure','DA42','rain',18,2.3,.009,0,' --wet -1 --rain .36 --drop-ms 2 --lamps'),
                ('landing','C172P','haze',20.5,2.25,.008,.33,''),
                ('departure','DA62','overcast',17,2.5,.004,.67,' --cloud-cover 1 --cloud-density 1.25 --drift')]],
        midtone=[('toe1_foliage','--program foliage --prime --parallel-film --duration 8 --hour 20.5 --leaf 2 --field 190 --fill 2.25 --compensation .33 --falloff .38 --fog .0036 --shoulder .5 --finish --crown --copse --contact --dense --compact '+two)],
        nativeview=[(f'eye{edge}_{i}',f'--program rigfilm --film-eye 0 --prime --ordered --duration 12 --hour 20.5 --preset scattered --tilt 12 --model {model} --field {field} --ratio {ratio} --fit {fit} --leaf 2 --fill 2.25 --compensation .33 --shoulder .5 --falloff .38 --fog .0036 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --cables --detail --low-lag --cube {edge} --cap 60 --edge {edge} --grid 1 --hz 45 --electrons {power}'+(' --drift' if model!=1 else ''))
            for i,(model,field,ratio,fit,power) in enumerate([(2,190,1,1,0),(0,145,1,1,0),(3,175,1,1,0),
                    (2,190,1,1,24000),(0,180,16/9,0,0),(0,180,16/9,1,0),(0,180,16/9,2,0),
                    (1,105,16/9,1,0),(1,105,4/3,1,0),(1,105,1,1,0)])
            for edge in ([768,1024] if i in (0,7) else [1024])],
        rowtime=[(f'scan{index}',f'--program shutter --duration 6 --prime --hour 15.5 --preset clear --leaf 2 --compact --edge 1024 --cube 1024 --grid 2 --active 1 --detail --low-lag --cap 60 --hz 45 --ordered --fleet-aa --temporal 5 --sample-sync 1 --shutter-ms 3 --readout-ms {scan}'+grove)
                 for index,scan in enumerate((2,-2,0))],
        terminal=[(f'sprout{flag}_{int(hour*100)}',f'--program surface --prime --parallel-film --ordered --duration 7 --hour {hour} --preset clear --compact --fleet-aa --ridge 3'+studio+two.replace('--cube 1280','--cube 1024')+(' --terminal' if flag else ''))
            for hour in (15.,20.5) for flag in (0,1)],
        independent=[(f'{mode}{edge}_{moving}',f'--program {mode} --field 190 --duration 18 --finish --crown --copse --contact --leaf 2 --edge {edge} --cube 1024 --fleet-cube {moving} --grid 1 --hz 60 --cap 60 --low-lag --detail --ordered --preset clear'+(' --depth-check --prime --parallel-film' if mode=='rigfilm' else ''))
            for mode in ('rigfilm','rigbench') for edge,moving in [(1024,1024),(1024,896),(1024,768),(1024,640)]],
        dimlight=[(f'level{i}_{mode}',f'--program {mode} --prime --parallel-film --duration 8 --hour 15 --preset overcast --cloud-cover 1 --cloud-density 1.25 --compensation {gain} --fill {fill} --falloff .38 --fog .016 --diffuse --leaf 2 --finish --crown --copse --contact --mown --fabric --park --roof --woodline --boughs --sheds --detail --low-lag --cube 1024 --cap 60 '+(
            '--field 145 --model 0 --tilt 25 --ratio 1 --fit 1 --edge 768 --grid 1 --hz 30 --drift --cables' if mode=='rigfilm' else
            '--dense --compact --fleet-aa --supports --ridge 3 --edge 1280 --grid 2 --active 2 --hz 45')
            ) for mode in ('rigfilm','foliage') for i,(gain,fill) in enumerate([(0,2.2),(.67,2.5),(1.33,2.7)])],
        skyflow=[(f'direct{i}',f'--program passage --prime --parallel-film --ordered --duration 6 --compact --hour 17 --preset scattered --fleet-aa --detail --low-lag --cube 1024 --active 2 --edge 1280 --grid 2 --cap 60 --hz 45 --east-mps {wind} --north-mps {cross}'+studio+(' --drift' if i else ''))
            for i,(wind,cross) in enumerate([(4,9),(4,9),(-4,-9)])],
        inset=[(f'grain{index}_{int(100*hour)}',f'--program foliage --prime --parallel-film --ordered --duration 7 --compact --hour {hour} --preset clear --fleet-aa --ridge 3 --inset {gain}'+studio+two.replace('--cube 1280','--cube 1024'))
               for hour in (15.,20.5) for index,gain in enumerate((0,.7,1.35))],
        syncprobe=[(f'boundary{sync}_{n}_{ms}',f'--program shutter --duration 6 --prime --hour 15.5 --preset clear --leaf 2 --compact --edge 1024 --cube 1024 --grid 2 --active 1 --detail --low-lag --cap 60 --hz 45 --ordered --fleet-aa --temporal {n} --shutter-ms {ms} --sample-sync {sync}'+grove)
                   for sync in (1,2) for n,ms in [(3,2),(5,5)]],
        passage=[(f'full{edge}_{count}_{n}',f'--program passage --prime --parallel-film --ordered --duration 6 --compact --hour 20.5 --fleet-aa --detail --low-lag --cube 1024 --active {count} --edge {edge} --grid 2 --cap 60 --hz 45 --temporal {n} --shutter-ms {ms}'+studio+(' --sample-sync 1' if n>1 else ''))
            for edge,count,n,ms in [(1280,2,1,0),(1024,1,5,5),(768,2,5,5)]],
        lampcontrol=[(f'clean{flag}_{int(hour*100)}',f'--program {program} --preset clear --prime --parallel-film --duration 8 --compact --leaf 2 --hour {hour} --fleet-aa --woodline --mown --roof --boughs --sheds --ridge 3 --fill 2.15 --compensation .33 --falloff .38 --fog .0028'+grove+two.replace('--cube 1280','--cube 1024')+(' --lamps' if flag else ''))
            for program,hour in [('surface',20.5),('regional',22.7)] for flag in (0,1)],
        corridor=[(f'axis{i}_{int(steady)}',f'--program foliage --prime --parallel-film --duration 9 --compact --leaf 2 --hour 20.5 --fleet-aa --woodline --ridge {i}'+grove+two.replace('--cube 1280','--cube 1024')+(' --steady-site' if steady else ''))
            for i,steady in [(1,False),(1,True),(5,True),(6,True),(7,True)]],
        staticrate=[(f'fixed{edge}_{int(steady)}',f'--program rigbench --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge {edge} --cube {edge} --grid 1 --hz 60 --cap 60 --low-lag --detail'+(' --steady-site' if steady else ''))
            for edge in (768,1024) for steady in (False,True)],
        parking=[(f'lot{flag}_{int(hour*100)}',f'--program rigfilm --prime --parallel-film --duration 8 --hour {hour} --leaf 2 --field 190 --fill 2.25 --compensation .33 --falloff .38 --fog .0036 --finish --crown --copse --contact --roof --edge 1024 --cube 1024 --grid 2 --hz 30 --cap 60 --low-lag --detail --tilt 12 --model 2'+(' --lot' if flag else ''))
                  for hour in (20.5,14.5) for flag in (0,1)],
        shoulder=[(f'toe{i}_{mode}',f'--program {mode} --prime --parallel-film --duration 8 --hour 20.5 --leaf 2 --field 190 --fill 2.25 --compensation .33 --falloff .38 --fog .0036 --shoulder {blend} --finish --crown --copse --contact '+(' --edge 1024 --cube 1024 --grid 1 --hz 30 --cap 60 --low-lag --detail --tilt 12 --model 2' if mode=='rigfilm' else '--dense --compact '+two))
                  for mode in ('rigfilm','foliage') for i,blend in enumerate((0,.50,1))],
        ringflow=[(f'{mode}{edge}_{grid}',f'--program {mode} --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge {edge} --cube 1024 --grid {grid} --hz 60 --cap 60 --low-lag --detail --parallax --preset clear'+(' --prime --parallel-film' if mode=='rigfilm' else ''))
                  for mode in ('rigbench','rigfilm') for edge,grid in [(768,1),(768,2),(896,1),(1024,1)] if edge!=1024 or mode=='rigfilm'],
        drizzle=[(f'rain{int(1000*ms)}',f'--program surface --prime --duration 9 --compact --leaf 2 --hour 18 --preset rain --fog .009 --diffuse --drop-ms {ms} --rain .52 --wet .64 --fill 2.3 --fleet-aa --woodline --boughs --sheds --cloud-cover .79 --compensation .33'+grove+two.replace('--cube 1280','--cube 1024'))
                 for ms in (.65,1.25,2.)],
        blanket=[(f'cover{i}',f'--program rigfilm --prime --field 145 --model 0 --tilt 25 --ratio 1 --fit 1 --duration 9 --finish --crown --copse --contact --leaf 2 --edge 768 --cube 768 --grid 1 --hz 30 --cap 60 --low-lag --detail --drift --hour 15 --preset overcast --fill 2.2 --fog .016 --diffuse --cloud-cover {cover} --cloud-density {density}')
                  for i,(cover,density) in enumerate([(.77,1.25),(.9,1.25),(1,1.25),(1,2.35)])],
        twilight=[(f'dusk{i}',f'--program rigfilm --prime --field 145 --model 0 --tilt 25 --ratio 1 --fit 1 --duration 12 --finish --crown --copse --contact --leaf 2 --edge 768 --cube 768 --grid 1 --hz 30 --cap 60 --low-lag --detail --drift --hour 23.55 --preset scattered --fill {fill} --compensation {gain} --falloff {rim}')
                  for i,(fill,gain,rim) in enumerate([(1.4,0,.63),(2.7,0,.63),(2.7,.67,.40),(2.7,1.33,.40)])],
        opticalmotion=[(f'aa{n}_{ms}',f'--program shutter --duration 6 --prime --hour 15.5 --preset clear --leaf 2 --compact --edge 1024 --cube 1024 --grid 2 --active 1 --detail --low-lag --cap 60 --hz 45 --ordered --fleet-aa --temporal {n} --shutter-ms {ms}'+grove)
                   for n,ms in [(1,0),(3,2),(5,5)]],
        supports=[(f'posts{flag}_{int(hour*100)}',f'--program foliage --prime --duration 7 --compact --leaf 2 --hour {hour} --fleet-aa --woodline'+grove+two+(' --supports' if flag else ''))
            for hour in (15.,20.5) for flag in (0,1)],
        park=[(f'park{flag}_{int(hour*100)}',f'--program windcone --prime --duration 8 --compact --leaf 2 --hour {hour} --fleet-aa --sheds'+grove+two+(' --park' if flag else ''))
            for hour in (14.5,20.5) for flag in (0,1)],
        west=[(f'west{i}',f'--program foliage --prime --duration 9 --compact --leaf 2 --hour 20.5 --fleet-aa --woodline --ridge {i}'+grove+two.replace('--cube 1280','--cube 1024'))
            for i in (0,3,4,1)],
        lamps=[(f'light{flag}_{int(hour*100)}',f'--program {program} --prime --duration 8 --compact --leaf 2 --hour {hour} --fleet-aa'+grove+two+(' --lamps' if flag else ''))
            for program,hour in [('surface',20.5),('regional',22.7),('outbound',23.5)] for flag in (0,1)],
        indicators=[(f'cone{i}',f'--program windcone --prime --duration 9 --compact --leaf 2 --hour 15.5 --fabric --east-mps {east} --north-mps {north}'+grove+two)
            for i,(east,north) in enumerate([(0,0),(-2.4,3.2),(-4.8,6.4),(4.8,-6.4)])],
        mowing=[(f'mow{i}_{int(hour*100)}',f'--program surface --prime --duration 7 --compact --leaf 2 --hour {hour}'+grove+two+extra)
            for hour in (15.5,20.5) for i,extra in enumerate(['',' --mown',' --mown --meadow'])],
        shower=[(f'{tag}',f'--program surface --duration 8 --leaf 2 --compact --hour {hour} --preset {wx} --fog {fog} '+extra+grove+two)
            for tag,hour,wx,fog,extra in [
            ('standard',18,'rain',.023,''),
            ('drops',18,'rain',.023,'--drop-ms 2'),
            ('ceiling',18,'rain',.023,'--diffuse --drop-ms 2'),
            ('shower',18,'rain',.009,'--diffuse --drop-ms 2 --rain .36 --wet .53 --fill 2.3'),
            ('passing',18,'rain',.009,'--diffuse --drop-ms 4 --rain .36 --wet .53 --fill 2.3'),
            ('squall',19,'storm',.019,'--diffuse --drop-ms 2 --wet -1 --fill 2.65'),
            ('flakes',17,'snow',.016,'--diffuse --drop-ms 3 --fill 2.2')]],
        boughs=[(f'crown{flag}_{int(hour*100)}',f'--program surface --duration 7 --leaf 2 --compact --hour {hour}'+grove+two+(' --boughs' if flag else ''))
              for hour in (15.,20.5) for flag in (0,1)],
        wind=[(f'sky{i}',f'--program rigfilm --field 145 --model 0 --tilt 25 --ratio 1 --fit 1 --duration 19 --finish --crown --copse --contact --leaf 2 --edge 1024 --cube 1024 --grid 1 --hz 30 --cap 60 --low-lag --detail --drift --hour {h} --preset {p}')
              for i,(h,p) in enumerate([(20.5,'scattered'),(23.55,'scattered'),(15.,'overcast')])],
        shutter=[(f'sample{n}_{ms}',f'--program shutter --duration 5 --hour 15.5 --preset clear --leaf 2 --compact --edge 1024 --cube 1024 --grid 2 --active 1 --detail --low-lag --cap 60 --hz 45 --ordered --temporal {n} --shutter-ms {ms}'+grove)
                 for n,ms in [(1,0),(3,2),(5,5)]],
        hangars=[(f'bay{flag}_{int(100*hour)}',f'--program regional --duration 10 --hour {hour} --leaf 2 --compact'+grove+two+(' --sheds' if flag else ''))
                 for hour in (20.5,14.5) for flag in (0,1)],
        ridge=[(f'city{strength}',f'--program foliage --duration 7 --ridge {strength} --leaf 2 --compact --hour 20.5'+grove+two)
                 for strength in (0,1,2)]+[(f'wood{strength}',f'--program foliage --duration 7 --ridge {strength} --woodline --leaf 2 --compact --hour 20.5'+grove+two)
                 for strength in (0,1)],
        resolving=[(f'edge{scale}_{cube}',f'--program surface --duration 8 --edge 1280 --cube {cube} --grid 2 --hour 20.5 --leaf 2 --compact --active 2 --detail --low-lag --hz 45 --cap 60'+grove+(' --fleet-aa' if scale else ''))
                   for cube in (1024,1280) for scale in (0,1)],
        sampling=[('native','--program native --duration 8 --edge 1024 --cube 1280 --grid 2 --leaf 2 --finish --crown --copse --contact --hz 30 --cap 60 --low-lag --detail --ordered')],
        retryring=[('missed1280','--program rigbench --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge 1280 --cube 1024 --grid 1 --hz 60 --cap 60 --low-lag --detail')],
        fleetdepth=[(f'{mode}{edge}_{fast}',f'--program {mode} --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge {edge} --cube {edge} --grid 1 --hz 60 --cap 60 --low-lag --detail'+(' --parallax' if fast else '')+(' --depth-check --preset clear' if mode=='rigfilm' else ''))
                     for mode,edge in [('rigfilm',1024),('rigbench',1024),('rigbench',1280)] for fast in (0,1)],
        cables=[(f'line{enabled}_{edge}',f'--program rigfilm --field 190 --duration 10 --leaf 2 --edge {edge} --cube {edge} --grid 1 --hz 45 --cap 60 --low-lag --detail --finish --crown --copse --contact'+(' --cables' if enabled else ''))
                for edge in (768,1024,1280) for enabled in (0,1)],
        exposure=[(f'fill{i}_{mode}',f'--program {mode} --duration 7 --hour 20.5 --leaf 2 --field 190 --fill {fill} --compensation {stops} --falloff {falloff} --fog {fog} --finish --crown --copse --contact '+
                       ('--edge 1024 --cube 1024 --grid 1 --hz 30 --cap 60 --low-lag --detail --tilt 12 --model 2' if mode=='rigfilm' else '--dense --compact '+two))
                  for mode in ('rigfilm','foliage') for i,(fill,stops,falloff,fog) in enumerate([
                      (1.4,0,.63,.0036),(2.25,0,.63,.0036),(2.25,.33,.38,.0036),(2.25,.33,.38,.008)])],
        delivery=[(f'burst{idx}',f'--program rigbench --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge 768 --cube 768 --grid 1 --hz 60 --cap 60 --low-lag --detail'+(' --ordered' if ordered else ''))
                  for idx,ordered in enumerate((True,False,True))],
        air=[(tag,f'--program surface --duration 8 --compact --leaf 2 --hour 17 --preset {preset} --fog {fog} --wet {wet} --shimmer {urad}'+grove+two)
             for tag,preset,fog,wet,urad in [
                 ('dry','overcast',.009,0,0),('damp','overcast',.009,.8,0),
                 ('rain0','rain',.017,0,0),('rain1','rain',.017,-1,0),
                 ('heat0','clear',.0028,0,0),('heat45','clear',.0028,0,45),('heat90','clear',.0028,0,90)]],
        roofs=[(f'metal{flag}_{int(hour*100)}',f'--program rigfilm --field 190 --model 2 --tilt 12 --hour {hour} --duration 9 --finish --crown --copse --contact --leaf 2 --edge 1024 --cube 1024 --grid 1 --hz 30 --cap 60 --low-lag --detail'+(' --roof' if flag else ''))
            for hour in (20.5,14.5) for flag in (0,1)],
        ground=[(f'turf{flag}_{int(hour*100)}',f'--program surface --duration 7 --compact --leaf 2 --hour {hour}'+grove+two+(' --meadow' if flag else ''))
          for hour in (15.5,20.5) for flag in (0,1)],
        panoramic=[(f'ring{i}',f'--program rigfilm --field {f} --model {p} --tilt {tilt} --ratio {ratio} --fit {fit} --duration 17 --finish --crown --copse --contact --leaf 2 --edge 1024 --cube 1024 --grid 1 --hz 30 --cap 60 --low-lag --detail')
          for i,(f,p,tilt,ratio,fit) in enumerate([(145,0,25,1,1),(170,0,18,1,1),(190,2,12,1,1),(210,0,12,1,0),(180,3,17,1,1),(185,2,20,16/9,2),(175,0,16,4/3,1),(108,1,20,16/9,1)])],
        ringrate=[(f'fps{edge}_{cube}_{grid}',f'--program rigbench --field 190 --duration 24 --finish --crown --copse --contact --leaf 2 --edge {edge} --cube {cube} --grid {grid} --hz 60 --cap 60 --low-lag --detail')
          for edge,cube,grid in [(768,768,1),(768,1024,2),(1024,1024,1),(1024,1024,2),(1024,1280,1),(1280,1024,1),(1280,1280,1),(1280,1280,2)]],
        leaves=[(f'leaf{model}_{int(100*hour)}',f'--program foliage --duration 6 --leaf {model} --hour {hour}'+grove+two)
          for hour in [20.5,14.5] for model in (0,1,2,3)],
        focus=[(f'close_{i}',f'--program {program} --duration {duration} --leaf 2 --hour 15.5'+grove+two+' '+flags)
           for i,(program,duration,flags) in enumerate([('close',4,''),('outbound',5,''),('aircraft',8,'--psf .58 --rim 1.1 --falloff .42 --fringe .24 --electrons 27000'),('surface',8,'--psf .53 --rim .92 --falloff .55 --fringe .18 --electrons 19500'),('outbound',5,'--psf .62 --rim .96 --fringe .36 --electrons 12500')])],
        trees=[
        ('canopy','--program surface --duration 8 --finish --crown '+two),
        ('shadow','--program surface --duration 8 --finish --crown --contact '+two),
        ('dense','--program surface --duration 8 --finish --crown --contact --dense '+two),
        ('horizon','--program surface --duration 8 --finish --crown --contact --dense --horizon '+two),
        ('highsun','--program surface --duration 8 --finish --crown --contact --hour 16.75 --fog .0028 '+two),
        ('circles','--program crossing --duration 9 --finish --crown --contact '+wide),
        ('jets','--program aircraft --duration 9 --finish --crown --contact --hour 15.5 --fog .0026 '+two)],
        review=[
        ('paint_before','--program surface --duration 8 '+two),
        ('paint_after','--program surface --duration 8 --finish '+two),
        ('nearpass','--program flyby --duration 10 --finish '+one),
        ('skyfit','--program crossing --duration 10 --finish '+wide),
        ('sweep','--program cross --duration 10 --finish --planar '+wide),
        ('sky185','--program widecross --duration 19 --finish '+one),
        ('sky190','--program sky --duration 19 --finish '+one),
        ('compare85','--program aircraft --duration 8 --finish --hour 13.5 --fog .0028 '+two),
        ('ultra','--program surface --duration 8 --finish --edge 1536 --cube 1536 --grid 2 --active 1 --low-lag --detail --cap 60 --hz 30'),
        ('pass1536','--program flyby --duration 9 --finish --edge 1536 --cube 1536 --grid 2 --active 1 --detail --low-lag --hour 13.75 --fog .003 --cap 60 --hz 30')],
        speed=[(f'speed{active}_{edge}_{grid}',f'--program latency --duration 20 --finish --crown --copse --contact --leaf 2 --compact --edge {edge} --cube {cube} --grid {grid} --active {active} --detail --low-lag --hz 60 --cap 60')
         for active in (6,2,1) for edge,cube,grid in [(768,1024,1),(1024,1280,1),(1024,1280,2),(1280,1280,2),(1536,1536,2)]],
        light=[(f'{preset}{int(hour*100)}',f'--program surface --duration 10 --finish --leaf 2 --copse --compact --crown --contact --dense --preset {preset} --hour {hour} --fog {fog} '+two)
          for preset,hour,fog in [('scattered',12.3,.006),('clear',15,.004),('scattered',17,.004),('scattered',21.65,.004),('overcast',18,.011),('rain',18,.023),('fog',14,.038),('snow',17,.016),('storm',19,.042),('scattered',22.7,.006),('clear',23.65,.009)]])
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def run():
    p=argparse.ArgumentParser()
    p.add_argument('name',choices=plans())
    p.add_argument('prefix')
    a=p.parse_args()
    assert a.prefix.isalnum()
    log=OUT/f'{a.prefix}_{a.name}.jsonl'
    def write(**v):
        with log.open('a',encoding='utf8') as f:f.write(json.dumps(dict(at=stamp(),pid=os.getpid(),**v))+'\n')
    fails=0
    for tag,opt in plans()[a.name]:
        tag=a.prefix+'_'+tag
        if not tag.replace('_','').isalnum():raise ValueError('invalid test name')
        if (OUT/tag).exists():continue
        if (OUT/'HOLD').exists() or time.time()>DEADLINE-600 or shutil.disk_usage(ROOT).free<12_000_000_000:
            write(event='stop condition');break
        try:
            with claim():pass
        except OSError:
            write(event='busy');break
        except RuntimeError:
            write(event='busy');break
        write(event='start',tag=tag,flags=opt)
        with (OUT/(tag+'.txt')).open('wb') as fh:
            proc=subprocess.run([sys.executable,str(ROOT/'overnight.py'),tag,'--seconds','900',*opt.split()],
                cwd=ROOT,stdout=fh,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        write(event='end',tag=tag,result=proc.returncode)
        fails=fails+1 if proc.returncode else 0
        if fails>=2:write(event='two failed sessions');break
    write(event='closed')
if __name__=='__main__':run()
