"""Paired replay of nested missing-packet budgets against the strict step study."""
import argparse
from datetime import datetime
from math import dist,isclose
from pathlib import Path

from flight import Fleet
from . import local_replay,step_campaign
from .cadence_campaign import schedule
from .gap_evidence import limits
from .gap_replay import CASES,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def design(source,steps,verify_code=True):
    step = read(steps/'plan.json')
    base = read(source/'plan.json')
    if (step['source']!=identifier(base) or step['clips']!=base['clips'] or len(step['clips'])!=24
            or step['repeats']!=base['repeats'] or step['rates']!=[1,2,5,10]
            or step['orders']!=[1,2] or step['cases']!=list(step_campaign.ARMS)
            or (verify_code and step!=step_campaign.design(source))):
        raise ValueError('incompatible step plan')
    for name,sha in step['clips'].items():
        if digest(source/(name+'.json'))!=sha:
            raise ValueError('changed optical inputs')
    tasks = [dict(seed=seed,clip=name,hz=hz) for seed,name,hz in schedule(step['clips'],step['repeats'])]
    names = {f'{i:05d}.json' for i in range(len(tasks))}
    for path in (source,steps):
        if {p.name for p in (path/'jobs').glob('*.json')}!=names:
            raise ValueError('incomplete source inventory')
    tag = identifier(step)
    refs = {}
    hashes = []
    for i,spec in enumerate(tasks):
        tpl = spec['seed'],spec['clip'],spec['hz']
        key,paired = step_campaign.task(source,step,tag,i,tpl)
        obj = read(steps/'jobs'/f'{i:05d}.json')
        rows = step_campaign.check(obj,key,paired)
        hashes.append([key['reference'],obj['hash']])
        refs[tpl] = {r['order']:r for r in rows if r['case']=='loss_side25'}
    files = ['airwatch/'+name+'.py' for name in ('gap_campaign','gap_replay','gap_evidence','local_replay')]
    plan = dict(source=tag,pairs=identifier(hashes),repeats=step['repeats'],cases=list(CASES),
                budgets={str(hz):list(limits(hz)) for hz in step['rates']},
                code={k:digest(PROJECT/k) for k in files})
    return plan,tasks,refs


def validate_row(r,hz):
    if (not 0<=r['guarded']<=r['peaks'] or not 0<=r['early_guarded']<=r['early']
            or r['early']+r['peaks']>r['opportunities']
            or (r['eligible'] and (not r['delivered'] or not r['opportunities']))
            or (r['peak_aligned'] and not (r['eligible'] and r['peaks']))
            or (r['aligned'] and not (r['eligible'] and r['guarded']))):
        raise ValueError('inconsistent decision counts')
    if ((r['support'] or r['correct_link']) and r['visual']!='available'
            or bool(r['guarded'])!=(r['visual']!='no_alert')
            or (r['plane_error_m'] is not None)!=(r['aligned'] and r['visual']=='available')):
        raise ValueError('inconsistent optical support')
    for k in ('alert_s','bracket_s','bracket_start_s','bracket_end_s','peak_gap_s','enu_m','scale_m'):
        if (r[k] is not None)!=bool(r['guarded']):
            raise ValueError('missing or spurious decision measurement')
    if r['guarded']:
        a,b = r['bracket_start_s'],r['bracket_end_s']
        if (not 0<=r['alert_s']<9 or not a<b<=r['alert_s'] or (a<0<=b)!=r['aligned']
                or not isclose(b-a,r['bracket_s'],abs_tol=1.e-8)
                or not 0<r['bracket_s']<=r['peak_gap_s']<=r['budget']/hz
                or r['scale_m']<=0):
            raise ValueError('inconsistent time bracket')
    for k in ('vector_error_m','vertical_error_m','scaled_error','expected_enu_m'):
        if (r[k] is not None)!=r['aligned']:
            raise ValueError('spurious or missing localization accuracy')
    if r['aligned']:
        v,x = r['enu_m'],r['expected_enu_m']
        if (len(v)!=3 or len(x)!=3 or not isclose(dist(v,x),r['vector_error_m'],abs_tol=1.e-8)
                or not isclose(abs(v[2]-x[2]),r['vertical_error_m'],abs_tol=1.e-8)
                or not isclose(r['scaled_error']*r['scale_m'],r['vector_error_m'],abs_tol=1.e-8)):
            raise ValueError('inconsistent position accuracy')


def validate(spec,rows,refs):
    hz = spec['hz']
    ref = refs[spec['seed'],spec['clip'],hz]
    expected = [(c,m,g) for c in CASES for m in (1,2) for g in limits(hz)]
    if [(r['case'],r['order'],r['budget']) for r in rows]!=expected:
        raise ValueError('missing or reordered gap arms')
    timing = {}
    for r in rows:
        validate_row(r,hz)
        budget = r['budget']
        signature = r['opportunities'],r['delivered'],r['eligible']
        if timing.setdefault(budget,signature)!=signature:
            raise ValueError('unpaired packet schedules')
        if budget==1.5 and r['case']=='side25':
            baseline = ref[r['order']]
            for a,b in (('eligible','eligible'),('peaks','peaks'),('early','pre'),
                        ('alert_s','guarded_delay_s'),('aligned','guarded_aligned'),
                        ('peak_aligned','event_aligned'),('delivered','delivered')):
                if r[a]!=baseline[b]:
                    raise ValueError('strict replay disagrees with previous study')
        if budget>1.5 and any(r[k]<previous[k] for k in ('opportunities','eligible','peaks','guarded',
                                                         'early','early_guarded')):
            raise ValueError('non-nested candidate sets')
        previous = r


def run(source,steps,folder,until):
    if folder.resolve() in (source.resolve(),steps.resolve()):
        raise ValueError('choose a separate output folder')
    plan,tasks,refs = design(source,steps)
    fleet = Fleet()

    def evaluate(spec):
        name = spec['clip']
        return list(block(verified_clip(source,name),fleet,name,spec['hz'],spec['seed']))

    return local_replay.run(folder,until,plan,tasks,evaluate,lambda spec,rows:validate(spec,rows,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('steps',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    args = p.parse_args()
    run(args.source,args.steps,args.folder,args.until)
