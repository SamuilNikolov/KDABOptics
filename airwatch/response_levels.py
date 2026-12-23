"""Secondary size grid derived solely from complete analytical station archives."""
import argparse
import csv
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import check_confirmation as confirm,check_gate,release_precision
from .check_archive import METRICS,read,rows

SIZES = (10,15,25,50,100)
AXES = ('lateral','vertical')
OUTCOMES = ('signed','prompt','accurate')
COMPARISONS = len(confirm.N)*len(check_gate.SETTINGS)*2*len(AXES)*len(SIZES)*2*len(OUTCOMES)
TAIL = .05/COMPARISONS
GOAL = .9


def minimum(fractions):
    """Smallest tested shift with every tested shift from there up meeting the goal."""
    if len(fractions)!=len(SIZES) or not all(0<=v<=1 for v in fractions):
        raise ValueError('invalid success fractions')
    result = None
    for size,value in reversed(list(zip(SIZES,fractions,strict=True))):
        if value<GOAL:
            break
        result = size
    return result


def partition(r):
    a,b,c,d,e = (int(r[k]) for k in ('stations','raw',*OUTCOMES))
    if not a>=b>=c>=d>=e>=0 or not a:
        raise ValueError('non-nested outcomes')
    return dict(silent=a-b,unsupported_or_misaligned=b-c,late=c-d,imprecise=d-e,success=e)


def summary(data,methods):
    if len(set(methods))!=2:
        raise ValueError('expected two distinct methods')
    grid = {}
    for r in data:
        if r['axis'] not in AXES or r['method'] not in methods:
            continue
        key = r['family'],r['profile'],int(r['delay_ms']),r['axis'],r['method'],int(r['size'])
        if key in grid:
            raise ValueError('duplicate size')
        partition(r)
        grid[key] = r
    for f,p,h,a,m in product(confirm.N,check_gate.SETTINGS,(0,200),AXES,methods):
        group = [grid.pop((f,p,h,a,m,s),None) for s in SIZES]
        if any(r is None for r in group) or len({r['stations'] for r in group})!=1:
            raise ValueError('incomplete or unmatched denominator')
        n = int(group[0]['stations'])
        out = dict(family=f,profile=p,delay_ms=h,axis=a,method=m,stations=n,**partition(group[2]))
        for k in OUTCOMES:
            counts = [int(r[k]) for r in group]
            lower = [release_precision.interval(x,n,TAIL)[0] for x in counts]
            out[k+'_observed_m'] = minimum([x/n for x in counts])
            out[k+'_supported_m'] = minimum(lower)
            out[k+'_decreases'] = sum(a>b for a,b in zip(counts,counts[1:]))
            for size,x,v in zip(SIZES,counts,lower,strict=True):
                out[f'{k}_{size}'] = x
                out[f'{k}_{size}_lower'] = format(v,'.10f')
        yield out
    if grid:
        raise ValueError('unexpected comparison')


def load(development=False):
    winner = read(confirm.PLAN)['methods'][-1]
    folder = METRICS/('gate_902' if development else 'confirm_904')
    if development:
        check_gate.audit('shifts',folder)
    else:
        confirm.audit('shifts',folder)
    return list(summary(rows(folder/'summary.csv'),('angle60',winner)))


def archive(path,publish=False):
    data = load()
    with TemporaryDirectory(dir=path.parent if publish else None) as tmp:
        file = Path(tmp)/'levels.csv'
        with file.open('w',encoding='utf8',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)
        if publish:
            with path.open('xb') as f:
                f.write(file.read_bytes())
        if file.read_bytes()!=path.read_bytes().replace(b'\r\n',b'\n'):
            raise ValueError('different response levels')
    return data


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--preview',action='store_true')
    group.add_argument('--publish',type=Path)
    args = parser.parse_args()
    if args.preview:
        data = load(True)
        print('Development preview only')
    else:
        data = archive(args.publish or METRICS/'response_913.csv',bool(args.publish))
    print(len(data),'grids',COMPARISONS,'comparisons')
    for r in data:
        if r['profile']=='nominal' and r['delay_ms']==0:
            print(r['family'],r['axis'],r['method'],*[r[k+'_observed_m'] for k in OUTCOMES],
                  *[r[k+'_supported_m'] for k in OUTCOMES])
