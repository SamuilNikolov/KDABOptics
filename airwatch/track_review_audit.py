"""Check the local event adapter against complete Forward archive checkpoints."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import time

import numpy as np

from flight import Fleet
from sitegeo import llh
from .direction_floor import limits
from .forward_report import COLUMNS,OBSERVABLE
from .forward_run import CASES,VIEWS,BLOCK,load_one,manifest,schedule,variants
from .freshness_trials import draw,signature
from .position_trials import schedules
from .receiver_results import save
from .speed_gate import estimates,load
from .track_review import Review,calibration


class BridgeOnly(Review):
    """Synthetic comparator reproducing the archive's bridge without the extra veto."""
    def _unique(self,token,now):
        return True


def events(scene,packets,data,truth,onset,shift,noise):
    """Convert synthetic measurements to input fields. Omit scoring metadata."""
    end = scene[2][0]['t']+16.
    rows = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5] if t<=end]
    pulse = data['pulse']
    points = data['point']+shift*(pulse>=onset)[:,None]*data['axis']
    if noise is not None:
        points = points+noise[:,None]*data['velocity']
    coords = llh(points).tolist()
    for arrival,kind,i,obs in packets:
        if arrival>end:
            continue
        row = dict(id='A',position_token=int(obs.token))
        if kind==0:
            row['capture_s'] = float(obs.epoch)
        else:
            j = truth[i]
            lon,lat,h = coords[j]
            row.update(t=float(scene[7][i]),position_t=float(obs.epoch),lon=lon,lat=lat,h=h,
                       velocity_enu_mps=data['velocity'][j].tolist())
        rows.append(dict(kind='report' if kind else 'position_receipt',arrival_s=arrival,data=row))
    rows.append(dict(kind='tick',arrival_s=end))
    return sorted(rows,key=lambda e:e['arrival_s'])


def compare(replay,stored,onset,gate):
    out = Counter(arms=1,benchmark=int(stored[0,0]),adapter=int(replay.first is not None),
                  reused=replay.stats['reused'],releases=replay.stats['released'])
    out['presence_change'] = abs(out['benchmark']-out['adapter'])
    if not out['benchmark'] or not out['adapter']:
        return out
    out['timing_change'] = int(abs(replay.first['decision_s']-onset-stored[0,3])>1e-4)
    x = {name:stored[:,COLUMNS.index(name)].astype(float) for name in OBSERVABLE}
    expected = estimates(x,gate)['cautious']
    bound = limits(x,calibration(),gate)['adaptive']
    for i,(label,item) in enumerate((('first',replay.first),('last',replay.latest))):
        out[label+'_change'] = int(abs(expected[i]-item['adjusted_m'])>.001)
    if replay.final is not None and replay.final['signed_lower_m'] is not None:
        out['final'] = 1
        out['bound_change'] = int(abs(bound[1]-replay.final['signed_lower_m'])>.001)
    if replay.first['signed_lower_m'] is not None:
        out['first_bound_change'] = int(abs(bound[0]-replay.first['signed_lower_m'])>.001)
    else:
        out['first_withheld'] = 1
    return out


def run(cache,folder,start,deadline):
    desc = json.loads((folder/'design.json').read_text())
    if desc!=manifest(desc['deadline']) or start<0 or start%BLOCK:
        raise ValueError('expected a complete Forward block')
    fleet,gate = Fleet(),load()
    stats = {case:Counter() for case in CASES}
    for i in range(start,start+BLOCK):
        reference = load_one(folder/f'{i:06d}.gz',i)
        seed,size = schedule(i)
        for j,name in enumerate(VIEWS):
            if (folder/'STOP').exists() or time.time()>=deadline:
                raise InterruptedError('audit stopped')
            scene = draw(name,seed,cache,fleet)
            arrivals = {r[0]:r[3] for r in schedules(scene,name,seed,CASES[:7])}
            for case,onset,data,_,truth in variants(scene,name,seed):
                packets = arrivals.get(case,arrivals['step'])
                noise = None
                if case=='jitter':
                    rng = np.random.default_rng(int(signature(['state_residual',seed,name])[:16],16))
                    noise = rng.normal(0.,.15,len(data['pulse']))
                for h,shift in enumerate((0.,size,-size)):
                    rows = events(scene,packets,data,truth,onset,shift,noise)
                    r = Review('A')
                    list(r.run(rows))
                    stored = reference[j,CASES.index(case),h]
                    diff = compare(r,stored,onset,gate)
                    if r.stats['reused']:
                        control = BridgeOnly('A')
                        list(control.run(rows))
                        matched = compare(control,stored,onset,gate)
                    else:
                        matched = diff
                    diff['bridge_changes'] = int(any(v for k,v in matched.items() if k.endswith('_change')))
                    stats[case].update(diff)
        print(i,flush=True)
    keys = sorted(set().union(*(v.keys() for v in stats.values())))
    for k,row in stats.items():
        yield dict(case=k,first_index=start,**{f:row[f] for f in keys})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--start',type=int,default=5400)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    start = time.monotonic()
    save(a.out,run(a.cache,a.folder,a.start,a.until.timestamp()))
    print('elapsed_s',round(time.monotonic()-start,3))
