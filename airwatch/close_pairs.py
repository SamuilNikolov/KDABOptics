"""Two-target observability experiments in ray space, without assuming perfect IDs."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .evidence import Cohort
from .integrity import Integrity
from .reserve_protocol import digest,write_once
from .score import table


ANGLES = (0.,.04,.08,.12,.16,.20,.30,.50,1.)
CHANGES = ('clean','swap','both','outward','one','merge','visual_switch','lost_one')
SEEDS = tuple(range(100,112))


def ray(az,el=0.):
    a,e = np.radians([az,el])
    return np.array([np.sin(a)*np.cos(e),np.cos(a)*np.cos(e),np.sin(e)])


def samples(angle,change,seed,prior):
    """Prehistory starts well separated. After convergence, hold the specified spacing."""
    rng = np.random.default_rng(seed)
    noise = rng.normal(0,.015,(30,2,2))
    for i in range(0 if prior else 15,30):
        t = i*.2
        sep = angle+max(0.,(15-i)/15)*.75
        bearing = np.array([-.5,.5])*sep+t*.10
        ids = [1,2]
        reports = bearing.copy()
        if i>=15:
            if change=='swap':
                reports = reports[::-1]
            elif change=='both':
                reports += .55
            elif change=='one':
                reports[0] += .55
            elif change=='outward':
                reports += [-.55,.55]
            elif change=='merge':
                reports[:] = np.mean(reports)
            elif change=='visual_switch':
                ids.reverse()
            elif change=='lost_one':
                ids.pop()
            elif change!='clean':
                raise ValueError(change)
        obs = [dict(track=k,eye_enu=[0.,0.,0.],ray_enu=ray(bearing[j]+noise[i,j,0],noise[i,j,1]))
               for j,k in enumerate(ids)]
        packets = {k:dict(t=t,enu=ray(a)*1500.) for k,a in zip(('A','B'),reports)}
        yield i,t,obs,packets


def case(angle,change,seed,prior):
    c = Integrity()
    group = Cohort(['A','B'])
    result = defaultdict(int)
    for i,t,obs,packets in samples(angle,change,seed,prior):
        checks,scene = c.frame(t,obs,packets)
        out = group.step(t,obs,packets,checks)
        if i<15:
            continue
        result['set_mismatch'] |= int(out['status']=='set_mismatch')
        result['id_conflict'] |= int(scene['status']=='identity_conflict')
        result['ambiguous'] |= int(any(r['status']=='ambiguous' for r in checks))
        result['both_linked'] |= int(len(checks)==2 and all(r['report_id'] for r in checks))
        for k,r in zip(('A','B'),checks):
            if r['support']=='unique' and r['report_id']:
                result['wrong_unique' if r['report_id']!=k else 'correct_unique'] += 1
        result['possible'] += 2
    return dict(prior=prior,angle_deg=angle,change=change,seed=seed,
                **{k:result[k] for k in ('set_mismatch','id_conflict','ambiguous','both_linked',
                                           'wrong_unique','correct_unique','possible')})


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row['prior'],row['angle_deg'],row['change']].append(row)
    for (prior,angle,change),items in sorted(groups.items()):
        if sorted(r['seed'] for r in items)!=list(SEEDS):
            raise ValueError('unexpected repetitions')
        yield dict(prior=prior,angle_deg=angle,change=change,windows=len(items),
                   **{k:sum(r[k] for r in items) for k in ('set_mismatch','id_conflict','ambiguous',
                                                          'both_linked','wrong_unique','correct_unique','possible')})


def run(out):
    if out.exists():
        raise FileExistsError(out)
    results = [case(*args) for args in product(ANGLES,CHANGES,SEEDS,(True,False))]
    with TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp)/'report'
        folder.mkdir()
        table(folder/'pairs.csv',list(summary(results)))
        path = folder/'pairs.csv'
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(folder/'manifest.json',dict(seeds=SEEDS,code={n:digest(Path(__file__).with_name(n+'.py'))
                   for n in ('integrity','evidence','close_pairs')},lf_tables={'pairs.csv':digest(path)}))
        folder.rename(out)
    print('Pair windows',len(results))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    run(parser.parse_args().out)
