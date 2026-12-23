"""Choose one development candidate under the predeclared release gate ranking."""
from collections import defaultdict
from fractions import Fraction

from .check_gate import audit,BASELINES,METHODS,METRICS,rows


def rank(controls,shifts,methods=METHODS):
    exposure = defaultdict(list)
    alarms = defaultdict(list)
    for r in controls:
        if r['scope']=='all':
            exposure[r['method']].append(r)
    for r in shifts:
        alarms[r['method']].append(r)
    result = []
    for m in methods:
        if m in BASELINES:
            continue
        a,b = exposure[m],alarms[m]
        starts = max(Fraction(int(r['starts'])*18000,int(r['packets'])) for r in a)
        active = max(Fraction(int(r['active']),int(r['paired'])) for r in a)
        radial = max(Fraction(int(r['raw']),int(r['stations'])) for r in b if r['axis']=='radial')
        ratio = max(starts*2,active*1000,radial*20)
        main = sum(int(r['accurate']) for r in b if r['axis'] in ('lateral','vertical','sloped','oblique')
                   and int(r['size'])==25)
        small = sum(int(r['accurate']) for r in b if r['axis'] in ('lateral','vertical') and int(r['size'])==15)
        key = (ratio>1,ratio if ratio>1 else 0,-main,-small,starts,m)
        row = dict(method=m,eligible=ratio<=1,limit_ratio=float(ratio),starts_per_hour=float(starts),
                   active_fraction=float(active),radial=float(radial),target=main,small=small)
        result.append((key,row))
    return [row for _,row in sorted(result)]


def selection(root=METRICS):
    a,b = root/'gate_901',root/'gate_902'
    audit('controls',a)
    audit('shifts',b)
    return rank(rows(a/'summary.csv'),rows(b/'summary.csv'))


if __name__=='__main__':
    for candidate in selection():
        print(candidate)
